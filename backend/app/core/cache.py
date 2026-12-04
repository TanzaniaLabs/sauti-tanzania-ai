"""Redis session & rate-limit store with in-memory fallback for local dev/testing."""

import json
import time
from typing import Any, Dict, Optional

from app.core.config import get_settings

settings = get_settings()


class InMemoryCache:
    def __init__(self) -> None:
        self._store: Dict[str, tuple[str, Optional[float]]] = {}
        self._counters: Dict[str, tuple[int, float]] = {}

    async def get(self, key: str) -> Optional[str]:
        item = self._store.get(key)
        if not item:
            return None
        val, expires_at = item
        if expires_at is not None and time.time() > expires_at:
            self._store.pop(key, None)
            return None
        return val

    async def set(self, key: str, value: str, ex: Optional[int] = None) -> None:
        expires_at = time.time() + ex if ex else None
        self._store[key] = (value, expires_at)

    async def delete(self, key: str) -> None:
        self._store.pop(key, None)

    async def incr_with_window(self, key: str, window_seconds: int = 60) -> int:
        now = time.time()
        count, reset_at = self._counters.get(key, (0, now + window_seconds))
        if now > reset_at:
            count = 0
            reset_at = now + window_seconds
        count += 1
        self._counters[key] = (count, reset_at)
        return count

    async def ping(self) -> bool:
        return True


class CacheManager:
    def __init__(self) -> None:
        self._memory = InMemoryCache()
        self._redis = None
        self._redis_checked = False

    async def _get_backend(self):
        if self._redis is not None:
            return self._redis
        if self._redis_checked and settings.USE_IN_MEMORY_REDIS_FALLBACK:
            return self._memory
        self._redis_checked = True
        try:
            import redis.asyncio as aioredis

            client = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
            await client.ping()
            self._redis = client
            return self._redis
        except Exception:
            if settings.USE_IN_MEMORY_REDIS_FALLBACK:
                return self._memory
            raise

    async def get_json(self, key: str) -> Optional[Any]:
        backend = await self._get_backend()
        raw = await backend.get(key)
        return json.loads(raw) if raw else None

    async def set_json(self, key: str, value: Any, ttl_seconds: int = 3600) -> None:
        backend = await self._get_backend()
        await backend.set(key, json.dumps(value), ex=ttl_seconds)

    async def delete(self, key: str) -> None:
        backend = await self._get_backend()
        await backend.delete(key)

    async def check_rate_limit(self, identifier: str, limit_per_minute: int) -> bool:
        backend = await self._get_backend()
        key = f"rl:{identifier}:{int(time.time() // 60)}"
        if isinstance(backend, InMemoryCache):
            count = await backend.incr_with_window(key, 60)
        else:
            count = await backend.incr(key)
            if count == 1:
                await backend.expire(key, 60)
        return count <= limit_per_minute

    async def health(self) -> dict:
        backend = await self._get_backend()
        ok = await backend.ping()
        mode = "in_memory_fallback" if isinstance(backend, InMemoryCache) else "redis"
        return {"ok": bool(ok), "mode": mode}


cache_manager = CacheManager()
