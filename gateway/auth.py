import hashlib
import secrets
from datetime import datetime, timezone
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from db import get_session
from decant_shared.models import ApiKey

bearer_scheme = HTTPBearer(auto_error=False)

def generate_api_key():
    key = "sk-" + secrets.token_hex(16)
    key_hash = hashlib.sha256(key.encode()).hexdigest()
    return key, key_hash 


async def require_api_key(creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme), session: AsyncSession = Depends(get_session)):
    if creds is None:
        raise HTTPException(status_code=401, detail="Missing API key", headers={"WWW-Authenticate": "Bearer"})
    key_hash = hashlib.sha256(creds.credentials.encode()).hexdigest()
    key_result = await session.execute(select(ApiKey).where(ApiKey.key_hash == key_hash))
    matched_key = key_result.scalar_one_or_none()

    if matched_key is None:
        raise HTTPException(status_code=401, detail="Invalid API key", headers={"WWW-Authenticate": "Bearer"})

    if matched_key.project_id is None:
        raise HTTPException(status_code=401, detail="API key is not linked to a project", headers={"WWW-Authenticate": "Bearer"})

    now = datetime.now(timezone.utc)
    if matched_key.revoked_at is not None:
        raise HTTPException(status_code=401, detail="API key has been revoked", headers={"WWW-Authenticate": "Bearer"})

    if matched_key.expires_at and matched_key.expires_at < now:
        raise HTTPException(status_code=401, detail="API key expired", headers={"WWW-Authenticate": "Bearer"})

    matched_key.last_used_at = now
    await session.commit()

    return matched_key