import asyncio
import hashlib
import json
import logging
import secrets
import time
from dataclasses import dataclass

import clickhouse_connect

log = logging.getLogger(__name__)

TRACE_COLUMNS = [
    "id", "project_id", "created_at", "conv_key", "provider", "endpoint", "model",
    "stream", "status", "error", "latency_ms", "ttft_ms", "input_tokens",
    "output_tokens", "cached_tokens", "client_disconnected", "media_hashes",
]
PAYLOAD_COLUMNS = ["id", "project_id", "created_at", "conv_key", "config_hash", "message_hashes", "response_hash"]
BLOB_COLUMNS = ["hash", "content"]


def canonical_json(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def content_hash(data: bytes) -> bytes:
    return hashlib.blake2b(data, digest_size=16).digest()


def make_conv_key() -> int:
    return int.from_bytes(secrets.token_bytes(8), "big")


@dataclass
class Record:
    trace: tuple
    payload: tuple | None
    blobs: dict[bytes, str]


class Tracer:
    batch_size = 200
    flush_interval = 1.0

    def __init__(self, host: str, port: int, username: str, password: str, secure: bool,
                 max_queue_size: int, database: str | None = None):
        self.client = clickhouse_connect.get_client(
            host=host,
            port=port,
            username=username,
            password=password,
            secure=secure,
            database=database,
        )
        self.queue: asyncio.Queue[Record | None] = asyncio.Queue(max_queue_size)
        self.task: asyncio.Task | None = None

    def start(self) -> None:
        self.task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        if self.task is not None:
            await self.queue.put(None)
            await self.task
        self.client.close()

    def record(self, record: Record) -> None:
        try:
            self.queue.put_nowait(record)
        except asyncio.QueueFull:
            log.warning("trace queue full, dropping record")

    async def _run(self) -> None:
        batch: list[Record] = []
        deadline = time.monotonic() + self.flush_interval
        while True:
            try:
                item = await asyncio.wait_for(self.queue.get(), max(0.0, deadline - time.monotonic()))
            except TimeoutError:
                if batch:
                    await self._flush(batch)
                    batch = []
                deadline = time.monotonic() + self.flush_interval
                continue
            if item is None:
                if batch:
                    await self._flush(batch)
                return
            batch.append(item)
            if len(batch) >= self.batch_size or time.monotonic() >= deadline:
                await self._flush(batch)
                batch = []
                deadline = time.monotonic() + self.flush_interval

    async def _flush(self, batch: list[Record]) -> None:
        try:
            await asyncio.to_thread(self._write, batch)
        except Exception:
            log.exception("trace flush failed, dropping %d records", len(batch))

    def _write(self, batch: list[Record]) -> None:
        blobs: dict[bytes, str] = {}
        for record in batch:
            for digest, content in record.blobs.items():
                blobs.setdefault(digest, content)

        if blobs:
            self.client.insert("blobs", list(blobs.items()), column_names=BLOB_COLUMNS)

        payloads = [record.payload for record in batch if record.payload is not None]
        if payloads:
            self.client.insert("trace_payloads", payloads, column_names=PAYLOAD_COLUMNS)

        self.client.insert("traces", [record.trace for record in batch], column_names=TRACE_COLUMNS)
