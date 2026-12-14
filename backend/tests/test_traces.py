import asyncio
from datetime import datetime, timezone

import pytest

from app.traces.cursors import CursorError, decode_cursor, encode_cursor
from app.traces.services import (
    TRACE_COLUMNS,
    TraceNotFound,
    TraceValidationError,
    attach_evals,
    get_trace,
    get_trace_stats,
    list_traces,
)


class Result:
    def __init__(self, column_names, result_rows):
        self.column_names = column_names
        self.result_rows = result_rows


class FakeClient:
    def __init__(self, results):
        self.results = list(results)
        self.queries = []

    async def query(self, query, parameters=None):
        self.queries.append((query, parameters))
        return self.results.pop(0)


def trace_row(trace_id, created_at, *, status=200, error=""):
    return (
        trace_id,
        created_at,
        "openai",
        "chat.completions",
        "gpt-4.1-mini",
        1,
        status,
        error,
        842,
        186,
        1284,
        212,
        0,
        0,
    )


def test_cursor_round_trip():
    created_at = datetime(2026, 12, 3, 9, 42, 18, tzinfo=timezone.utc)
    trace_id = "a" * 32
    decoded_at, decoded_id = decode_cursor(encode_cursor(created_at, trace_id))
    assert decoded_at == created_at
    assert decoded_id == trace_id


def test_invalid_cursor():
    with pytest.raises(CursorError):
        decode_cursor("not-a-cursor")


def test_list_traces_paginates_with_last_returned_row():
    first = datetime(2026, 12, 3, 10, 0)
    second = datetime(2026, 12, 3, 9, 0)
    third = datetime(2026, 12, 3, 8, 0)
    rows = [
        trace_row("a" * 32, first),
        trace_row("b" * 32, second),
        trace_row("c" * 32, third),
    ]
    client = FakeClient([Result(TRACE_COLUMNS, rows)])

    traces, next_cursor = asyncio.run(
        list_traces(client, "project-id", limit=2, errors_only=True)
    )

    assert [trace.id for trace in traces] == ["a" * 32, "b" * 32]
    assert next_cursor is not None
    assert traces[0].created_at.tzinfo is not None
    cursor_at, cursor_id = decode_cursor(next_cursor)
    assert cursor_at == second.replace(tzinfo=timezone.utc)
    assert cursor_id == "b" * 32
    assert client.queries[0][1]["limit"] == 3
    assert "status >= 400" in client.queries[0][0]


def test_get_trace_rebuilds_payload():
    created_at = datetime(2026, 12, 3, 9, 42, 18, tzinfo=timezone.utc)
    trace_id = "d" * 32
    config_hash = b"\x01" * 16
    message_hash = b"\x02" * 16
    response_hash = b"\x03" * 16
    client = FakeClient(
        [
            Result(TRACE_COLUMNS, [trace_row(trace_id, created_at)]),
            Result(
                ["config_hash", "message_hashes", "response_hash"],
                [(config_hash, [message_hash], response_hash)],
            ),
            Result(
                ["hash", "content"],
                [
                    (config_hash, '{"model":"gpt-4.1-mini"}'),
                    (message_hash, '{"role":"user","content":"hello"}'),
                    (response_hash, '{"role":"assistant","content":"hi"}'),
                ],
            ),
        ]
    )

    detail = asyncio.run(get_trace(client, "project-id", trace_id))

    assert detail.payload_available is True
    assert detail.request is not None
    assert detail.request.config["model"] == "gpt-4.1-mini"
    assert detail.request.messages == [{"role": "user", "content": "hello"}]
    assert detail.response == {"role": "assistant", "content": "hi"}
    assert "hash IN (SELECT unhex(" in client.queries[2][0]


def test_get_trace_without_payload():
    created_at = datetime(2026, 12, 3, 9, 42, 18, tzinfo=timezone.utc)
    trace_id = "e" * 32
    client = FakeClient(
        [
            Result(TRACE_COLUMNS, [trace_row(trace_id, created_at, status=429)]),
            Result(["config_hash", "message_hashes", "response_hash"], []),
        ]
    )

    detail = asyncio.run(get_trace(client, "project-id", trace_id))

    assert detail.payload_available is False
    assert detail.request is None
    assert detail.response is None


