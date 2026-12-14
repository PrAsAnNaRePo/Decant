import argparse
import asyncio
import uuid
from datetime import date, datetime, time, timezone

from auth import generate_api_key
from db import SessionLocal
from decant_shared.models import ApiKey


def parse_expiry(value: str | None) -> datetime | None:
    if value is None:
        return None

    try:
        expiry_date = date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("expiry must be a date in YYYY-MM-DD format") from exc
    expires_at = datetime.combine(expiry_date, time.max, tzinfo=timezone.utc)
    if expires_at <= datetime.now(timezone.utc):
        raise argparse.ArgumentTypeError("expiry must be in the future")
    return expires_at


async def create_api_key(name: str, project_id: uuid.UUID, created_by: uuid.UUID | None, expires_at: datetime | None) -> str:
    key, key_hash = generate_api_key()
    async with SessionLocal() as session:
        session.add(
            ApiKey(
                project_id=project_id,
                created_by=created_by,
                name=name,
                key_hash=key_hash,
                key_prefix=key[:12],
                expires_at=expires_at,
            )
        )
        await session.commit()
    return key


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a Decant gateway API key.")
    parser.add_argument("--name", required=True, help="Name used to identify this key")
    parser.add_argument("--project-id", required=True, type=uuid.UUID, help="Project that owns this key")
    parser.add_argument("--created-by", type=uuid.UUID, help="User creating this key")
    parser.add_argument(
        "--expires-at",
        help="Optional expiry date (YYYY-MM-DD, valid through end of UTC date)",
    )
    args = parser.parse_args()

    try:
        expires_at = parse_expiry(args.expires_at)
    except argparse.ArgumentTypeError as exc:
        parser.error(str(exc))

    name = args.name.strip()
    if not name:
        parser.error("name must not be empty")

    key = asyncio.run(create_api_key(name, args.project_id, args.created_by, expires_at))
    print(f"API key (shown once): {key}")


if __name__ == "__main__":
    main()
