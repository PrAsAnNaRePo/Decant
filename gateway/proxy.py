import asyncio
import json
import logging
import re
import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import datetime, timezone

import httpx
from fastapi import Request, Response
from fastapi.responses import StreamingResponse

from settings import settings
from tracer import Record, Tracer, canonical_json, content_hash, make_conv_key

log = logging.getLogger(__name__)

SSE_LINE_ENDING = rb"(?:\r\n|(?<!\r)\n|\r(?!\n))"
SSE_FRAME_SEPARATOR = re.compile(SSE_LINE_ENDING + SSE_LINE_ENDING)


@dataclass(frozen=True)
class Route:
    provider: str
    kind: str
    path: str
    name: str


ROUTES = {
    "chat": Route("openai", "chat.completions", "/v1/chat/completions", "openai_chat"),
    "responses": Route("openai", "responses", "/v1/responses", "openai_responses"),
    "messages": Route("anthropic", "messages", "/v1/messages", "anthropic_messages"),
}

FORWARD_REQUEST_HEADERS = {
    "openai": ("openai-organization", "openai-project", "openai-beta"),
    "anthropic": ("anthropic-version", "anthropic-beta"),
}
RESPONSE_HEADER_EXACT = {"content-type", "retry-after", "request-id", "x-request-id"}
RESPONSE_HEADER_PREFIXES = ("x-ratelimit", "anthropic-ratelimit", "openai-")


def error_body(route: Route, code: str, message: str) -> dict:
    return {"type": "error", "error": {"type": code, "message": message}} if route.provider == "anthropic" else {"error": {"message": message, "type": code, "param": None, "code": code}}

def error_response(route: Route, status: int, code: str, message: str) -> Response:
    return Response(json.dumps(error_body(route, code, message)), status_code=status, media_type="application/json")


async def iter_sse_frames(chunks: AsyncIterator[bytes]) -> AsyncIterator[bytes]:
    buffer = bytearray()
    async for chunk in chunks:
        buffer.extend(chunk)
        while match := SSE_FRAME_SEPARATOR.search(buffer):
            end = match.end()
            yield bytes(buffer[:end])
            del buffer[:end]
    if buffer:
        yield bytes(buffer)


def sse_payload(frame: bytes) -> dict | None:
    data_lines = []
    for line in re.split(rb"\r\n|\r|\n", frame):
        if line.startswith(b"data:"):
            data = line[5:]
            if data.startswith(b" "):
                data = data[1:]
            data_lines.append(data)
    if not data_lines:
        return None

    try:
        payload = json.loads(b"\n".join(data_lines))
    except (ValueError, UnicodeDecodeError):
        return None

    return payload if isinstance(payload, dict) else None


def is_usage_only(payload: dict) -> bool:
    return payload.get("choices") == [] and payload.get("usage") is not None


class Assembly:
    def message(self):
        raise NotImplementedError


class StreamAssembly(Assembly):
    def __init__(self):
        self.role = "assistant"
        self.content: list[str] = []
        self.tool_calls: dict[int, dict] = {}

    def add(self, delta: dict) -> None:
        role = delta.get("role")
        if isinstance(role, str):
            self.role = role

        content = delta.get("content")
        if isinstance(content, str):
            self.content.append(content)

        for tool_call in delta.get("tool_calls") or []:
            if not isinstance(tool_call, dict):
                continue
            index = tool_call.get("index", 0)
            current = self.tool_calls.setdefault(
                index, {"id": None, "type": "function", "function": {"name": None, "arguments": ""}}
            )
            if tool_call.get("id"):
                current["id"] = tool_call["id"]
            if tool_call.get("type"):
                current["type"] = tool_call["type"]
            function = tool_call.get("function") or {}
            if function.get("name"):
                current["function"]["name"] = function["name"]
            if function.get("arguments"):
                current["function"]["arguments"] += function["arguments"]

    def message(self) -> dict | None:
        content = "".join(self.content)
        if not content and not self.tool_calls:
            return None
        message = {"role": self.role, "content": content or None}
        if self.tool_calls:
            message["tool_calls"] = [self.tool_calls[index] for index in sorted(self.tool_calls)]
        return message


