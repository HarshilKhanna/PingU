"""Redis token-bucket rate limiter per tenant."""
from fastapi import Request, HTTPException
from app.config import settings

LUA_TOKEN_BUCKET = """
local key = KEYS[1]
local limit = tonumber(ARGV[1])
local window = tonumber(ARGV[2])
local current = redis.call('INCR', key)
if current == 1 then
    redis.call('EXPIRE', key, window)
end
if current > limit then
    return 0
end
return 1
"""


async def check_rate_limit(request: Request, tenant_id: str) -> None:
    redis = request.app.state.redis
    key = f"rate:{tenant_id}"
    allowed = await redis.eval(
        LUA_TOKEN_BUCKET,
        1,
        key,
        str(settings.RATE_LIMIT_REQUESTS),
        str(settings.RATE_LIMIT_WINDOW),
    )
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail=f"Rate limit exceeded: max {settings.RATE_LIMIT_REQUESTS} requests per {settings.RATE_LIMIT_WINDOW}s",
        )
