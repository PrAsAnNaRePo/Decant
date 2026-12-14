import redis.asyncio as redis
from redis.exceptions import RedisError
import logging

from auth import require_api_key
from decant_shared.models import ApiKey

from fastapi import Depends, HTTPException
from settings import settings

LIMIT = 60
logger = logging.getLogger(__name__)

r = redis.Redis(
    host=settings.redis_host,
    port=settings.redis_port,
    decode_responses=True,
)

async def rate_limit(caller: ApiKey = Depends(require_api_key)):
    redis_key = f"rl:{caller.id}"
    try:
        count = await r.incr(redis_key)
        ttl = await r.ttl(redis_key)
        if ttl == -1:
            await r.expire(redis_key, LIMIT)
            ttl = LIMIT
    except RedisError:
        logger.error("Redis unavailable, skipping rate limit")
        return caller
    
    if count > LIMIT:
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded",
            headers={"Retry-After": str(ttl)},
        )
    return caller