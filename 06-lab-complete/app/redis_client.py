"""
Shared Redis client for the rate limiter and the cost guard.

Creating the client opens no connection, so the app starts even when Redis is down.
"""
import redis

from app.config import settings

# Short timeouts keep /ready quick when Redis is unreachable.
# The pool is capped per worker process (2 workers x 20 stays under a 50-connection free Redis),
# and a request waits for a free connection instead of failing at once.
_pool = redis.BlockingConnectionPool.from_url(
    settings.redis_url,
    max_connections=20,
    timeout=2,
    socket_connect_timeout=2,
    socket_timeout=2,
    decode_responses=True,
)
r = redis.Redis(connection_pool=_pool)


def redis_healthy() -> bool:
    try:
        return bool(r.ping())
    except redis.RedisError:
        return False


def close() -> None:
    _pool.disconnect()
