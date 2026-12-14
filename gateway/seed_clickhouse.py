import clickhouse_connect
from settings import settings


def ddl(database: str) -> list[str]:
    return [
        f"CREATE DATABASE IF NOT EXISTS {database}",
        f"""CREATE TABLE IF NOT EXISTS {database}.traces
(
    id String,
    project_id LowCardinality(String),
    created_at DateTime64(3, 'UTC'),
    conv_key UInt64,                       -- unique per request; links the trace to its payload row
    provider LowCardinality(String),
    endpoint LowCardinality(String),
    model LowCardinality(String),
    stream UInt8,
    status UInt16,
    error String,
    latency_ms UInt32,
    ttft_ms Nullable(UInt32),
    input_tokens Nullable(UInt32),
    output_tokens Nullable(UInt32),
    cached_tokens Nullable(UInt32),
    client_disconnected UInt8,
    media_hashes Array(String),            -- SHA-256 of every image/audio/file used (object keys in blob storage)
    INDEX idx_id id TYPE bloom_filter(0.01) GRANULARITY 4
)
ENGINE = ReplacingMergeTree
PARTITION BY toYYYYMM(created_at)
ORDER BY (toDate(created_at), id)""",
        f"ALTER TABLE {database}.traces ADD COLUMN IF NOT EXISTS project_id LowCardinality(String) DEFAULT ''",
        f"ALTER TABLE {database}.traces DROP COLUMN IF EXISTS session_id",
        f"""CREATE TABLE IF NOT EXISTS {database}.trace_payloads
(
    id String,
    project_id LowCardinality(String),
    created_at DateTime64(3, 'UTC'),
    conv_key UInt64,
    config_hash FixedString(16),               -- request minus messages/input: model, params, tools (row in blobs)
    message_hashes Array(FixedString(16)),     -- messages or input items this call sent, in order (rows in blobs)
    response_hash FixedString(16)              -- assistant output this call produced (row in blobs)
)
ENGINE = ReplacingMergeTree
PARTITION BY toYYYYMM(created_at)
ORDER BY (conv_key, created_at, id)""",
        f"ALTER TABLE {database}.trace_payloads ADD COLUMN IF NOT EXISTS project_id LowCardinality(String) DEFAULT ''",
        f"""CREATE TABLE IF NOT EXISTS {database}.blobs
(
    hash FixedString(16),                  -- blake2b-128 of the canonical JSON below
    content String CODEC(ZSTD(3)),
    created_at DateTime64(3, 'UTC') DEFAULT now64(3)
)
ENGINE = ReplacingMergeTree
ORDER BY hash""",
        f"""CREATE TABLE IF NOT EXISTS {database}.trace_evals
(
    trace_id String,
    project_id LowCardinality(String),
    trace_created_at DateTime64(3, 'UTC'),
    trigger_version UInt32,                -- eval_triggers.version (Postgres) that graded this trace
    label LowCardinality(String),          -- 'good' | 'bad'
    scores Array(Float32),                 -- P(yes) per trigger, same order as that version's triggers
    judge_model LowCardinality(String),    -- model id plus pinned revision
    evaluated_at DateTime64(3, 'UTC')
)
ENGINE = ReplacingMergeTree(evaluated_at)
PARTITION BY toYYYYMM(trace_created_at)
ORDER BY (project_id, trace_id)""",
    ]

def main():
    client = clickhouse_connect.get_client(
        host=settings.clickhouse_host,
        port=settings.clickhouse_port,
        username=settings.clickhouse_username,
        password=settings.clickhouse_password,
        secure=settings.clickhouse_secure,
    )

    for cmd in ddl(settings.clickhouse_trace_db):
        client.command(cmd)

if __name__ == '__main__':
    print("initializing database...")
    main()

