"""键值存储：Redis / 内存双后端，经注册表按配置选择。

用于验证码限流计数等短期状态，数据不要求持久化。
新增后端（如 memcached）：继承实现 KV 协议后 @kv_backends.register("name")。
"""

import asyncio
import time
from typing import Protocol

from app.core.registry import Registry


class KV(Protocol):
    async def incr(self, key: str, ttl: int) -> int: ...
    async def set(self, key: str, value: str, ttl: int) -> None: ...
    async def set_if_absent(self, key: str, value: str, ttl: int) -> bool: ...
    async def get(self, key: str) -> str | None: ...


kv_backends: Registry[str, type] = Registry("kv_backend")


@kv_backends.register("memory")
class MemoryKV:
    def __init__(self) -> None:
        self._data: dict[str, tuple[str, float]] = {}
        self._lock = asyncio.Lock()

    def _now(self) -> float:
        return time.monotonic()

    def _get_live(self, key: str) -> str | None:
        item = self._data.get(key)
        if item is None:
            return None
        value, expires_at = item
        if expires_at < self._now():
            self._data.pop(key, None)
            return None
        return value

    async def incr(self, key: str, ttl: int) -> int:
        async with self._lock:
            current = self._get_live(key)
            if current is None:
                value = 1
                expires_at = self._now() + ttl
            else:
                value = int(current) + 1
                expires_at = self._data[key][1]
            self._data[key] = (str(value), expires_at)
            return value

    async def set(self, key: str, value: str, ttl: int) -> None:
        async with self._lock:
            self._data[key] = (value, self._now() + ttl)

    async def set_if_absent(self, key: str, value: str, ttl: int) -> bool:
        async with self._lock:
            if self._get_live(key) is not None:
                return False
            self._data[key] = (value, self._now() + ttl)
            return True

    async def get(self, key: str) -> str | None:
        async with self._lock:
            return self._get_live(key)


@kv_backends.register("redis")
class RedisKV:
    def __init__(self, url: str) -> None:
        import redis.asyncio as aioredis

        self._redis = aioredis.from_url(url, decode_responses=True)

    async def incr(self, key: str, ttl: int) -> int:
        value = await self._redis.eval(
            "local value=redis.call('INCR', KEYS[1]); "
            "if value == 1 then redis.call('EXPIRE', KEYS[1], ARGV[1]); end; "
            "return value",
            1,
            key,
            ttl,
        )
        return int(value)

    async def set(self, key: str, value: str, ttl: int) -> None:
        await self._redis.set(key, value, ex=ttl)

    async def set_if_absent(self, key: str, value: str, ttl: int) -> bool:
        return bool(await self._redis.set(key, value, ex=ttl, nx=True))

    async def get(self, key: str) -> str | None:
        return await self._redis.get(key)


_instances: dict[str, KV] = {}


def build_kv(redis_url: str | None) -> KV:
    """按 redis_url 缓存实例，同一进程复用连接；None 表示内存后端。"""
    if redis_url not in _instances:
        backend = kv_backends.get("redis" if redis_url else "memory")
        _instances[redis_url] = backend(redis_url) if redis_url else backend()
    return _instances[redis_url]
