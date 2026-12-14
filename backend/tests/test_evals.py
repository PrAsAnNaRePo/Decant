import asyncio

from fastapi import HTTPException
from decant_shared.models import Base, Project, User
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.evals.services import create_trigger_set, latest_trigger_set
from app.projects.services import owned_project


async def setup():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session = async_sessionmaker(engine, expire_on_commit=False)()
    owner = User(email="a@x.io", name="A", password_hash="x")
    other = User(email="b@x.io", name="B", password_hash="x")
    session.add_all([owner, other])
    await session.flush()
    project = Project(owner_id=owner.id, name="P", slug="p")
    session.add(project)
    await session.commit()
    return engine, session, owner, other, project


def test_trigger_set_versions_and_dedupe():
    async def run():
        engine, session, owner, _, project = await setup()
        assert await latest_trigger_set(session, project.id) is None

        v1 = await create_trigger_set(
            session, project.id, owner.id, "input_output",
            ["invents a price", "Invents a Price", "wrong language"],
        )
        assert (v1.version, v1.triggers) == (1, ["invents a price", "wrong language"])

        same = await create_trigger_set(
            session, project.id, owner.id, "input_output",
            ["invents a price", "wrong language"],
        )
        assert same.id == v1.id

        v2 = await create_trigger_set(
            session, project.id, owner.id, "output", ["invents a price"]
        )
        assert v2.version == 2
        assert (await latest_trigger_set(session, project.id)).id == v2.id
        await session.close()
        await engine.dispose()

    asyncio.run(run())


def test_other_user_gets_404():
    async def run():
        engine, session, _, other, project = await setup()
        try:
            await owned_project(session, project.id, other.id)
            raise AssertionError("expected 404")
        except HTTPException as exc:
            assert exc.status_code == 404
        await session.close()
        await engine.dispose()

    asyncio.run(run())
