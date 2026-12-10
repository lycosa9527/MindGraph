"""Live class room: hands, questions, and comments, plus flying danmu."""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any

from services.features.training.constants import SESSION_HARD_TTL_SECONDS
from services.features.training.sse import publish_event
from services.redis.redis_async_client import get_async_redis
from services.utils.error_types import REDIS_ERRORS

logger = logging.getLogger(__name__)

ROOM_KINDS = frozenset({"hand", "hand_down", "question", "comment", "danmu", "emoji"})
CHAT_KINDS = frozenset({"hand", "hand_down", "question", "comment"})
ROOM_EMOJIS = frozenset(
    {
        "👍",
        "👏",
        "❤️",
        "😂",
        "🤔",
        "🎉",
        "🔥",
        "💡",
        "✅",
        "❓",
        "🙌",
        "😄",
        "😮",
        "💪",
        "⭐",
        "👀",
    }
)
DANMU_LIMIT = 30
TEXT_LIMIT = 200
NAME_LIMIT = 40
CHAT_KEEP = 200
_BREAKS = re.compile(r"[\x00-\x1f\x7f]+")
_SPACES = re.compile(r"\s+")
_GAPS = {
    "hand": ("hand", 1),
    "hand_down": ("hand_down", 1),
    "emoji": ("emoji", 1),
    "danmu": ("danmu", 2),
    "question": ("question", 3),
    "comment": ("comment", 2),
}


class RoomRejected(Exception):
    """The room refused this post. ``code`` is safe to return to the client."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def room_post_allowed(*, kind: str, instructor: bool, in_class: bool) -> str | None:
    """Return an error code, or None when this person may post."""
    if kind not in ROOM_KINDS:
        return "bad_kind"
    if not instructor and not in_class:
        return "class_only"
    if instructor and kind != "comment":
        return "instructor_watches"
    return None


def clean_room_text(kind: str, text: str) -> str:
    """Trim a room post. Hands carry no text. Emoji must be one from the set."""
    if kind in {"hand", "hand_down"}:
        return ""
    if kind == "emoji":
        token = text.strip()
        if token not in ROOM_EMOJIS:
            raise RoomRejected("bad_emoji")
        return token
    limit = DANMU_LIMIT if kind == "danmu" else TEXT_LIMIT
    cleaned = _SPACES.sub(" ", _BREAKS.sub(" ", text)).strip()
    if not cleaned:
        raise RoomRejected("empty")
    return cleaned[:limit]


def clean_room_name(name: str, user_id: int) -> str:
    """A short label for the chat and the flying line."""
    cleaned = _SPACES.sub(" ", _BREAKS.sub(" ", name)).strip()
    if not cleaned:
        cleaned = f"User {int(user_id)}"
    return cleaned[:NAME_LIMIT]


def _log_key(org_id: int, session_id: str) -> str:
    return f"training:org:{int(org_id)}:room:{session_id}:log"


def _hand_key(org_id: int, session_id: str) -> str:
    return f"training:org:{int(org_id)}:room:{session_id}:hands"


def _seq_key(org_id: int, session_id: str) -> str:
    return f"training:org:{int(org_id)}:room:{session_id}:seq"


def _rate_key(org_id: int, session_id: str, user_id: int, bucket: str) -> str:
    return f"training:org:{int(org_id)}:room:{session_id}:rate:{int(user_id)}:{bucket}"


def _text(value: Any) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8")
    if isinstance(value, str):
        return value
    return ""


def _decode(raw: Any) -> dict[str, Any] | None:
    text = _text(raw)
    if not text:
        return None
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return None
    if not isinstance(parsed, dict):
        return None
    return parsed


def _as_int(value: Any) -> int:
    if isinstance(value, bytes):
        value = value.decode("utf-8")
    return int(value)


async def post_room_message(
    org_id: int,
    session_id: str,
    *,
    user_id: int,
    name: str,
    kind: str,
    text: str,
) -> dict[str, Any] | None:
    """Store a chat line or publish a danmu. None means the hand did not change."""
    if kind not in ROOM_KINDS:
        raise RoomRejected("bad_kind")
    body_text = clean_room_text(kind, text)
    label = clean_room_name(name, user_id)
    redis = get_async_redis()
    if redis is None:
        raise RoomRejected("unavailable")
    hands = _hand_key(org_id, session_id)
    user_key = str(int(user_id))
    try:
        held = bool(_text(await redis.hget(hands, user_key)))
    except REDIS_ERRORS as exc:
        logger.debug("[Training] room post failed: %s", exc)
        raise RoomRejected("unavailable") from exc
    if (kind == "hand" and held) or (kind == "hand_down" and not held):
        return None
    bucket, gap = _GAPS[kind]
    try:
        won = await redis.set(
            _rate_key(org_id, session_id, user_id, bucket),
            "1",
            nx=True,
            ex=gap,
        )
    except REDIS_ERRORS as exc:
        logger.debug("[Training] room post failed: %s", exc)
        raise RoomRejected("unavailable") from exc
    if not won:
        raise RoomRejected("rate_limited")
    try:
        seq = _as_int(await redis.incr(_seq_key(org_id, session_id)))
        if kind == "hand":
            await redis.hset(hands, user_key, label)
        elif kind == "hand_down":
            await redis.hdel(hands, user_key)
        message = {
            "id": seq,
            "kind": kind,
            "user_id": int(user_id),
            "name": label,
            "text": body_text,
            "at": int(time.time() * 1000),
        }
        if kind in CHAT_KINDS:
            log_key = _log_key(org_id, session_id)
            await redis.rpush(log_key, json.dumps(message, separators=(",", ":")))
            await redis.ltrim(log_key, -CHAT_KEEP, -1)
            await redis.expire(log_key, SESSION_HARD_TTL_SECONDS)
        await redis.expire(hands, SESSION_HARD_TTL_SECONDS)
        await redis.expire(_seq_key(org_id, session_id), SESSION_HARD_TTL_SECONDS)
    except REDIS_ERRORS as exc:
        logger.debug("[Training] room post failed: %s", exc)
        raise RoomRejected("unavailable") from exc
    await publish_event(org_id, "room", {"session_id": session_id, **message})
    return message


async def read_room(org_id: int, session_id: str) -> dict[str, Any]:
    """Recent chat lines and who still has a hand up. Danmu is not replayed."""
    try:
        redis = get_async_redis()
        if redis is None:
            return {"messages": [], "hands": []}
        raw_log = await redis.lrange(_log_key(org_id, session_id), 0, -1)
        raw_hands = await redis.hgetall(_hand_key(org_id, session_id))
    except REDIS_ERRORS as exc:
        logger.debug("[Training] room read failed: %s", exc)
        return {"messages": [], "hands": []}
    messages: list[dict[str, Any]] = []
    for item in raw_log or []:
        parsed = _decode(item)
        if parsed is None or parsed.get("kind") not in CHAT_KINDS:
            continue
        messages.append(parsed)
    hands: list[dict[str, Any]] = []
    for field, value in (raw_hands or {}).items():
        key = _text(field)
        label = _text(value).strip()
        if not key or not label:
            continue
        try:
            user_id = int(key)
        except ValueError:
            continue
        hands.append({"user_id": user_id, "name": label[:NAME_LIMIT]})
    hands.sort(key=lambda item: (str(item["name"]), int(item["user_id"])))
    return {"messages": messages[-CHAT_KEEP:], "hands": hands}
