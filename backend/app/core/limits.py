"""Rate limits. Redis in production; memory only for development and tests (one process)."""

import logging
from collections import defaultdict

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core import clock
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import keyed_hash

log = logging.getLogger("app.limits")
_memory: dict[str, tuple[int, int]] = defaultdict(lambda: (0, 0))
_redis: Redis | None = None


def _client() -> Redis | None:
    global _redis
    if _redis is None and get_settings().redis_url:
        _redis = Redis.from_url(get_settings().redis_url, socket_timeout=2, socket_connect_timeout=2)
    return _redis


async def hit(name: str, who: str, limit: int, seconds: int) -> None:
    """Count one try; refuse when there were too many in this time window."""
    window = int(clock.now().timestamp()) // seconds
    key = f"limit:{name}:{keyed_hash(who)[:24]}"
    client = _client()
    count = None
    if client is not None:
        full_key = f"{key}:{window}"
        try:
            async with client.pipeline(transaction=True) as pipe:
                pipe.incr(full_key)
                pipe.expire(full_key, seconds)
                count, _ = await pipe.execute()
        except (RedisError, OSError):
            # Without Redis people must still be able to punch. Each process then counts for itself
            log.exception("rate limits without redis")
    if count is None:
        if len(_memory) > 50_000:
            _memory.clear()
        old_window, count = _memory[key]
        count = count + 1 if old_window == window else 1
        _memory[key] = (window, count)
    if count > limit:
        raise AppError(429, "too_many_tries", "Too many tries. Please wait a few minutes and try again.")


async def ping() -> bool:
    client = _client()
    return client is None or bool(await client.ping())


def reset_for_tests() -> None:
    _memory.clear()
