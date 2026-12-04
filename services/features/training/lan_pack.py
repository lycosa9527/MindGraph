"""Let one teacher download a course file; the others copy it on the school LAN."""

from __future__ import annotations

import hashlib
import logging
from typing import Any

from services.features.training.constants import SESSION_HARD_TTL_SECONDS
from services.features.training.roles.catalog import is_packed_role_key
from services.features.training.sse import publish_event, publish_user_event
from services.features.training.storage.keys import is_scoped_course_object_key
from services.redis.redis_async_client import get_async_redis
from services.utils.error_types import REDIS_ERRORS

logger = logging.getLogger(__name__)

CLAIM_TTL_SECONDS = 60
_ASSET_PREFIX = "/api/training/assets/"
_SIGNAL_KINDS = frozenset({"offer", "answer", "ice"})


def clean_pack_url(url: str) -> str | None:
    """App path of one course file, or None when it is not a training asset."""
    path = url.strip().split("?", 1)[0]
    if not path.startswith(_ASSET_PREFIX):
        return None
    logical = path[len(_ASSET_PREFIX) :]
    if is_scoped_course_object_key(logical) or is_packed_role_key(logical):
        return path
    return None


def decide_claim(
    *,
    peers: list[int],
    holder: int | None,
    user_id: int,
    claimed: bool,
) -> dict[str, Any]:
    """Who should hit the internet for this file."""
    others = sorted(peer for peer in peers if peer != user_id)
    if others:
        return {"role": "wait", "peers": others, "holder": None}
    if claimed or holder in (None, user_id):
        return {"role": "fetch", "peers": [], "holder": user_id}
    return {"role": "wait", "peers": [], "holder": holder}


def _digest(url: str) -> str:
    return hashlib.sha256(url.encode("utf-8")).hexdigest()[:20]


def _have_key(org_id: int, session_id: str, url: str) -> str:
    return f"training:org:{int(org_id)}:lan:{session_id}:have:{_digest(url)}"


def _claim_key(org_id: int, session_id: str, url: str) -> str:
    return f"training:org:{int(org_id)}:lan:{session_id}:claim:{_digest(url)}"


def _decode(raw: Any) -> str:
    if isinstance(raw, bytes):
        return raw.decode("utf-8")
    return str(raw or "")


def _user_id(raw: Any) -> int:
    try:
        return int(_decode(raw))
    except ValueError:
        return 0


async def mark_pack_have(org_id: int, session_id: str, user_id: int, urls: list[str]) -> None:
    """Remember that this teacher can hand these files to the others."""
    redis = get_async_redis()
    if redis is None:
        return
    cleaned = [url for url in urls if clean_pack_url(url)]
    if not cleaned:
        return
    try:
        async with redis.pipeline(transaction=False) as pipe:
            for url in cleaned[:80]:
                pipe.sadd(_have_key(org_id, session_id, url), str(int(user_id)))
                pipe.expire(_have_key(org_id, session_id, url), SESSION_HARD_TTL_SECONDS)
                pipe.delete(_claim_key(org_id, session_id, url))
            await pipe.execute()
    except REDIS_ERRORS as exc:
        logger.debug("[Training] mark pack have failed: %s", exc)
        return
    await publish_event(
        org_id,
        "pack",
        {"session_id": session_id, "urls": cleaned[:80]},
    )


async def claim_pack_file(
    org_id: int,
    session_id: str,
    user_id: int,
    url: str,
) -> dict[str, Any]:
    """Ask to download this file, or wait for a classmate who already has it."""
    path = clean_pack_url(url)
    if path is None:
        return {"role": "fetch", "peers": [], "holder": user_id}
    redis = get_async_redis()
    if redis is None:
        return decide_claim(peers=[], holder=None, user_id=user_id, claimed=True)
    try:
        members = await redis.smembers(_have_key(org_id, session_id, path))
        peers = [item for item in (_user_id(member) for member in members) if item > 0]
        if any(peer != user_id for peer in peers):
            return decide_claim(peers=peers, holder=None, user_id=user_id, claimed=False)
        claimed = await redis.set(
            _claim_key(org_id, session_id, path),
            str(int(user_id)),
            nx=True,
            ex=CLAIM_TTL_SECONDS,
        )
        holder_raw = await redis.get(_claim_key(org_id, session_id, path))
        holder = _user_id(holder_raw) or None
        if holder == user_id:
            await redis.expire(_claim_key(org_id, session_id, path), CLAIM_TTL_SECONDS)
        return decide_claim(
            peers=peers,
            holder=holder,
            user_id=user_id,
            claimed=bool(claimed),
        )
    except REDIS_ERRORS as exc:
        logger.debug("[Training] claim pack file failed: %s", exc)
        return decide_claim(peers=[], holder=None, user_id=user_id, claimed=True)


async def push_pack_signal(
    org_id: int,
    session_id: str,
    sender_id: int,
    target_id: int,
    kind: str,
    body: str,
) -> None:
    """Hand one WebRTC setup message to another teacher in this class."""
    if kind not in _SIGNAL_KINDS or target_id == sender_id or target_id <= 0:
        return
    await publish_user_event(
        target_id,
        "lan",
        {
            "from": int(sender_id),
            "kind": kind,
            "body": body,
            "session_id": session_id,
            "org_id": int(org_id),
        },
    )
