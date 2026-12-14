import uuid
from datetime import datetime, timezone

from decant_shared.models import ApiKey, Project, User
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.security import generate_api_key


class ApiKeyValidationError(ValueError):
    pass


async def create_api_key(
    session: AsyncSession,
    project_id: uuid.UUID,
    name: str,
    created_by: uuid.UUID | None = None,
) -> tuple[str, ApiKey]:
    project = await session.get(Project, project_id)
    if project is None or project.archived_at is not None:
        raise ApiKeyValidationError("project not found")
    if created_by is not None and await session.get(User, created_by) is None:
        raise ApiKeyValidationError("creator not found")

    name = name.strip()
    if not name:
        raise ApiKeyValidationError("name must not be empty")
    if len(name) > 255:
        raise ApiKeyValidationError("name must be 255 characters or fewer")

    key, key_hash = generate_api_key()
    api_key = ApiKey(
        project_id=project.id,
        created_by=created_by,
        name=name,
        key_hash=key_hash,
        key_prefix=key[:12],
    )
    session.add(api_key)
    await session.flush()
    await session.refresh(api_key)
    return key, api_key


async def list_api_keys(session: AsyncSession, project_id: uuid.UUID) -> list[ApiKey]:
    result = await session.scalars(
        select(ApiKey)
        .where(ApiKey.project_id == project_id)
        .order_by(ApiKey.created_at.desc())
    )
    return list(result)


async def revoke_api_key(
    session: AsyncSession, key_id: uuid.UUID, owner_id: uuid.UUID
) -> ApiKey | None:
    api_key = await session.scalar(
        select(ApiKey)
        .join(Project, ApiKey.project_id == Project.id)
        .where(ApiKey.id == key_id, Project.owner_id == owner_id)
    )
    if api_key is None:
        return None
    if api_key.revoked_at is None:
        api_key.revoked_at = datetime.now(timezone.utc)
    return api_key
