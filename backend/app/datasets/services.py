import json
import logging
import math
import random
import re
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

from decant_shared.models import Dataset, DatasetItem
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.datasets.models import CreateDatasetRequest, DatasetSpec, DatasetSummary
from app.traces.services import load_conversations, rows_as_dicts, utc_datetime

SEED = 42
EXPORT_CHUNK = 200  # conversations per ClickHouse round trip while exporting

log = logging.getLogger(__name__)


class DatasetError(ValueError):
    pass


class DatasetNameTaken(Exception):
    pass


@dataclass
class Conversation:
    trace_id: str  # the conversation's last trace; it carries every earlier turn
    tokens: int
    turns: int
    label: str  # "good" | "bad" | "ungraded"


async def list_datasets(session: AsyncSession, project_id: uuid.UUID) -> list[Dataset]:
    result = await session.scalars(
        select(Dataset)
        .where(Dataset.project_id == project_id)
        .order_by(Dataset.created_at.desc())
    )
    return list(result.all())


async def fetch_conversations(client: Any, project_id: str, spec: DatasetSpec) -> list[Conversation]:
    parameters: dict[str, Any] = {"project_id": project_id}
    window = ""
    if spec.since:
        parameters["since"] = utc_datetime(spec.since)
        window += " AND created_at >= {since:DateTime64(3, 'UTC')}"
    if spec.until:
        parameters["until"] = utc_datetime(spec.until)
        window += " AND created_at < {until:DateTime64(3, 'UTC')}"
    # Anthropic reports cache reads apart from input_tokens; the other APIs count them in it.
    result = await client.query(
        "SELECT p.id AS id, p.message_hashes AS message_hashes, t.tokens AS tokens, e.label AS label "
        "FROM trace_payloads AS p FINAL "
        "INNER JOIN (SELECT id, created_at, input_tokens + output_tokens "
        "+ if(provider = 'anthropic', cached_tokens, 0) AS tokens FROM traces FINAL "
        "WHERE project_id = {project_id:String} AND status < 400" + window + ") AS t ON t.id = p.id "
        "LEFT JOIN (SELECT trace_id, label FROM trace_evals FINAL "
        "WHERE project_id = {project_id:String}) AS e ON e.trace_id = p.id "
        "WHERE p.project_id = {project_id:String} "
        "ORDER BY t.created_at",
        parameters=parameters,
    )
    return group_conversations(rows_as_dicts(result))


def group_conversations(rows: list[dict[str, Any]]) -> list[Conversation]:
    """Chat APIs resend the whole history, so turn N's messages start with turn N-1's.
    A trace whose message list is the start of a longer one is an earlier turn."""
    # shortcut: holds every matching trace's hash list in memory, move the prefix check into ClickHouse past ~1M traces per project.
    # Identical message lists collapse to the newest trace (rows come oldest first).
    by_messages = {tuple(row["message_hashes"]): row for row in rows}
    earlier = {
        key[:k]
        for key in by_messages
        for k in range(1, len(key))
        if key[:k] in by_messages
    }
    conversations = []
    for key, row in by_messages.items():
        if key in earlier:
            continue
        chain = [by_messages[key[:k]] for k in range(1, len(key) + 1) if key[:k] in by_messages] or [row]
        labels = {turn["label"] or "ungraded" for turn in chain}
        label = "bad" if "bad" in labels else "ungraded" if "ungraded" in labels else "good"
        conversations.append(Conversation(row["id"], int(row["tokens"]), len(chain), label))
    return conversations


