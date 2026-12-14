import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from decant_shared.models import EvalTriggers

from app.evals.judge import Judge, check_scores, judge_triggers
from app.evals.services import FIRE_THRESHOLD
from app.settings import settings
from app.traces.normalize import Message
from app.traces.services import QueryClient, load_conversations, rows_as_dicts, utc_datetime

log = logging.getLogger(__name__)

BATCH_SIZE = 500
MAX_WAIT = timedelta(hours=1)
# Character budgets keep each trace well under d1's reliable ~64K-token range.
MAX_SYSTEM_CHARS = 8_000  # start of the system prompt
MAX_INPUT_CHARS = 60_000  # latest conversation turns
MAX_OUTPUT_CHARS = 40_000  # start of the reply
EVAL_COLUMNS = [
    "trace_id", "project_id", "trace_created_at", "trigger_version",
    "label", "scores", "judge_model", "evaluated_at",
]


Batch = list[tuple[str, datetime, str]]  # (trace_id, created_at, endpoint)


# Traces that can be graded but aren't yet: succeeded, have a stored response, not in trace_evals.
UNGRADED_WHERE = (
    "WHERE project_id = {project_id:String} "
    "AND created_at >= {since:DateTime64(3, 'UTC')} "
    "AND status < 400 "
    "AND id IN (SELECT id FROM trace_payloads "
    "WHERE project_id = {project_id:String} AND created_at >= {since:DateTime64(3, 'UTC')}) "
    "AND id NOT IN (SELECT trace_id FROM trace_evals WHERE project_id = {project_id:String}) "
)


async def pick_batch(client: QueryClient, project_id: str, since: datetime) -> Batch:
    """Oldest-first ungraded traces that can be graded."""
    result = await client.query(
        "SELECT id, created_at, endpoint FROM traces FINAL "
        + UNGRADED_WHERE
        + "ORDER BY created_at "
        "LIMIT {limit:UInt32}",
        parameters={"project_id": project_id, "since": utc_datetime(since), "limit": BATCH_SIZE},
    )
    return [
        (row["id"], utc_datetime(row["created_at"]), row["endpoint"])
        for row in rows_as_dicts(result)
    ]


def is_due(batch: Batch, now: datetime) -> bool:
    return len(batch) >= BATCH_SIZE or (bool(batch) and batch[0][1] <= now - MAX_WAIT)


def keep_head(messages: list[Message], budget: int) -> list[Message]:
    out = []
    for message in messages:
        if budget <= 0:
            break
        content = message["content"][:budget]
        out.append({**message, "content": content})
        budget -= len(content)
    return out


def keep_tail(messages: list[Message], budget: int) -> list[Message]:
    out = []
    for message in reversed(messages):
        if budget <= 0:
            break
        content = message["content"][-budget:]
        out.append({**message, "content": content})
        budget -= len(content)
    return out[::-1]


def build_state(
    judge_input: str, input_messages: list[Message], output_messages: list[Message]
) -> list[Message]:
    output = keep_head(output_messages, MAX_OUTPUT_CHARS)
    if judge_input == "output":
        return output
    has_system = bool(input_messages) and input_messages[0]["role"] == "system"
    system = keep_head(input_messages[:1], MAX_SYSTEM_CHARS) if has_system else []
    rest = input_messages[1:] if has_system else input_messages
    return system + keep_tail(rest, MAX_INPUT_CHARS) + output


async def load_states(
    client: QueryClient, project_id: str, batch: Batch, judge_input: str
) -> dict[str, list[Message]]:
    """trace_id -> normalized messages for the judge. Traces whose payload can't be rebuilt are left out."""
    endpoints = {trace_id: endpoint for trace_id, _, endpoint in batch}
    conversations = await load_conversations(client, project_id, endpoints)
    return {
        trace_id: build_state(judge_input, input_messages, reply)
        for trace_id, (input_messages, reply) in conversations.items()
    }


async def grade_project(
    client: Any,
    judge: Judge,
    project_id: uuid.UUID,
    trigger_set: EvalTriggers,
    since: datetime,
    now: datetime | None = None,
    force: bool = False,
) -> int:
    """Grade one batch for a project if it is due (or forced by "grade now").
    Returns how many traces were graded."""
    now = now or datetime.now(timezone.utc)
    batch = await pick_batch(client, str(project_id), since)
    if not batch or not (force or is_due(batch, now)):
        return 0

    states = await load_states(client, str(project_id), batch, trigger_set.judge_input)
    batch = [item for item in batch if item[0] in states]
    if not batch:
        return 0

    triggers = judge_triggers(trigger_set.triggers)
    graded = 0
    # Small judge calls, each saved as it lands: a slow CPU judge never hits the request timeout,
    # and a failure part-way keeps the chunks already graded.
    for start in range(0, len(batch), settings.judge_batch_size):
        chunk = batch[start : start + settings.judge_batch_size]
        scores = check_scores(
            await judge.grade(triggers, [states[trace_id] for trace_id, _, _ in chunk]),
            len(chunk),
            len(triggers),
        )
        # Written only after the judge succeeds: a failed chunk stays ungraded for a retry.
        evaluated_at = datetime.now(timezone.utc)
        await client.insert(
            "trace_evals",
            [
                (
                    trace_id,
                    str(project_id),
                    created_at,
                    trigger_set.version,
                    "bad" if any(score >= FIRE_THRESHOLD for score in row) else "good",
                    [float(score) for score in row],
                    judge.model_id,
                    evaluated_at,
                )
                for (trace_id, created_at, _), row in zip(chunk, scores)
            ],
            column_names=EVAL_COLUMNS,
        )
        graded += len(chunk)
    return graded
