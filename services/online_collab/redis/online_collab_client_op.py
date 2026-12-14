"""Short-lived reservations and replayable ACKs for workshop updates."""

import asyncio
import json
import logging
import uuid
from dataclasses import dataclass
from typing import Any

from services.online_collab.common.online_collab_constants import DEFAULT_REDIS_HOT_PATH_TIMEOUT_SEC
from services.online_collab.redis.online_collab_redis_keys import client_op_dedupe_key
from services.utils.error_types import REDIS_ERRORS

logger = logging.getLogger(__name__)

CLIENT_OP_TTL_SEC = 120
_APPLIED_PREFIX = "applied:"
_FINISH_OP = """
local current = redis.call('GET', KEYS[1])
if ARGV[3] == '' then
    if current ~= ARGV[1] then return 0 end
    return redis.call('DEL', KEYS[1])
end
if current ~= ARGV[1] and current ~= ARGV[2] then return 0 end
redis.call('SET', KEYS[1], ARGV[3], 'EX', ARGV[4])
return 1
"""


@dataclass(frozen=True, slots=True)
class ClientOpReservation:
    """Only the worker holding this token can finish or abandon an operation."""

    key: str
    token: str

    @property
    def consumed_token(self) -> str:
        """Written inside the edit itself; never releasable or replayable as an ACK."""
        return f"consumed:{self.token}"

    async def finish(self, redis: Any, ack: dict[str, Any] | None) -> bool:
        """Cache the original ACK, or release only a provably unused reservation."""
        value = "" if ack is None else _APPLIED_PREFIX + json.dumps(ack, separators=(",", ":"))
        try:
            async with asyncio.timeout(DEFAULT_REDIS_HOT_PATH_TIMEOUT_SEC):
                result = await redis.eval(
                    _FINISH_OP, 1, self.key, self.token, self.consumed_token, value, CLIENT_OP_TTL_SEC
                )
            return result == 1
        except REDIS_ERRORS as exc:
            logger.warning("[WorkshopWS] client operation finalization failed: %s", exc)
            return False


async def reserve_client_op(
    redis: Any, code: str, user_id: int, client_op_id: str
) -> ClientOpReservation | dict[str, Any] | None:
    """Return ownership, a completed ACK, or None for an unconfirmed operation.

    Never infer completion from the room's current document. A legacy "1",
    another worker's reservation, or expiry between SET and GET proves nothing.
    Redis failures propagate so the handler cannot apply an unguarded edit.
    """
    key = client_op_dedupe_key(code, user_id, client_op_id)
    token = f"pending:{uuid.uuid4().hex}"
    async with asyncio.timeout(DEFAULT_REDIS_HOT_PATH_TIMEOUT_SEC):
        if await redis.set(key, token, nx=True, ex=CLIENT_OP_TTL_SEC):
            return ClientOpReservation(key, token)
        raw = await redis.get(key)
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    if not isinstance(raw, str) or not raw.startswith(_APPLIED_PREFIX):
        return None
    ack = json.loads(raw.removeprefix(_APPLIED_PREFIX))
    if (
        isinstance(ack, dict)
        and ack.get("type") == "update_ack"
        and ack.get("client_op_id") == client_op_id
        and isinstance(ack.get("ws_msg_id"), str)
    ):
        return ack
    return None