class ResponsesAssembly(Assembly):
    def __init__(self):
        self.items: dict[int, dict] = {}
        self.output: list | None = None

    def done(self, payload: dict) -> None:
        item = payload.get("item")
        if not isinstance(item, dict):
            return
        index = payload.get("output_index")
        if not isinstance(index, int):
            index = len(self.items)
        self.items[index] = item

    def complete(self, response: dict) -> None:
        output = response.get("output")
        if isinstance(output, list):
            self.output = output

    def message(self) -> list | None:
        if self.output is not None:
            return self.output
        if self.items:
            return [self.items[index] for index in sorted(self.items)]
        return None


class AnthropicAssembly(Assembly):
    def __init__(self):
        self.blocks: dict[int, dict] = {}
        self.partial_json: dict[int, str] = {}

    @staticmethod
    def _index(payload: dict) -> int:
        index = payload.get("index")
        return index if isinstance(index, int) else 0

    def start(self, payload: dict) -> None:
        block = payload.get("content_block")
        if not isinstance(block, dict):
            return
        index = self._index(payload)
        block = dict(block)
        if block.get("type") == "tool_use":
            block["input"] = {}
            self.partial_json[index] = ""
        self.blocks[index] = block

    def delta(self, payload: dict) -> None:
        delta = payload.get("delta")
        if not isinstance(delta, dict):
            return
        index = self._index(payload)
        block = self.blocks.setdefault(index, {"type": "text", "text": ""})
        kind = delta.get("type")
        if kind == "text_delta" and isinstance(delta.get("text"), str):
            block["text"] = block.get("text", "") + delta["text"]
        elif kind == "thinking_delta" and isinstance(delta.get("thinking"), str):
            block["thinking"] = block.get("thinking", "") + delta["thinking"]
        elif kind == "input_json_delta" and isinstance(delta.get("partial_json"), str):
            self.partial_json[index] = self.partial_json.get(index, "") + delta["partial_json"]

    def stop(self, payload: dict) -> None:
        index = self._index(payload)
        block = self.blocks.get(index)
        if block is None or block.get("type") != "tool_use":
            return
        raw = self.partial_json.pop(index, "")
        if raw:
            try:
                block["input"] = json.loads(raw)
            except ValueError:
                block["input"] = raw

    def message(self) -> dict | None:
        if not self.blocks:
            return None
        return {"role": "assistant", "content": [self.blocks[index] for index in sorted(self.blocks)]}


@dataclass
class Capture:
    id: str
    project_id: str
    created_at: datetime
    conv_key: int
    model: str
    config_hash: bytes
    message_hashes: list[bytes]
    blobs: dict[bytes, str]
    assembly: Assembly = field(default_factory=StreamAssembly)
    response_hash: bytes | None = None
    usage: dict | None = None
    first_token_at: float | None = None
    error: str = ""
    client_disconnected: bool = False


def build_capture(route: Route, body: dict, project_id: str) -> Capture:
    message_key = "input" if route.kind == "responses" else "messages"
    config = {key: value for key, value in body.items() if key != message_key}
    config_data = canonical_json(config)
    config_hash = content_hash(config_data)
    blobs = {config_hash: config_data.decode()}
    message_hashes = []
    messages = body.get(message_key)
    if not isinstance(messages, list):
        messages = [messages] if messages is not None else []
    for message in messages:
        data = canonical_json(message)
        digest = content_hash(data)
        message_hashes.append(digest)
        blobs[digest] = data.decode()

    if route.kind == "responses":
        assembly = ResponsesAssembly()
    elif route.kind == "messages":
        assembly = AnthropicAssembly()
    else:
        assembly = StreamAssembly()

    return Capture(
        id=uuid.uuid4().hex,
        project_id=project_id,
        created_at=datetime.now(timezone.utc),
        conv_key=make_conv_key(),
        model=str(body.get("model") or ""),
        config_hash=config_hash,
        message_hashes=message_hashes,
        blobs=blobs,
        assembly=assembly,
    )


