"""Background trace grading. Runs as its own process: `uv run python -m app.scheduler`.

Run exactly one instance: two would pick up and grade the same traces.
"""

import asyncio
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from decant_shared.models import EvalTriggers, GradeRequest, Project
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.clickhouse import connect
from app.db import SessionLocal
from app.evals.grading import grade_project
from app.evals.judge import Judge, load_judge
from app.evals.services import latest_trigger_set

log = logging.getLogger(__name__)

JOB_ID = "grade_traces"
INTERVAL = timedelta(minutes=1)  # how often we check; the 500-traces / 1-hour rule lives in grading.is_due
FAILURE_BACKOFF = timedelta(minutes=10)  # don't retry a failing project every minute

_backoff: dict[uuid.UUID, datetime] = {}


async def projects_with_triggers(session: AsyncSession) -> list[tuple[uuid.UUID, datetime]]:
    """(project_id, first trigger set created_at) for live projects that have triggers."""
    rows = await session.execute(
        select(EvalTriggers.project_id, func.min(EvalTriggers.created_at))
        .join(Project, Project.id == EvalTriggers.project_id)
        .where(Project.archived_at.is_(None))
        .group_by(EvalTriggers.project_id)
    )
    return [(project_id, since) for project_id, since in rows]


async def run_trace_eval(client: Any, judge: Judge) -> None:
    now = datetime.now(timezone.utc)
    # Read everything from Postgres first and close the session, so no connection sits
    # idle in a transaction while the judge runs for minutes.
    async with SessionLocal() as session:
        requested = set(await session.scalars(select(GradeRequest.project_id)))
        work = [
            (project_id, since, await latest_trigger_set(session, project_id))
            for project_id, since in await projects_with_triggers(session)
            # A "grade now" click also skips the failure backoff: the user asked for a retry.
            if _backoff.get(project_id, now) <= now or project_id in requested
        ]

    for project_id, since, trigger_set in work:
        force = project_id in requested
        try:
            graded = await grade_project(client, judge, project_id, trigger_set, since, force=force)
            if graded:
                log.info("project %s: graded %d traces (triggers v%d)", project_id, graded, trigger_set.version)
            _backoff.pop(project_id, None)
        except Exception:
            log.exception("project %s: grading failed; traces stay ungraded, retry in %s", project_id, FAILURE_BACKOFF)
            _backoff[project_id] = datetime.now(timezone.utc) + FAILURE_BACKOFF
        if force:
            # Cleared after the attempt, success or not, so a failing judge isn't hammered every minute.
            async with SessionLocal() as session:
                await session.execute(delete(GradeRequest).where(GradeRequest.project_id == project_id))
                await session.commit()


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    judge = await load_judge()
    client = await connect()
    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        run_trace_eval,
        IntervalTrigger(seconds=INTERVAL.total_seconds()),
        args=[client, judge],
        id=JOB_ID,
        max_instances=1,  # never overlap: a slow batch delays the next run instead of doubling up
        coalesce=True,  # missed runs collapse into one
        next_run_time=datetime.now(timezone.utc),  # first run right away, not after a minute
    )
    scheduler.start()
    log.info("trace grading scheduler started (judge: %s)", judge.model_id)
    try:
        await asyncio.Event().wait()
    finally:
        scheduler.shutdown(wait=False)
        await client.close()


if __name__ == "__main__":
    asyncio.run(main())
