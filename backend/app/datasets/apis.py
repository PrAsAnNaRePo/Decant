import logging
import uuid
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from decant_shared.models import User
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.services import get_current_user
from app.datasets.models import (
    CreateDatasetRequest,
    DatasetListResponse,
    DatasetOut,
    DatasetSpec,
    DatasetSummary,
)
from app.datasets.services import (
    DatasetError,
    DatasetNameTaken,
    create_dataset,
    export_filename,
    export_lines,
    fetch_conversations,
    get_dataset,
    split_trace_ids,
    list_datasets,
    plan_dataset,
)
from app.db import get_session
from app.projects.services import owned_project
from app.traces.apis import get_clickhouse

log = logging.getLogger(__name__)

router = APIRouter(prefix="/projects/{project_id}/datasets", tags=["datasets"])

STORAGE_DOWN = HTTPException(
    status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Trace storage is unavailable"
)


@router.get("", response_model=DatasetListResponse)
async def get_datasets(
    project_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    await owned_project(session, project_id, user.id)
    return DatasetListResponse(datasets=await list_datasets(session, project_id))


@router.post("/preview", response_model=DatasetSummary)
async def preview_dataset(
    project_id: uuid.UUID,
    spec: DatasetSpec,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
    client: Any = Depends(get_clickhouse),
):
    await owned_project(session, project_id, user.id)
    try:
        conversations = await fetch_conversations(client, str(project_id), spec)
    except Exception as exc:
        log.exception("dataset preview failed")
        raise STORAGE_DOWN from exc
    return plan_dataset(conversations, spec)[0]


@router.post("", response_model=DatasetOut, status_code=status.HTTP_201_CREATED)
async def post_dataset(
    project_id: uuid.UUID,
    request: CreateDatasetRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
    client: Any = Depends(get_clickhouse),
):
    await owned_project(session, project_id, user.id)
    try:
        conversations = await fetch_conversations(client, str(project_id), request)
    except Exception as exc:
        log.exception("dataset create failed")
        raise STORAGE_DOWN from exc
    try:
        return await create_dataset(session, project_id, user.id, request, conversations)
    except DatasetError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    except DatasetNameTaken as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="A dataset with this name already exists"
        ) from exc


@router.get("/{dataset_id}/export")
async def export_dataset(
    project_id: uuid.UUID,
    dataset_id: uuid.UUID,
    split: Literal["train", "test"],
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
    client: Any = Depends(get_clickhouse),
):
    await owned_project(session, project_id, user.id)
    dataset = await get_dataset(session, project_id, dataset_id)
    if dataset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found")
    try:
        await client.query("SELECT 1")
    except Exception as exc:
        log.exception("dataset export failed")
        raise STORAGE_DOWN from exc
    trace_ids = await split_trace_ids(session, dataset.id, split)
    return StreamingResponse(
        export_lines(client, str(project_id), trace_ids),
        media_type="application/x-ndjson",
        headers={"Content-Disposition": f'attachment; filename="{export_filename(dataset, split)}"'},
    )