def plan_dataset(
    conversations: list[Conversation], spec: DatasetSpec, seed: int = SEED
) -> tuple[DatasetSummary, list[tuple[str, str]]]:
    """Pick the sample and split it. Same conversations + spec + seed = same dataset."""
    allowed = {"good", "ungraded"} if spec.include_ungraded else {"good"}
    pool = sorted((c for c in conversations if c.label in allowed), key=lambda c: c.trace_id)
    size = min(spec.size or len(pool), len(pool))
    chosen = random.Random(seed).sample(pool, size)  # sample order is random, so split on it
    n_test = round(size * spec.test_fraction)
    test, train = chosen[:n_test], chosen[n_test:]

    lengths = sorted(c.tokens for c in chosen)
    summary = DatasetSummary(
        available=len(pool),
        bad_excluded=sum(c.label == "bad" for c in conversations),
        conversations=size,
        train=len(train),
        test=len(test),
        good=sum(c.label == "good" for c in chosen),
        ungraded=sum(c.label == "ungraded" for c in chosen),
        train_tokens=sum(c.tokens for c in train),
        max_seq=lengths[-1] if lengths else 0,
        p95_seq=lengths[math.ceil(0.95 * size) - 1] if lengths else 0,
        avg_turns=round(sum(c.turns for c in chosen) / size, 2) if size else 0.0,
    )
    items = [(c.trace_id, "train") for c in train] + [(c.trace_id, "test") for c in test]
    return summary, items


async def create_dataset(
    session: AsyncSession,
    project_id: uuid.UUID,
    user_id: uuid.UUID,
    request: CreateDatasetRequest,
    conversations: list[Conversation],
) -> Dataset:
    summary, items = plan_dataset(conversations, request)
    if request.size and request.size > summary.available:
        raise DatasetError(f"Only {summary.available} conversations match these filters")
    if summary.train == 0 or summary.test == 0:
        raise DatasetError("Too few conversations to fill both train and test")

    dataset = Dataset(
        project_id=project_id,
        name=request.name,
        since=request.since,
        until=request.until,
        include_ungraded=request.include_ungraded,
        size=summary.conversations,
        test_fraction=request.test_fraction,
        seed=SEED,
        summary=summary.model_dump(),
        created_by=user_id,
    )
    session.add(dataset)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise DatasetNameTaken from exc
    session.add_all(
        DatasetItem(dataset_id=dataset.id, trace_id=trace_id, split=split)
        for trace_id, split in items
    )
    await session.commit()
    await session.refresh(dataset)
    return dataset


async def get_dataset(session: AsyncSession, project_id: uuid.UUID, dataset_id: uuid.UUID) -> Dataset | None:
    """The dataset, only if it belongs to this project."""
    dataset = await session.get(Dataset, dataset_id)
    return dataset if dataset is not None and dataset.project_id == project_id else None


def export_filename(dataset: Dataset, split: str) -> str:
    # Dataset names are user text: keep the header safe and the file name portable.
    stem = re.sub(r"[^A-Za-z0-9_-]+", "-", dataset.name).strip("-") or "dataset"
    return f"{stem}-{split}.jsonl"


async def split_trace_ids(session: AsyncSession, dataset_id: uuid.UUID, split: str) -> list[str]:
    """The split's conversations, in a fixed order so every export of it is identical."""
    result = await session.scalars(
        select(DatasetItem.trace_id)
        .where(DatasetItem.dataset_id == dataset_id, DatasetItem.split == split)
        .order_by(DatasetItem.trace_id)
    )
    return list(result)


async def export_lines(client: Any, project_id: str, trace_ids: list[str]) -> AsyncIterator[str]:
    """One JSON line per conversation in chat fine-tuning format: {"messages": [...]},
    ending with the original model's reply. Reads only ClickHouse, so it can stream
    after the request's Postgres session is gone."""
    skipped = 0
    for start in range(0, len(trace_ids), EXPORT_CHUNK):
        chunk = trace_ids[start : start + EXPORT_CHUNK]
        # The conversion depends on the API the call used, which lives on the trace row.
        result = await client.query(
            "SELECT id, endpoint FROM traces FINAL "
            "WHERE project_id = {project_id:String} AND id IN {ids:Array(String)}",
            parameters={"project_id": project_id, "ids": chunk},
        )
        endpoints = {row["id"]: row["endpoint"] for row in rows_as_dicts(result)}
        conversations = await load_conversations(client, project_id, endpoints)
        for trace_id in chunk:
            conversation = conversations.get(trace_id)
            if conversation is None:
                skipped += 1
                continue
            input_messages, reply = conversation
            yield json.dumps({"messages": input_messages + reply}, ensure_ascii=False) + "\n"
    if skipped:
        log.warning("project %s export: skipped %d conversations whose traces are gone or unreadable",
                    project_id, skipped)
