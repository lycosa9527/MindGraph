"""Cache-aside fill for entity hashes that never replaces an existing entry.

Writers cache after their commit and overwrite unconditionally. A reader that
loaded the row before that commit must not put the older row back, so it writes
the hash only when the key is missing, and sets the lookup indexes with NX.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from typing import Any, Dict, List, Sequence

_FILL_IF_ABSENT_LUA = """
if redis.call('EXISTS', KEYS[1]) == 1 then
  return 0
end
redis.call('HSET', KEYS[1], unpack(ARGV, 2))
redis.call('EXPIRE', KEYS[1], ARGV[1])
return 1
"""


class _ScriptHolder:
    """Registered script per client (EVALSHA after the first call)."""

    script: Any = None
    client: Any = None


async def fill_hash_if_absent(
    redis_client: Any,
    hash_key: str,
    mapping: Dict[str, str],
    index_keys: Sequence[str],
    index_value: str,
    ttl: int,
) -> bool:
    """Write ``mapping`` unless ``hash_key`` exists; True when the hash was written.

    Missing index keys are filled either way, so a lookup by index does not keep
    missing while the hash itself is still cached.
    """
    if not mapping:
        return False
    if _ScriptHolder.client is not redis_client:
        _ScriptHolder.script = redis_client.register_script(_FILL_IF_ABSENT_LUA)
        _ScriptHolder.client = redis_client
    flat: List[str] = [str(ttl)]
    for field, value in mapping.items():
        flat.extend((field, value))
    written = bool(await _ScriptHolder.script(keys=[hash_key], args=flat))
    if index_keys:
        async with redis_client.pipeline(transaction=False) as pipe:
            for index_key in index_keys:
                pipe.set(index_key, index_value, ex=ttl, nx=True)
            await pipe.execute()
    return written
