import uuid
from datetime import datetime

from decant_shared.models import EvalTriggers
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession


FIRE_THRESHOLD = 0.5  # a trigger fires when the judge's P(yes) is at or above this


class TriggerSetConflict(Exception):
    pass


async def triggers_by_version(
    session: AsyncSession, project_id: uuid.UUID
) -> dict[int, list[str]]:
    rows = await session.execute(
        select(EvalTriggers.version, EvalTriggers.triggers).where(
            EvalTriggers.project_id == project_id
        )
    )
    return {version: triggers for version, triggers in rows}


async def latest_trigger_set(
    session: AsyncSession, project_id: uuid.UUID
) -> EvalTriggers | None:
    return await session.scalar(
        select(EvalTriggers)
        .where(EvalTriggers.project_id == project_id)
        .order_by(EvalTriggers.version.desc())
        .limit(1)
    )


async def first_trigger_set_at(session: AsyncSession, project_id: uuid.UUID) -> datetime | None:
    """Grading covers traces from this moment on (the scheduler uses the same rule)."""
    return await session.scalar(
        select(func.min(EvalTriggers.created_at)).where(EvalTriggers.project_id == project_id)
    )


async def latest_trigger_sets(
    session: AsyncSession, project_ids: list[uuid.UUID]
) -> dict[uuid.UUID, EvalTriggers]:
    latest: dict[uuid.UUID, EvalTriggers] = {}
    if not project_ids:
        return latest
    for trigger_set in await session.scalars(
        select(EvalTriggers).where(EvalTriggers.project_id.in_(project_ids))
    ):
        current = latest.get(trigger_set.project_id)
        if current is None or trigger_set.version > current.version:
            latest[trigger_set.project_id] = trigger_set
    return latest


def dedupe_triggers(triggers: list[str]) -> list[str]:
    seen: set[str] = set()
    cleaned = []
    for trigger in triggers:
        key = trigger.lower()
        if key not in seen:
            seen.add(key)
            cleaned.append(trigger)
    return cleaned


async def create_trigger_set(
    session: AsyncSession,
    project_id: uuid.UUID,
    user_id: uuid.UUID,
    judge_input: str,
    triggers: list[str],
) -> EvalTriggers:
    triggers = dedupe_triggers(triggers)
    latest = await latest_trigger_set(session, project_id)
    # Same rules resubmitted (double click): keep the current version.
    if latest and latest.triggers == triggers and latest.judge_input == judge_input:
        return latest

    trigger_set = EvalTriggers(
        project_id=project_id,
        version=latest.version + 1 if latest else 1,
        judge_input=judge_input,
        triggers=triggers,
        created_by=user_id,
    )
    session.add(trigger_set)
    try:
        await session.flush()
    except IntegrityError as exc:
        # Another save took this version number first (unique project_id + version).
        raise TriggerSetConflict from exc
    await session.refresh(trigger_set)
    return trigger_set
