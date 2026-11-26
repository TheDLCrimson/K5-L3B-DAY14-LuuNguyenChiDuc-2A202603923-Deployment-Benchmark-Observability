"""
Rate limiting (criterion 7): at most RATE_LIMIT_PER_MINUTE requests per API key in any 60 seconds.

Sliding window log in a Redis sorted set, one member per accepted request, scored by its time.
The state is in Redis, so all workers and instances share it and it survives an app restart.
"""
import hashlib
import math
import uuid

from fastapi import HTTPException

from app.config import settings
from app.redis_client import r

WINDOW_US = 60 * 1_000_000  # 60 seconds in microseconds

# One Lua script, so no other request can run between counting and adding.
# The time comes from Redis, so every instance uses the same clock.
# Returns 0 when accepted, else the microseconds until a slot frees up.
_sliding_window = r.register_script("""
local limit, window = tonumber(ARGV[1]), tonumber(ARGV[2])
local t = redis.call('TIME')
local now = t[1] * 1000000 + t[2]
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now - window)
if redis.call('ZCARD', KEYS[1]) >= limit then
  local oldest = redis.call('ZRANGE', KEYS[1], 0, 0, 'WITHSCORES')
  return oldest[2] + window - now
end
redis.call('ZADD', KEYS[1], now, ARGV[3])
redis.call('PEXPIRE', KEYS[1], window / 1000)
return 0
""")


def check_rate_limit(key: str) -> None:
    """Record this request for the API key, or raise 429 with Retry-After."""
    # Only a hash of the key is stored, so Redis never holds the secret.
    redis_key = f"ratelimit:{hashlib.sha256(key.encode()).hexdigest()[:16]}"
    wait_us = _sliding_window(keys=[redis_key], args=[settings.rate_limit_per_minute, WINDOW_US, uuid.uuid4().hex])
    if wait_us > 0:
        retry_after = max(1, math.ceil(wait_us / 1_000_000))
        raise HTTPException(
            status_code=429,
            detail=f"Rate limit exceeded: {settings.rate_limit_per_minute} requests per minute",
            headers={"Retry-After": str(retry_after)},
        )
