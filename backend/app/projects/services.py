import re
import uuid
from datetime import datetime, timezone

from decant_shared.models import ApiKey, Project
from sqlalchemy import or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from fastapi import HTTPException, status

SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


class ProjectValidationError(ValueError):
    pass


class ProjectSlugConflict(Exception):
    pass


class ProjectNotFound(Exception):
    pass


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    if not slug:
        raise ProjectValidationError("name must contain letters or numbers")
    return slug


def resolve_project_slug(name: str, slug: str | None) -> str:
    resolved = slug.strip().lower() if slug and slug.strip() else slugify(name)
    if len(resolved) > 255:
        raise ProjectValidationError("slug must be 255 characters or fewer")
    if not SLUG_RE.fullmatch(resolved):
        raise ProjectValidationError(
            "slug must use lowercase letters, numbers, and hyphens"
        )
    return resolved


async def create_project(
    session: AsyncSession,
    owner_id: uuid.UUID,
    name: str,
    slug: str | None = None,
) -> Project:
    name = validate_project_name(name)
    resolved_slug = resolve_project_slug(name, slug)
    existing = await session.scalar(
        select(Project.id).where(Project.slug == resolved_slug)
    )
    if existing is not None:
        raise ProjectSlugConflict(resolved_slug)

    project = Project(owner_id=owner_id, name=name, slug=resolved_slug)
    session.add(project)
    try:
        await session.flush()
        await session.refresh(project)
    except IntegrityError as exc:
        raise ProjectSlugConflict(resolved_slug) from exc
    return project


def validate_project_name(value: str) -> str:
    name = value.strip()
    if not name:
        raise ProjectValidationError("name must not be empty")
    if len(name) > 255:
        raise ProjectValidationError("name must be 255 characters or fewer")
    return name


async def update_project(
    session: AsyncSession,
    project: Project,
    name: str | None = None,
    slug: str | None = None,
) -> Project:
    if name is None and slug is None:
        raise ProjectValidationError("at least one field is required")

    resolved_name = project.name if name is None else validate_project_name(name)
    resolved_slug = (
        project.slug if slug is None else resolve_project_slug(resolved_name, slug)
    )

    if resolved_slug != project.slug:
        existing = await session.scalar(
            select(Project.id).where(
                Project.slug == resolved_slug, Project.id != project.id
            )
        )
        if existing is not None:
            raise ProjectSlugConflict(resolved_slug)

    project.name = resolved_name
    project.slug = resolved_slug
    try:
        await session.flush()
        await session.refresh(project)
    except IntegrityError as exc:
        raise ProjectSlugConflict(resolved_slug) from exc
    return project


async def archive_project(session: AsyncSession, project: Project) -> None:
    archived_at = datetime.now(timezone.utc)
    project.archived_at = archived_at
    await session.execute(
        update(ApiKey)
        .where(ApiKey.project_id == project.id, ApiKey.revoked_at.is_(None))
        .values(revoked_at=archived_at)
    )


async def get_owned_project(
    session: AsyncSession, project_id: uuid.UUID, owner_id: uuid.UUID
) -> Project:
    project = await session.scalar(
        select(Project).where(
            Project.id == project_id,
            Project.owner_id == owner_id,
            Project.archived_at.is_(None),
        )
    )
    if project is None:
        raise ProjectNotFound
    return project


async def list_projects(
    session: AsyncSession,
    owner_id: uuid.UUID,
    search: str | None = None,
    sort: str = "created_at",
) -> list[Project]:
    statement = select(Project).where(
        Project.owner_id == owner_id,
        Project.archived_at.is_(None),
    )

    if search and search.strip():
        term = f"%{search.strip()}%"
        statement = statement.where(
            or_(Project.name.ilike(term), Project.slug.ilike(term))
        )

    if sort == "name":
        statement = statement.order_by(Project.name.asc())
    elif sort == "created_at":
        statement = statement.order_by(Project.created_at.desc())
    else:
        raise ProjectValidationError("sort must be name or created_at")

    result = await session.scalars(statement)
    return list(result)

async def owned_project(session: AsyncSession, project_id: uuid.UUID, owner_id: uuid.UUID) -> Project:
    try:
        return await get_owned_project(session, project_id, owner_id)
    except ProjectNotFound as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found") from exc