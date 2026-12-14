import json
import logging
from datetime import datetime, timezone
from typing import Any, Protocol

from app.evals.services import FIRE_THRESHOLD
from app.traces.cursors import CursorError, decode_cursor, encode_cursor
from app.traces.normalize import Message, normalize_input, normalize_response
from app.traces.models import (
    FiredTrigger,
    TraceDetail,
    TraceEval,
    TraceRequest,
    TraceStats,
    TraceSummary,
)

log = logging.getLogger(__name__)

TRACE_COLUMNS = (
    "id",
    "created_at",
    "provider",
    "endpoint",
    "model",
    "stream",
    "status",
    "error",
    "latency_ms",
    "ttft_ms",
    "input_tokens",
    "output_tokens",
    "cached_tokens",
    "client_disconnected",
)
TRACE_SELECT = ", ".join(TRACE_COLUMNS)
TRACE_FROM = "FROM traces FINAL"


class TraceValidationError(ValueError):
    pass


class TraceNotFound(Exception):
    pass


class QueryClient(Protocol):
    async def query(
        self, query: str, parameters: dict[str, Any] | None = None
    ) -> Any: ...


def utc_datetime(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def hash_hex(value: Any) -> str:
    if isinstance(value, bytes):
        return value.hex()
    return bytes(value).hex()


def rows_as_dicts(result: Any) -> list[dict[str, Any]]:
    return [
        dict(zip(result.column_names, row, strict=True)) for row in result.result_rows
    ]


def row_to_summary(row: dict[str, Any]) -> TraceSummary:
    return TraceSummary(
        id=row["id"],
        created_at=utc_datetime(row["created_at"]),
        provider=row["provider"],
        endpoint=row["endpoint"],
        model=row["model"],
        stream=bool(row["stream"]),
        status=row["status"],
        error=row["error"] or "",
        latency_ms=row["latency_ms"],
        ttft_ms=row["ttft_ms"],
        input_tokens=row["input_tokens"],
        output_tokens=row["output_tokens"],
        cached_tokens=row["cached_tokens"],
        client_disconnected=bool(row["client_disconnected"]),
    )


async def list_traces(
    client: QueryClient,
    project_id: str,
    *,
    limit: int = 50,
    cursor: str | None = None,
    endpoint: str | None = None,
    provider: str | None = None,
    model: str | None = None,
    status: int | None = None,
    errors_only: bool = False,
    since: datetime | None = None,
    until: datetime | None = None,
    eval_label: str | None = None,
) -> tuple[list[TraceSummary], str | None]:
    if since is not None:
        since = utc_datetime(since)
    if until is not None:
        until = utc_datetime(until)
    if since is not None and until is not None and since >= until:
        raise TraceValidationError("since must be earlier than until")

    parameters: dict[str, Any] = {"project_id": project_id}
    conditions = ["project_id = {project_id:String}"]

    if cursor is not None:
        try:
            cursor_created_at, cursor_id = decode_cursor(cursor)
        except CursorError as exc:
            raise TraceValidationError("invalid cursor") from exc
        parameters["cursor_created_at"] = cursor_created_at
        parameters["cursor_id"] = cursor_id
        conditions.append(
            "(created_at < {cursor_created_at:DateTime64(3, 'UTC')} "
            "OR (created_at = {cursor_created_at:DateTime64(3, 'UTC')} "
            "AND id < {cursor_id:String}))"
        )
    if endpoint:
        parameters["endpoint"] = endpoint
        conditions.append("endpoint = {endpoint:String}")
    if provider:
        parameters["provider"] = provider
        conditions.append("provider = {provider:String}")
    if model:
        parameters["model"] = model
        conditions.append("model = {model:String}")
    if status is not None:
        parameters["status"] = status
        conditions.append("status = {status:UInt16}")
    if errors_only:
        conditions.append("status >= 400")
    if since is not None:
        parameters["since"] = since
        conditions.append("created_at >= {since:DateTime64(3, 'UTC')}")
    if until is not None:
        parameters["until"] = until
        conditions.append("created_at < {until:DateTime64(3, 'UTC')}")
    if eval_label is not None:
        parameters["eval_label"] = eval_label
        conditions.append(
            "id IN (SELECT trace_id FROM trace_evals FINAL "
            "WHERE project_id = {project_id:String} AND label = {eval_label:String})"
        )

    query = (
        f"SELECT {TRACE_SELECT} {TRACE_FROM} "
        f"WHERE {' AND '.join(conditions)} "
        "ORDER BY created_at DESC, id DESC "
        "LIMIT {limit:UInt32}"
    )
    parameters["limit"] = limit + 1

    result = await client.query(query, parameters=parameters)
    rows = rows_as_dicts(result)
    summaries = [row_to_summary(row) for row in rows[:limit]]
    next_cursor = None
    if len(rows) > limit and summaries:
        last = summaries[-1]
        next_cursor = encode_cursor(last.created_at, last.id)
    return summaries, next_cursor


async def get_trace_stats(
    client: QueryClient,
    project_id: str,
    *,
    since: datetime | None = None,
    until: datetime | None = None,
) -> TraceStats:
    if since is not None:
        since = utc_datetime(since)
    if until is not None:
        until = utc_datetime(until)
    if since is not None and until is not None and since >= until:
        raise TraceValidationError("since must be earlier than until")

    parameters: dict[str, Any] = {"project_id": project_id}
    conditions = ["project_id = {project_id:String}"]
    if since is not None:
        parameters["since"] = since
        conditions.append("created_at >= {since:DateTime64(3, 'UTC')}")
    if until is not None:
        parameters["until"] = until
        conditions.append("created_at < {until:DateTime64(3, 'UTC')}")

    query = (
        "SELECT "
        "count() AS trace_count, "
        "countIf(status >= 400) AS error_count, "
        "if(count() = 0, NULL, quantile(0.5)(latency_ms)) AS p50_latency_ms, "
        "if(count() = 0, NULL, quantile(0.95)(latency_ms)) AS p95_latency_ms, "
        "sum(input_tokens) AS input_tokens, "
        "sum(output_tokens) AS output_tokens, "
        "sum(cached_tokens) AS cached_tokens "
        f"{TRACE_FROM} "
        f"WHERE {' AND '.join(conditions)}"
    )
    result = await client.query(query, parameters=parameters)
    rows = rows_as_dicts(result)
    if not rows:
        return TraceStats(
            trace_count=0,
            error_count=0,
            error_rate=0.0,
            p50_latency_ms=None,
            p95_latency_ms=None,
            input_tokens=0,
            output_tokens=0,
            cached_tokens=0,
        )

    row = rows[0]
    trace_count = int(row["trace_count"])
    error_count = int(row["error_count"])
    return TraceStats(
        trace_count=trace_count,
        error_count=error_count,
        error_rate=error_count / trace_count if trace_count else 0.0,
        p50_latency_ms=(
            int(round(row["p50_latency_ms"]))
            if trace_count and row["p50_latency_ms"] is not None
            else None
        ),
        p95_latency_ms=(
            int(round(row["p95_latency_ms"]))
            if trace_count and row["p95_latency_ms"] is not None
            else None
        ),
        input_tokens=int(row["input_tokens"] or 0),
        output_tokens=int(row["output_tokens"] or 0),
        cached_tokens=int(row["cached_tokens"] or 0),
    )


async def get_trace(
    client: QueryClient, project_id: str, trace_id: str
) -> TraceDetail:
    trace = await _get_trace_summary(client, project_id, trace_id)
    if trace is None:
        raise TraceNotFound

    payload_result = await client.query(
        "SELECT config_hash, message_hashes, response_hash "
        "FROM trace_payloads FINAL "
        "WHERE project_id = {project_id:String} AND id = {trace_id:String} "
        "ORDER BY created_at DESC LIMIT 1",
        parameters={"project_id": project_id, "trace_id": trace_id},
    )
    payload_rows = rows_as_dicts(payload_result)
    if not payload_rows:
        return TraceDetail(
            trace=trace,
            request=None,
            response=None,
            payload_available=False,
        )

    payload = payload_rows[0]
    config_hash = hash_hex(payload["config_hash"])
    message_hashes = [hash_hex(value) for value in payload["message_hashes"]]
    response_hash = hash_hex(payload["response_hash"])
    blobs = await get_blobs(
        client, {config_hash, response_hash, *message_hashes}
    )

    try:
        config = json.loads(blobs[config_hash])
        messages = [json.loads(blobs[value]) for value in message_hashes]
        response = json.loads(blobs[response_hash])
    except (KeyError, TypeError, ValueError):
        return TraceDetail(
            trace=trace,
            request=None,
            response=None,
            payload_available=False,
        )

    if not isinstance(config, dict) or not isinstance(messages, list):
        return TraceDetail(
            trace=trace,
            request=None,
            response=None,
            payload_available=False,
        )

    return TraceDetail(
        trace=trace,
        request=TraceRequest(config=config, messages=messages),
        response=response,
        payload_available=True,
    )


async def _get_trace_summary(
    client: QueryClient, project_id: str, trace_id: str
) -> TraceSummary | None:
    result = await client.query(
        f"SELECT {TRACE_SELECT} {TRACE_FROM} "
        "WHERE project_id = {project_id:String} AND id = {trace_id:String} "
        "ORDER BY created_at DESC LIMIT 1",
        parameters={"project_id": project_id, "trace_id": trace_id},
    )
    rows = rows_as_dicts(result)
    return row_to_summary(rows[0]) if rows else None


async def get_blobs(
    client: QueryClient, hashes: set[str]
) -> dict[str, str]:
    if not hashes:
        return {}
    result = await client.query(
        "SELECT hash, content FROM blobs FINAL "
        "WHERE hash IN (SELECT unhex(arrayJoin({hashes:Array(String)})))",
        parameters={"hashes": sorted(hashes)},
    )
    return {
        hash_hex(row["hash"]): row["content"]
        for row in rows_as_dicts(result)
    }


async def attach_evals(
    client: QueryClient,
    project_id: str,
    summaries: list[TraceSummary],
    triggers_by_version: dict[int, list[str]],
) -> None:
    """Fill `summary.eval` in place; traces without a grade stay None (pending)."""
    if not summaries or not triggers_by_version:
        return
    result = await client.query(
        "SELECT trace_id, label, trigger_version, scores FROM trace_evals FINAL "
        "WHERE project_id = {project_id:String} AND trace_id IN {ids:Array(String)}",
        parameters={"project_id": project_id, "ids": [s.id for s in summaries]},
    )
    evals = {row["trace_id"]: row for row in rows_as_dicts(result)}
    for summary in summaries:
        row = evals.get(summary.id)
        if row is None:
            continue
        texts = triggers_by_version.get(row["trigger_version"], [])
        summary.eval = TraceEval(
            label=row["label"],
            trigger_version=row["trigger_version"],
            fired=[
                FiredTrigger(trigger=text, score=score)
                for text, score in zip(texts, row["scores"])
                if score >= FIRE_THRESHOLD
            ],
        )


async def load_conversations(
    client: QueryClient, project_id: str, endpoints: dict[str, str]
) -> dict[str, tuple[list[Message], list[Message]]]:
    """trace_id -> (input messages, reply messages), rebuilt from stored blobs and normalized.
    `endpoints` maps each trace id to its endpoint. Traces whose payload can't be rebuilt are left out."""
    if not endpoints:
        return {}
    result = await client.query(
        "SELECT id, config_hash, message_hashes, response_hash FROM trace_payloads FINAL "
        "WHERE project_id = {project_id:String} AND id IN {ids:Array(String)}",
        parameters={"project_id": project_id, "ids": list(endpoints)},
    )
    payloads = {
        row["id"]: (
            hash_hex(row["config_hash"]),
            [hash_hex(h) for h in row["message_hashes"]],
            hash_hex(row["response_hash"]),
        )
        for row in rows_as_dicts(result)
    }
    blobs = await get_blobs(
        client,
        {h for config, messages, response in payloads.values() for h in (config, *messages, response)},
    )

    conversations = {}
    for trace_id, (config_hash, message_hashes, response_hash) in payloads.items():
        try:
            config = json.loads(blobs[config_hash])
            messages = [json.loads(blobs[h]) for h in message_hashes]
            response = json.loads(blobs[response_hash])
        except (KeyError, ValueError):
            log.warning("trace %s: payload incomplete, skipping", trace_id)
            continue
        endpoint = endpoints[trace_id]
        conversations[trace_id] = (
            normalize_input(endpoint, config, messages),
            normalize_response(endpoint, response),
        )
    return conversations
