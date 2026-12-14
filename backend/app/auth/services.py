import uuid
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from fastapi import Depends, HTTPException, Request, status
from app.auth.models import LoginRequest
from decant_shared.models import User
from app.security import verify_password
from app.db import get_session

def user_payload(user: User) -> dict[str, str]:
    return {"id": str(user.id), "email": user.email, "name": user.name}


async def get_current_user(
    request: Request, session: AsyncSession = Depends(get_session)
) -> User:
    raw_user_id = request.session.get("user_id")
    if raw_user_id is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")

    try:
        user_id = uuid.UUID(raw_user_id)
    except (AttributeError, TypeError, ValueError):
        request.session.clear()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")

    user = await session.get(User, user_id)
    if user is None:
        request.session.clear()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    if user.disabled_at is not None:
        request.session.clear()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account disabled")
    return user

async def login_user(login_req: LoginRequest, session: AsyncSession) -> User | None:
    email = login_req.email.strip().lower()
    user = await session.scalar(select(User).where(func.lower(User.email) == email))
    if user is None or not verify_password(login_req.password, user.password_hash):
        return None
    return user