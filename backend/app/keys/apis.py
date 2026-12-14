import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
from decant_shared.models import User
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.services import get_current_user
from app.db import get_session
from app.keys.models import (
    ApiKeyCreatedResponse,
    ApiKeyListResponse,
    CreateApiKeyRequest,
)
from app.keys.services import (
    ApiKeyValidationError,
    create_api_key,
    list_api_keys,
    revoke_api_key,
)
from app.projects.services import owned_project

router = APIRouter(tags=["keys"])



@router.get("/projects/{project_id}/keys", response_model=ApiKeyListResponse)
async def get_api_keys(
    project_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    await owned_project(session, project_id, user.id)
    return {"keys": await list_api_keys(session, project_id)}


@router.post(
    "/projects/{project_id}/keys",
    response_model=ApiKeyCreatedResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_project_api_key(
    project_id: uuid.UUID,
    request: CreateApiKeyRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    await owned_project(session, project_id, user.id)
    try:
        key, api_key = await create_api_key(
            session, project_id, request.name, user.id
        )
        await session.commit()
    except ApiKeyValidationError as exc:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    return {"key": key, "api_key": api_key}


@router.delete("/keys/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_api_key(
    key_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    api_key = await revoke_api_key(session, key_id, user.id)
    if api_key is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="API key not found"
        )
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
