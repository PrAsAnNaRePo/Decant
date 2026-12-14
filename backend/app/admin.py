import argparse
import asyncio
import getpass
import logging
import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import SessionLocal
from app.keys import services as key_services
from app.projects import services as project_services
from app.security import hash_password
from decant_shared.models import Project, User

log = logging.getLogger(__name__)


def normalize_email(value: str) -> str:
    email = value.strip().lower()
    local, separator, domain = email.partition("@")
    if not separator or not local or not domain:
        raise ValueError("valid email required")
    return email


async def create_user(session: AsyncSession, email: str, name: str, password: str) -> User:
    email = normalize_email(email)
    name = name.strip()
    if not name:
        raise ValueError("name must not be empty")
    if len(password) < 8:
        raise ValueError("password must be at least 8 characters")

    existing = await session.scalar(select(User.id).where(func.lower(User.email) == email))
    if existing is not None:
        raise ValueError("user already exists")

    user = User(email=email, name=name, password_hash=hash_password(password))
    session.add(user)
    await session.flush()
    return user


async def ensure_first_admin(session: AsyncSession, email: str | None, password: str | None, name: str) -> User | None:
    """On an empty database, create the admin from ADMIN_EMAIL / ADMIN_PASSWORD. Returns it, or None."""
    if await session.scalar(select(func.count()).select_from(User)):
        return None
    if not email or not password:
        log.warning(
            "No users yet. Set ADMIN_EMAIL and ADMIN_PASSWORD and restart, "
            "or run: python -m app.admin create-user --email you@example.com --name You"
        )
        return None
    user = await create_user(session, email, name, password)
    await session.commit()
    log.info("Created the first admin <%s>", user.email)
    return user


async def create_project(
    session: AsyncSession, owner_email: str, name: str, slug: str | None = None
) -> Project:
    owner = await session.scalar(
        select(User).where(func.lower(User.email) == normalize_email(owner_email))
    )
    if owner is None:
        raise ValueError("owner not found")
    if owner.disabled_at is not None:
        raise ValueError("owner is disabled")

    try:
        return await project_services.create_project(session, owner.id, name, slug)
    except project_services.ProjectSlugConflict as exc:
        raise ValueError("project slug already exists") from exc


async def run(args: argparse.Namespace) -> None:
    async with SessionLocal() as session:
        if args.command == "create-user":
            password = getpass.getpass("Password: ")
            user = await create_user(session, args.email, args.name, password)
            await session.commit()
            print(f"User {user.id} <{user.email}> created")
            return

        if args.command == "create-project":
            project = await create_project(session, args.owner_email, args.name, args.slug)
            await session.commit()
            print(f"Project {project.id} ({project.slug}) created")
            return

        key, api_key = await key_services.create_api_key(
            session, args.project_id, args.name, args.created_by
        )
        await session.commit()
        print(f"API key {api_key.id} ({api_key.key_prefix}...) created")
        print(f"Key (shown once): {key}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.admin")
    subparsers = parser.add_subparsers(dest="command", required=True)

    user_parser = subparsers.add_parser("create-user", help="Create an invite-only user")
    user_parser.add_argument("--email", required=True)
    user_parser.add_argument("--name", required=True)

    project_parser = subparsers.add_parser("create-project", help="Create a project")
    project_parser.add_argument("--owner-email", required=True)
    project_parser.add_argument("--name", required=True)
    project_parser.add_argument("--slug")

    key_parser = subparsers.add_parser("create-key", help="Create a gateway API key")
    key_parser.add_argument("--project-id", required=True, type=uuid.UUID)
    key_parser.add_argument("--name", required=True)
    key_parser.add_argument("--created-by", type=uuid.UUID)

    args = parser.parse_args()
    try:
        asyncio.run(run(args))
    except ValueError as exc:
        raise SystemExit(f"error: {exc}") from exc


if __name__ == "__main__":
    main()
