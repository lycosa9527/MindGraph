"""Atomic user and organization hash updates for the shared Redis instance.

Only committed writers replace hashes. Readers and startup warmers fill missing
entries and repair indexes only when the indexed fields still match.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from typing import Any

from services.redis.redis_async_ops import AsyncRedisOps
from services.utils.error_types import REDIS_ERRORS

# Keys: row, zero or more indexes, delete marker. Arguments: TTL, ID, mode,
# indexed field/value pairs followed by all serialized field/value pairs.
_STORE_LUA = """
if redis.call('EXISTS', KEYS[#KEYS]) == 1 then return 0 end
local replace = ARGV[3] == 'replace'
local last = #KEYS - 1
local written = 0
if replace then redis.call('DEL', KEYS[1]) end
if redis.call('EXISTS', KEYS[1]) == 0 then
  redis.call('HSET', KEYS[1], unpack(ARGV, 2 * last + 2))
  redis.call('EXPIRE', KEYS[1], ARGV[1])
  written = 1
end
local ttl = redis.call('PTTL', KEYS[1])
if ttl > 0 and redis.call('HGET', KEYS[1], 'id') == ARGV[2] then
  for i = 2, last do
    if replace then
      redis.call('SET', KEYS[i], ARGV[2], 'PX', ttl)
    elseif redis.call('HGET', KEYS[1], ARGV[2*i]) == ARGV[2*i+1] then
      redis.call('SET', KEYS[i], ARGV[2], 'NX', 'PX', ttl)
    end
  end
end
return written
"""

_INVALIDATE_LUA = """
redis.call('DEL', KEYS[1])
if tonumber(ARGV[2]) > 0 then
  redis.call('SET', KEYS[#KEYS], '1', 'EX', ARGV[2])
end
for i = 2, #KEYS - 1 do
  if redis.call('GET', KEYS[i]) == ARGV[1] then redis.call('DEL', KEYS[i]) end
end
return 1
"""


async def invalidate_hash(client: Any, keys: list[str], owner: int, deleted_ttl: int) -> None:
    """Fence late publishers after deletion without removing reassigned indexes."""
    script = client.register_script(_INVALIDATE_LUA)
    await script(keys=[*keys, f"{keys[0]}:deleted"], args=[str(owner), str(deleted_ttl)], client=client)


@dataclass(frozen=True)
class EntityHash:
    """One row and its secondary indexes (field name to Redis key)."""

    key: str
    fields: dict[str, str]
    indexes: dict[str, str]
    ttl: int

    async def store(self, client: Any, *, replace: bool, script: Any = None) -> bool:
        """Run or enqueue one atomic row update with its indexes and TTL."""
        if script is None:
            script = client.register_script(_STORE_LUA)
        args = [str(self.ttl), self.fields["id"], "replace" if replace else "fill"]
        for field in self.indexes:
            args.extend((field, self.fields[field]))
        for field, value in self.fields.items():
            args.extend((field, value))
        keys = [self.key, *self.indexes.values(), f"{self.key}:deleted"]
        return bool(await script(keys=keys, args=args, client=client))


async def warm_hashes(client: Any, entries: Iterable[EntityHash]) -> int:
    """Pipeline one atomic script per row. Already-warm rows count as successes."""
    script = client.register_script(_STORE_LUA)
    async with client.pipeline(transaction=False) as pipe:
        for entry in entries:
            await entry.store(pipe, replace=False, script=script)
        results = await pipe.execute()
    return len(results)


async def read_index[T](
    client: Any,
    key: str,
    read_by_id: Callable[[int], Awaitable[T | None]],
    matches: Callable[[T], bool],
) -> T | None:
    """Treat an index as a hint; a stale pointer must never select another row."""
    try:
        raw = await client.get(key)
        if not raw:
            return None
        row = await read_by_id(int(raw))
        if row is not None and matches(row):
            return row
        if row is not None:
            await AsyncRedisOps.compare_and_delete(key, str(int(raw)))
    except REDIS_ERRORS:
        return None
    return None
