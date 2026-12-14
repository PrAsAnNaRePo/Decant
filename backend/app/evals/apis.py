import logging
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from decant_shared.models import GradeRequest, User
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.services import get_current_user
from app.db import get_session
from app.evals.models import (
    CreateTriggerRequest,
    EvalOverview,
    EvalStats,
    ProjectEvalSummary,
    TriggerSetOut,
    TriggerSetResponse,
)
from app.evals.stats import eval_counts, project_eval_stats
from app.evals.services import (
    TriggerSetConflict,
    create_trigger_set,
    first_trigger_set_at,
    latest_trigger_set,
    latest_trigger_sets,
)
from app.projects.services import list_projects, owned_project
from app.traces.apis import get_clickhouse

log = logging.getLogger(__name__)

router = APIRouter(prefix="/projects/{project_id}/eval", tags=["eval"])
overview_router = APIRouter(prefix="/evals", tags=["eval"])

STORAGE_DOWN = HTTPException(
    status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Trace storage is unavailable"
)


@overview_router.get("", response_model=EvalOverview)
async def get_eval_overview(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
    client: Any = Depends(get_clickhouse),
):
    projects = await list_projects(session, user.id)
    trigger_sets = await latest_trigger_sets(session, [project.id for project in projects])
    try:
        counts = await eval_counts(client, [str(project.id) for project in projects])
    except Exception as exc:
        log.exception("eval overview failed")
        raise STORAGE_DOWN from exc
    summaries = []
    for project in projects:
        trigger_set = trigger_sets.get(project.id)
        graded, bad = counts.get(str(project.id), (0, 0))
        summaries.append(
            ProjectEvalSummary(
                id=project.id,
                name=project.name,
                slug=project.slug,
                rules_version=trigger_set.version if trigger_set else None,
                rules_count=len(trigger_set.triggers) if trigger_set else 0,
                graded=graded,
                bad=bad,
            )
        )
    return EvalOverview(projects=summaries)


@router.get("/stats", response_model=EvalStats)
async def get_eval_stats(
    project_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
    client: Any = Depends(get_clickhouse),
):
    await owned_project(session, project_id, user.id)
    trigger_set = await latest_trigger_set(session, project_id)
    since = await first_trigger_set_at(session, project_id)
    try:
        stats = await project_eval_stats(client, str(project_id), trigger_set, since)
    except Exception as exc:
        log.exception("eval stats failed for project %s", project_id)
        raise STORAGE_DOWN from exc
    stats.grade_requested = await session.get(GradeRequest, project_id) is not None
    return stats


@router.post("/grade-now", status_code=status.HTTP_202_ACCEPTED)
async def grade_now(
    project_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    await owned_project(session, project_id, user.id)
    if await latest_trigger_set(session, project_id) is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Add rules before grading")
    await session.merge(GradeRequest(project_id=project_id))  # a second click just keeps the request
    await session.commit()
    return {"grade_requested": True}


@router.get("/triggers", response_model=TriggerSetResponse)
async def get_triggers(
    project_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    await owned_project(session, project_id, user.id)
    return TriggerSetResponse(trigger_set=await latest_trigger_set(session, project_id))


@router.post(
    "/triggers", response_model=TriggerSetOut, status_code=status.HTTP_201_CREATED
)
async def create_triggers(
    project_id: uuid.UUID,
    request: CreateTriggerRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    await owned_project(session, project_id, user.id)
    try:
        trigger_set = await create_trigger_set(
            session, project_id, user.id, request.judge_input, request.triggers
        )
        await session.commit()
    except TriggerSetConflict as exc:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Triggers were changed by another request, retry",
        ) from exc
    return trigger_set
