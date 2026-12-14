"""Redis-backed pairing codes for file-reader → 文档总结 package ingest.

Author: lycosa9527
Made by: MindSpring Team

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import logging
import secrets
from dataclasses import dataclass, field
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, PositiveInt, ValidationError

from services.knowledge.chat_handoff_sse import publish_handoff_status
from services.redis.redis_async_ops import AsyncRedisOps

logger = logging.getLogger(__name__)

HANDOFF_TTL_SECONDS = 600
HANDOFF_KEY_PREFIX = "chat_handoff:"
RATE_KEY_PREFIX = "chat_handoff_rate:"
USER_CODES_PREFIX = "chat_handoff_user:"


class ChatHandoffRecord(BaseModel):
    """Stored handoff session metadata."""

    model_config = ConfigDict(frozen=True, strict=True)

    user_id: PositiveInt
    package_id: PositiveInt
    status: Literal["waiting", "received", "done", "failed"]
    document_id: Optional[PositiveInt] = None
    nonce: str | None = None


@dataclass(frozen=True)
class ChatHandoffClaim:
    """Only the ingest that wrote this exact received payload can finish it."""

    code: str
    user_id: int
    package_id: int
    received_payload: str = field(repr=False)


@dataclass(frozen=True)
class WaitingHandoffSession:
    """Active website pairing session for the desktop client."""

    code: str
    package_id: int
    status: str
    expires_in_seconds: int


def _code_key(code: str) -> str:
    return f"{HANDOFF_KEY_PREFIX}{code}"


def _rate_key(user_id: int) -> str:
    return f"{RATE_KEY_PREFIX}{user_id}"


def _user_codes_key(user_id: int) -> str:
    return f"{USER_CODES_PREFIX}{user_id}"


def _generate_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def _parse_handoff(raw: str | None) -> Optional[ChatHandoffRecord]:
    if not raw:
        return None
    try:
        record = ChatHandoffRecord.model_validate_json(raw)
    except ValidationError:
        return None
    if (record.status == "done") != (record.document_id is not None):
        return None
    return record


async def load_handoff(code: str) -> Optional[ChatHandoffRecord]:
    """Load handoff record by pairing code."""
    return _parse_handoff(await AsyncRedisOps.get(_code_key(code)))


async def revoke_handoff_code(code: str, user_id: int, package_id: int | None = None) -> bool:
    """Delete a waiting pairing code owned by the user. Idempotent."""
    key = _code_key(code)
    raw = await AsyncRedisOps.get(key)
    record = _parse_handoff(raw)
    if not raw or record is None:
        if package_id is not None:
            await AsyncRedisOps.set_remove(_user_codes_key(user_id), code)
        return False
    if record.user_id != user_id or record.status != "waiting":
        return False
    if package_id is not None and record.package_id != package_id:
        return False
    if not await AsyncRedisOps.compare_and_delete(key, raw):
        return False
    await AsyncRedisOps.set_remove(_user_codes_key(user_id), code)
    logger.info(
        "[ChatHandoff] Revoked waiting code for user=%s package=%s",
        user_id,
        record.package_id,
    )
    return True


async def revoke_waiting_handoffs_for_package(user_id: int, package_id: int) -> int:
    """Revoke all waiting pairing codes for a user + package."""
    codes = await AsyncRedisOps.set_members(_user_codes_key(user_id))
    revoked = 0
    for code in codes:
        if await revoke_handoff_code(code, user_id, package_id):
            revoked += 1
    return revoked


async def mint_handoff_code(user_id: int, package_id: int) -> str:
    """Create a six-digit pairing code bound to user + package."""
    rate_count = await AsyncRedisOps.increment(_rate_key(user_id), ttl_seconds=600)
    if rate_count is not None and rate_count > 20:
        raise ValueError("Too many pairing codes requested; try again later")

    # One waiting code per package — drop any prior live pairing for this corpus.
    await revoke_waiting_handoffs_for_package(user_id, package_id)

    for _ in range(8):
        code = _generate_code()
        payload = ChatHandoffRecord(
            user_id=user_id, package_id=package_id, status="waiting", nonce=secrets.token_hex(16)
        ).model_dump_json()
        stored = await AsyncRedisOps.set_with_ttl_if_not_exists(_code_key(code), payload, HANDOFF_TTL_SECONDS)
        if stored:
            await AsyncRedisOps.set_add(
                _user_codes_key(user_id),
                code,
                ttl_seconds=HANDOFF_TTL_SECONDS,
            )
            logger.info("[ChatHandoff] Minted code for user=%s package=%s", user_id, package_id)
            return code
    raise RuntimeError("Failed to allocate pairing code")


async def claim_handoff_for_ingest(code: str, user_id: int) -> Optional[ChatHandoffClaim]:
    """Atomically transition ``waiting`` → ``received`` for a single ingest."""
    key = _code_key(code)
    raw = await AsyncRedisOps.get(key)
    if not raw:
        return None
    record = _parse_handoff(raw)
    if record is None or record.user_id != user_id or record.status != "waiting":
        return None
    new_payload = ChatHandoffRecord(
        user_id=user_id, package_id=record.package_id, status="received", nonce=secrets.token_hex(16)
    ).model_dump_json()
    claimed = await AsyncRedisOps.compare_and_set_with_ttl(
        key,
        raw,
        new_payload,
        HANDOFF_TTL_SECONDS,
    )
    if not claimed:
        return None
    await AsyncRedisOps.set_remove(_user_codes_key(user_id), code)
    logger.info("[ChatHandoff] Claimed code for ingest user=%s package=%s", user_id, record.package_id)
    return ChatHandoffClaim(
        code=code,
        user_id=user_id,
        package_id=record.package_id,
        received_payload=new_payload,
    )


async def update_handoff_status(
    claim: ChatHandoffClaim,
    status: Literal["done", "failed"],
    document_id: Optional[int] = None,
) -> bool:
    """Finish this ingest exactly once. Later indexing never changes the result."""
    if status not in ("done", "failed") or (status == "done") != (document_id is not None):
        return False
    terminal = ChatHandoffRecord(
        user_id=claim.user_id,
        package_id=claim.package_id,
        status=status,
        document_id=document_id,
    )
    updated = await AsyncRedisOps.compare_and_set_with_ttl(
        _code_key(claim.code), claim.received_payload, terminal.model_dump_json(), HANDOFF_TTL_SECONDS
    )
    if not updated:
        return False
    await publish_handoff_status(claim.code, status, claim.package_id, document_id)
    return True


async def list_waiting_handoffs(user_id: int) -> List[WaitingHandoffSession]:
    """Return pairing codes the website is waiting on for this user."""
    codes = await AsyncRedisOps.set_members(_user_codes_key(user_id))
    sessions: List[WaitingHandoffSession] = []
    for code in codes:
        record = await load_handoff(code)
        if record is None or record.user_id != user_id:
            await AsyncRedisOps.set_remove(_user_codes_key(user_id), code)
            continue
        if record.status != "waiting":
            await AsyncRedisOps.set_remove(_user_codes_key(user_id), code)
            continue
        ttl = await AsyncRedisOps.get_ttl(_code_key(code))
        expires = max(0, int(ttl)) if ttl and ttl > 0 else HANDOFF_TTL_SECONDS
        sessions.append(
            WaitingHandoffSession(
                code=code,
                package_id=record.package_id,
                status=record.status,
                expires_in_seconds=expires,
            )
        )
    return sessions
