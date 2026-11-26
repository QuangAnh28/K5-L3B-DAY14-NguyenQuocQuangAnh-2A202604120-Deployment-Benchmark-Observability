from hashlib import sha256
from uuid import uuid4

from fastapi import HTTPException

from .config import settings
from .redis_client import r


# Redis time and a single atomic operation keep the window consistent across workers.
admit = r.register_script("""
local clock = redis.call('TIME')
local now = clock[1] * 1000000 + clock[2]
local window = 60000000
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now - window)
if redis.call('ZCARD', KEYS[1]) >= tonumber(ARGV[1]) then
    local oldest = redis.call('ZRANGE', KEYS[1], 0, 0, 'WITHSCORES')
    if not oldest[2] then return 60 end
    return math.max(1, math.ceil((oldest[2] + window - now) / 1000000))
end
redis.call('ZADD', KEYS[1], now, ARGV[2])
redis.call('EXPIRE', KEYS[1], 60)
return 0
""")


def check_rate_limit(key: str) -> None:
    key_id = sha256(key.encode()).hexdigest()
    retry_after = admit(keys=[f"agent:rate:{key_id}"],
                        args=[settings.rate_limit_per_minute, uuid4().hex])
    if retry_after:
        raise HTTPException(status_code=429, detail="Rate limit exceeded",
                            headers={"Retry-After": str(retry_after)})
