from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict


class FiredTrigger(BaseModel):
    trigger: str
    score: float


class TraceEval(BaseModel):
    label: Literal["good", "bad"]
    trigger_version: int
    fired: list[FiredTrigger]


class TraceSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    created_at: datetime
    provider: str
    endpoint: str
    model: str
    stream: bool
    status: int
    error: str
    latency_ms: int
    ttft_ms: int | None
    input_tokens: int | None
    output_tokens: int | None
    cached_tokens: int | None
    client_disconnected: bool
    eval: TraceEval | None = None  # None until the judge has graded this trace


class TraceRequest(BaseModel):
    config: dict[str, Any]
    messages: list[Any]


class TraceDetail(BaseModel):
    trace: TraceSummary
    request: TraceRequest | None
    response: Any | None
    payload_available: bool


class TraceListResponse(BaseModel):
    traces: list[TraceSummary]
    next_cursor: str | None


class TraceStats(BaseModel):
    trace_count: int
    error_count: int
    error_rate: float
    p50_latency_ms: int | None
    p95_latency_ms: int | None
    input_tokens: int
    output_tokens: int
    cached_tokens: int
