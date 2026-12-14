import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
from decant_shared.models import User
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.services import get_current_user
from app.db import get_session
from app.projects.models import (
    CreateProjectRequest,
    ProjectListResponse,
    ProjectOut,
    UpdateProjectRequest,
)
from app.projects.services import (
    ProjectNotFound,
    ProjectSlugConflict,
    ProjectValidationError,
    archive_project,
    create_project,
    get_owned_project,
    list_projects,
    update_project,
)

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("", response_model=ProjectListResponse)
async def get_projects(
    search: str | None = None,
    sort: str = "created_at",
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    try:
        projects = await list_projects(session, user.id, search, sort)
    except ProjectValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    return {"projects": projects}


@router.get("/{project_id}", response_model=ProjectOut)
async def get_project(
    project_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    try:
        return await get_owned_project(session, project_id, user.id)
    except ProjectNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Project not found"
        ) from exc


@router.patch("/{project_id}", response_model=ProjectOut)
async def update_project_route(
    project_id: uuid.UUID,
    request: UpdateProjectRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    try:
        project = await get_owned_project(session, project_id, user.id)
        project = await update_project(session, project, request.name, request.slug)
        await session.commit()
    except ProjectNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Project not found"
        ) from exc
    except ProjectValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    except ProjectSlugConflict as exc:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Project slug already exists"
        ) from exc
    return project


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def archive_project_route(
    project_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    try:
        project = await get_owned_project(session, project_id, user.id)
    except ProjectNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Project not found"
        ) from exc
    await archive_project(session, project)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
async def create_project_route(
    request: CreateProjectRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    try:
        project = await create_project(session, user.id, request.name, request.slug)
        await session.commit()
    except ProjectValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    except ProjectSlugConflict as exc:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Project slug already exists"
        ) from exc
    return project
