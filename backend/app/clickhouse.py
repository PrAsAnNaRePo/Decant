import clickhouse_connect

from app.settings import settings


async def connect():
    return await clickhouse_connect.get_async_client(
        host=settings.clickhouse_host,
        port=settings.clickhouse_port,
        username=settings.clickhouse_username,
        password=settings.clickhouse_password,
        secure=settings.clickhouse_secure,
        database=settings.clickhouse_trace_db,
        connect_timeout=2,
    )