def add_response_blob(capture: Capture, message) -> None:
    data = canonical_json(message)
    digest = content_hash(data)
    capture.blobs[digest] = data.decode()
    capture.response_hash = digest


def as_int(value) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def usage_counts(kind: str, usage: dict | None) -> tuple[int | None, int | None, int | None]:
    if not isinstance(usage, dict):
        return None, None, None
    if kind == "chat.completions":
        details = usage.get("prompt_tokens_details")
        cached = details.get("cached_tokens") if isinstance(details, dict) else None
        return as_int(usage.get("prompt_tokens")), as_int(usage.get("completion_tokens")), as_int(cached)
    if kind == "responses":
        details = usage.get("input_tokens_details")
        cached = details.get("cached_tokens") if isinstance(details, dict) else None
        return as_int(usage.get("input_tokens")), as_int(usage.get("output_tokens")), as_int(cached)
    return as_int(usage.get("input_tokens")), as_int(usage.get("output_tokens")), as_int(usage.get("cache_read_input_tokens"))


class Gateway:
    def __init__(self):
        self.max_body_bytes = 1024 * 1024 * 50
        self.default_anthropic_version = "2026-10-21"
        self.upstream_openai = settings.upstream_openai_url
        self.upstream_anthropic = settings.upstream_anthropic_url
        self.tracer = Tracer(
            host=settings.clickhouse_host,
            port=settings.clickhouse_port,
            username=settings.clickhouse_username,
            password=settings.clickhouse_password,
            secure=settings.clickhouse_secure,
            max_queue_size=settings.clickhouse_max_queue_size,
            database=settings.clickhouse_trace_db,
        )
        self.client = httpx.AsyncClient(
            timeout=httpx.Timeout(connect=10.0, read=600.0, write=30.0, pool=30.0),
            limits=httpx.Limits(max_connections=1000, max_keepalive_connections=200),
        )

    def upstream_headers(self, route: Route, request: Request, provider_key: str) -> dict:
        headers = {"content-type": "application/json", "accept-encoding": "identity"}
        if request.headers.get("accept"):
            headers["accept"] = request.headers["accept"]
        if route.provider == "openai":
            headers["authorization"] = f"Bearer {provider_key}"
        else:
            headers["x-api-key"] = provider_key
            headers["anthropic-version"] = self.default_anthropic_version
        for name in FORWARD_REQUEST_HEADERS[route.provider]:
            if request.headers.get(name):
                headers[name] = request.headers[name]
        return headers

    def filter_response_headers(self, headers: httpx.Headers) -> dict:
        out = {}
        for name, value in headers.items():
            low = name.lower()
            if low in RESPONSE_HEADER_EXACT or low.startswith(RESPONSE_HEADER_PREFIXES):
                out[name] = value
        return out
    
    async def handle(self, request: Request, route: Route, project_id: str) -> Response:
        t0 = time.perf_counter()
        length = request.headers.get("content-length")
        if length and length.isdigit() and int(length) > self.max_body_bytes:
            return error_response(route, 413, "invalid_request_error", "Request body too large.")
        raw = await request.body()
        try:
            body = json.loads(raw)
        except ValueError:
            body = None
        if not isinstance(body, dict):
            return error_response(route, 400, "invalid_request_error", "Request body must be a JSON object.")

        provider_key = request.headers.get("x-provider-key")
        if not provider_key:
            return error_response(
                route, 400, "invalid_request_error",
                f"No {route.provider} API key provided in the request headers. Please provide a valid API key in the 'x-provider-key' header.",
            )

        capture = None
        try:
            capture = build_capture(route, body, project_id)
        except Exception:
            log.exception("failed to build trace capture")
        stream = body.get("stream") is True
        injected_usage = False
        if route.kind == "chat.completions" and stream:
            options = body.get("stream_options") or {}
            if not options.get("include_usage"):
                upstream_body = {**body, "stream_options": {**options, "include_usage": True}}
                raw = json.dumps(upstream_body).encode()
                injected_usage = True
        
        url = (self.upstream_openai if route.provider == "openai" else self.upstream_anthropic) + route.path
        headers = self.upstream_headers(route, request, provider_key)
        ctx = dict(route=route, body=body, stream=stream, t0=t0, capture=capture)

        if not stream:
            return await self._forward_json(url, headers, raw, ctx)
        return await self._forward_stream(url, headers, raw, ctx, injected_usage)

    async def _forward_json(self, url, headers, raw, ctx) -> Response:
        try:
            upstream = await self.client.post(url, content=raw, headers=headers)
        except httpx.HTTPError as exc:
            return await self._connection_failed(ctx, exc)

        capture = ctx.get("capture")
        if capture is not None:
            self._capture_json(capture, ctx["route"], upstream)
            self._record(ctx, capture, upstream.status_code)

        return Response(upstream.content, status_code=upstream.status_code,
                        headers=self.filter_response_headers(upstream.headers))

    async def _forward_stream(self, url, headers, raw, ctx, injected_usage: bool) -> Response:
        try:
            upstream = await self.client.send(
                self.client.build_request("POST", url, content=raw, headers=headers), stream=True)
        except httpx.HTTPError as exc:
            return await self._connection_failed(ctx, exc)

        capture = ctx.get("capture")
        if upstream.status_code >= 400:
            try:
                content = await upstream.aread()
            finally:
                await upstream.aclose()
            if capture is not None:
                capture.error = content.decode(errors="replace")[:4000]
                self._record(ctx, capture, upstream.status_code)
            return Response(content, status_code=upstream.status_code,
                            headers=self.filter_response_headers(upstream.headers))

        async def stream_body():
            completed = False
            try:
                if capture is None and not injected_usage:
                    async for chunk in upstream.aiter_bytes():
                        yield chunk
                    completed = True
                    return

                async for frame in iter_sse_frames(upstream.aiter_bytes()):
                    payload = sse_payload(frame) if capture is not None or injected_usage else None
                    if payload is not None:
                        if capture is not None:
                            self._observe(capture, ctx["route"], payload)
                        if injected_usage and is_usage_only(payload):
                            continue
                    yield frame
                completed = True
            except asyncio.CancelledError:
                if capture is not None:
                    capture.client_disconnected = True
                raise
            except Exception as exc:
                if capture is not None:
                    capture.error = capture.error or f"{type(exc).__name__}: {exc}"
                raise
            finally:
                if capture is not None:
                    if not completed and not capture.error:
                        capture.client_disconnected = True
                    self._record(ctx, capture, upstream.status_code)
                await upstream.aclose()

        response_headers = self.filter_response_headers(upstream.headers)
        response_headers.update({
            "cache-control": "no-cache",
            "x-accel-buffering": "no",
        })
        return StreamingResponse(
            stream_body(),
            status_code=upstream.status_code,
            headers=response_headers,
        )

    @staticmethod
    def _mark_token(capture: Capture) -> None:
        if capture.first_token_at is None:
            capture.first_token_at = time.perf_counter()

    @staticmethod
    def _mark_error(capture: Capture, payload: dict) -> None:
        error = payload.get("error") or payload.get("message")
        response = payload.get("response")
        if not error and isinstance(response, dict):
            error = response.get("error")
        if isinstance(error, dict):
            error = error.get("message") or error.get("type")
        if error:
            capture.error = str(error)[:4000]

    def _observe(self, capture: Capture, route: Route, payload: dict) -> None:
        if route.kind == "chat.completions":
            self._observe_chat(capture, payload)
        elif route.kind == "responses":
            self._observe_responses(capture, payload)
        else:
            self._observe_anthropic(capture, payload)

    def _observe_chat(self, capture: Capture, payload: dict) -> None:
        if payload.get("error"):
            self._mark_error(capture, payload)
            return

        usage = payload.get("usage")
        if isinstance(usage, dict):
            capture.usage = usage

        choices = payload.get("choices")
        if not isinstance(choices, list):
            return
        for choice in choices:
            if not isinstance(choice, dict):
                continue
            delta = choice.get("delta")
            if not isinstance(delta, dict):
                continue
            if delta.get("content") or delta.get("tool_calls"):
                self._mark_token(capture)
            capture.assembly.add(delta)

    def _observe_responses(self, capture: Capture, payload: dict) -> None:
        kind = payload.get("type")
        if kind in ("response.output_text.delta", "response.function_call_arguments.delta",
                    "response.reasoning_text.delta", "response.reasoning_summary_text.delta"):
            self._mark_token(capture)
        if kind == "response.output_item.done":
            capture.assembly.done(payload)
        elif kind == "response.completed":
            response = payload.get("response")
            if isinstance(response, dict):
                capture.assembly.complete(response)
                usage = response.get("usage")
                if isinstance(usage, dict):
                    capture.usage = usage
        elif kind in ("response.failed", "error"):
            self._mark_error(capture, payload)

    def _observe_anthropic(self, capture: Capture, payload: dict) -> None:
        kind = payload.get("type")
        if kind == "message_start":
            message = payload.get("message")
            if isinstance(message, dict):
                usage = message.get("usage")
                if isinstance(usage, dict):
                    capture.usage = dict(usage)
        elif kind == "content_block_start":
            capture.assembly.start(payload)
        elif kind == "content_block_delta":
            delta = payload.get("delta")
            if isinstance(delta, dict) and (delta.get("text") or delta.get("partial_json") or delta.get("thinking")):
                self._mark_token(capture)
            capture.assembly.delta(payload)
        elif kind == "content_block_stop":
            capture.assembly.stop(payload)
        elif kind == "message_delta":
            usage = payload.get("usage")
            if isinstance(usage, dict):
                capture.usage = {**(capture.usage or {}), **usage}
        elif kind == "error":
            self._mark_error(capture, payload)

    def _capture_json(self, capture: Capture, route: Route, upstream: httpx.Response) -> None:
        if upstream.status_code >= 400:
            capture.error = upstream.text[:4000]
            return
        try:
            data = upstream.json()
        except ValueError:
            capture.error = "upstream response was not JSON"
            return
        if not isinstance(data, dict):
            return
        usage = data.get("usage")
        if isinstance(usage, dict):
            capture.usage = usage

        if route.kind == "chat.completions":
            try:
                message = data["choices"][0]["message"]
            except (KeyError, IndexError, TypeError):
                return
        elif route.kind == "responses":
            message = data.get("output")
        else:
            content = data.get("content")
            message = {"role": data.get("role") or "assistant", "content": content} if content is not None else None

        if isinstance(message, (dict, list)):
            add_response_blob(capture, message)

    def _record(self, ctx: dict, capture: Capture, status: int) -> None:
        try:
            if capture.response_hash is None:
                message = capture.assembly.message()
                if message is not None:
                    add_response_blob(capture, message)
            ttft = None
            if capture.first_token_at is not None:
                ttft = max(0, int((capture.first_token_at - ctx["t0"]) * 1000))
            input_tokens, output_tokens, cached_tokens = usage_counts(ctx["route"].kind, capture.usage)
            trace = (
                capture.id,
                capture.project_id,
                capture.created_at,
                capture.conv_key,
                ctx["route"].provider,
                ctx["route"].kind,
                capture.model,
                1 if ctx["stream"] else 0,
                status,
                capture.error[:4000],
                max(0, int((time.perf_counter() - ctx["t0"]) * 1000)),
                ttft,
                input_tokens,
                output_tokens,
                cached_tokens,
                1 if capture.client_disconnected else 0,
                [],
            )
            payload = None
            if capture.response_hash is not None:
                payload = (
                    capture.id,
                    capture.project_id,
                    capture.created_at,
                    capture.conv_key,
                    capture.config_hash,
                    capture.message_hashes,
                    capture.response_hash,
                )
            self.tracer.record(Record(trace, payload, capture.blobs))
        except Exception:
            log.exception("failed to record trace")

    async def _connection_failed(self, ctx: dict, exc: Exception) -> Response:
        message = f"Gateway could not reach {ctx['route'].provider}: {type(exc).__name__}"
        capture = ctx.get("capture")
        if capture is not None:
            capture.error = message
            self._record(ctx, capture, 502)
        return error_response(ctx["route"], 502, "api_error", message)