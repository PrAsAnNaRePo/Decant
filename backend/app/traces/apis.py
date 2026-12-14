import logging
import uuid
from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, status
from decant_shared.models import User
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.services import get_current_user
from app.db import get_session
from app.evals.services import triggers_by_version
from app.projects.services import owned_project
from app.traces.models import TraceDetail, TraceListResponse, TraceStats
from app.traces.services import (
    TraceNotFound,
    TraceValidationError,
    attach_evals,
    get_trace,
    get_trace_stats,
    list_traces,
)

log = logging.getLogger(__name__)

router = APIRouter(tags=["traces"])



async def get_clickhouse(request: Request) -> Any:
    client = getattr(request.app.state, "clickhouse", None)
    if client is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Trace storage is unavailable",
        )
    return client


@router.get(
    "/projects/{project_id}/traces",
    response_model=TraceListResponse,
)
async def get_project_traces(
    project_id: uuid.UUID,
    limit: int = Query(50, ge=1, le=100),
    cursor: str | None = None,
    endpoint: str | None = None,
    provider: str | None = None,
    model: str | None = None,
    status_code: int | None = Query(None, alias="status", ge=100, le=599),
    errors_only: bool = False,
    since: datetime | None = None,
    until: datetime | None = None,
    eval_label: Literal["good", "bad"] | None = None,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
    client: Any = Depends(get_clickhouse),
):
    await owned_project(session, project_id, user.id)
    triggers = await triggers_by_version(session, project_id)
    try:
        traces, next_cursor = await list_traces(
            client,
            str(project_id),
            limit=limit,
            cursor=cursor,
            endpoint=endpoint,
            provider=provider,
            model=model,
            status=status_code,
            errors_only=errors_only,
            since=since,
            until=until,
            eval_label=eval_label,
        )
        await attach_evals(client, str(project_id), traces, triggers)
    except TraceValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    except Exception as exc:
        log.exception("trace list failed for project %s", project_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Trace storage is unavailable",
        ) from exc
    return TraceListResponse(traces=traces, next_cursor=next_cursor)


@router.get(
    "/projects/{project_id}/traces/stats",
    response_model=TraceStats,
)
async def get_project_trace_stats(
    project_id: uuid.UUID,
    since: datetime | None = None,
    until: datetime | None = None,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
    client: Any = Depends(get_clickhouse),
):
    await owned_project(session, project_id, user.id)
    try:
        return await get_trace_stats(
            client, str(project_id), since=since, until=until
        )
    except TraceValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    except Exception as exc:
        log.exception("trace stats failed for project %s", project_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Trace storage is unavailable",
        ) from exc


@router.get(
    "/projects/{project_id}/traces/{trace_id}",
    response_model=TraceDetail,
)
async def get_project_trace(
    project_id: uuid.UUID,
    trace_id: str = Path(..., pattern=r"^[0-9a-f]{32}$"),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
    client: Any = Depends(get_clickhouse),
):
    await owned_project(session, project_id, user.id)
    triggers = await triggers_by_version(session, project_id)
    try:
        detail = await get_trace(client, str(project_id), trace_id)
        await attach_evals(client, str(project_id), [detail.trace], triggers)
        return detail
    except TraceNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Trace not found"
        ) from exc
    except Exception as exc:
        log.exception("trace detail failed for project %s", project_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Trace storage is unavailable",
        ) from exc