def test_get_trace_missing():
    client = FakeClient([Result(TRACE_COLUMNS, [])])
    with pytest.raises(TraceNotFound):
        asyncio.run(get_trace(client, "project-id", "f" * 32))


def test_trace_stats():
    created_at = datetime(2026, 12, 3, 10, 0)
    client = FakeClient(
        [
            Result(
                [
                    "trace_count",
                    "error_count",
                    "p50_latency_ms",
                    "p95_latency_ms",
                    "input_tokens",
                    "output_tokens",
                    "cached_tokens",
                ],
                [(3, 1, 120.4, 900.6, 300, 90, 12)],
            )
        ]
    )

    stats = asyncio.run(
        get_trace_stats(
            client,
            "project-id",
            since=datetime(2026, 12, 1, tzinfo=timezone.utc),
            until=datetime(2026, 12, 4, tzinfo=timezone.utc),
        )
    )

    assert stats.trace_count == 3
    assert stats.error_count == 1
    assert stats.error_rate == pytest.approx(1 / 3)
    assert stats.p50_latency_ms == 120
    assert stats.p95_latency_ms == 901
    assert stats.input_tokens == 300
    assert stats.output_tokens == 90
    assert stats.cached_tokens == 12
    query, parameters = client.queries[0]
    assert "countIf(status >= 400)" in query
    assert "created_at >= {since:DateTime64(3, 'UTC')}" in query
    assert "created_at < {until:DateTime64(3, 'UTC')}" in query
    assert parameters["project_id"] == "project-id"


def test_trace_stats_empty():
    client = FakeClient(
        [
            Result(
                [
                    "trace_count",
                    "error_count",
                    "p50_latency_ms",
                    "p95_latency_ms",
                    "input_tokens",
                    "output_tokens",
                    "cached_tokens",
                ],
                [(0, 0, None, None, 0, 0, 0)],
            )
        ]
    )

    stats = asyncio.run(get_trace_stats(client, "project-id"))

    assert stats.trace_count == 0
    assert stats.error_rate == 0
    assert stats.p50_latency_ms is None
    assert stats.p95_latency_ms is None


def test_trace_stats_rejects_reversed_window():
    client = FakeClient([])
    with pytest.raises(TraceValidationError):
        asyncio.run(
            get_trace_stats(
                client,
                "project-id",
                since=datetime(2026, 12, 4, tzinfo=timezone.utc),
                until=datetime(2026, 12, 3, tzinfo=timezone.utc),
            )
        )


EVAL_COLUMNS = ["trace_id", "label", "trigger_version", "scores"]


def summaries(*trace_ids):
    created_at = datetime(2026, 12, 3, 10, 0)
    client = FakeClient(
        [Result(TRACE_COLUMNS, [trace_row(t, created_at) for t in trace_ids])]
    )
    traces, _ = asyncio.run(list_traces(client, "project-id"))
    return traces


def test_attach_evals_bad_good_pending():
    bad, good, pending = "a" * 32, "b" * 32, "c" * 32
    traces = summaries(bad, good, pending)
    client = FakeClient(
        [
            Result(
                EVAL_COLUMNS,
                [(bad, "bad", 2, [0.91, 0.1]), (good, "good", 2, [0.2, 0.3])],
            )
        ]
    )
    triggers = {1: ["old rule"], 2: ["invents a price", "wrong language"]}

    asyncio.run(attach_evals(client, "project-id", traces, triggers))

    by_id = {t.id: t for t in traces}
    assert by_id[bad].eval.label == "bad"
    assert by_id[bad].eval.trigger_version == 2
    assert [(f.trigger, round(f.score, 2)) for f in by_id[bad].eval.fired] == [
        ("invents a price", 0.91)
    ]
    assert by_id[good].eval.label == "good"
    assert by_id[good].eval.fired == []
    assert by_id[pending].eval is None
    query, parameters = client.queries[0]
    assert "trace_evals FINAL" in query
    assert parameters["ids"] == [bad, good, pending]


def test_attach_evals_skips_query_without_triggers():
    traces = summaries("a" * 32)
    client = FakeClient([])

    asyncio.run(attach_evals(client, "project-id", traces, {}))

    assert client.queries == []
    assert traces[0].eval is None
