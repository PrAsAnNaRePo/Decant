from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import LoginRequest
from app.auth.services import login_user, user_payload, get_current_user
from app.db import get_session
from decant_shared.models import User

router = APIRouter(prefix="/auth", tags=["auth"])

@router.post("/login")
async def login(
    login_request: LoginRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    user = await login_user(login_request, session)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    if user.disabled_at is not None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account disabled")

    request.session["user_id"] = str(user.id)
    user.last_login_at = datetime.now(timezone.utc)
    await session.commit()
    return {"user": user_payload(user)}


@router.get("/me")
async def me(user: User = Depends(get_current_user)):
    return {"user": user_payload(user)}


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(request: Request) -> Response:
    request.session.clear()
    return Response(status_code=status.HTTP_204_NO_CONTENT)