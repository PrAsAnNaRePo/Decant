import asyncio

import pytest
from decant_shared.models import Base, User
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.admin import ensure_first_admin


def test_first_admin_only_on_empty_database():
    async def run():
        engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        session = async_sessionmaker(engine, expire_on_commit=False)()

        assert await ensure_first_admin(session, None, None, "Admin") is None  # nothing set: warn only
        admin = await ensure_first_admin(session, "Me@Example.com", "long-enough", "Admin")
        assert admin.email == "me@example.com"
        assert await ensure_first_admin(session, "other@example.com", "long-enough", "B") is None
        assert await session.scalar(select(func.count()).select_from(User)) == 1

        with pytest.raises(ValueError):  # short password on a fresh database fails loudly
            await session.delete(admin)
            await session.commit()
            await ensure_first_admin(session, "me@example.com", "short", "Admin")
        await session.close()
        await engine.dispose()

    asyncio.run(run())
