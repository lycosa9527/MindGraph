"""Save one seminar line in Postgres, then push it to open sockets.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import NamedTuple, Optional

from sqlalchemy import select

from models.domain.auth import User
from models.domain.mindmate_seminar import MindmateSeminarSession
from services.auth.expert_school_binding import bound_org_ids_for_user
from services.features.mindmate_seminar.config import (
    MINDMATE_COLLAB_DIFY_STREAM_TTL_SEC,
    MINDMATE_COLLAB_MAX_CHAT_CONTENT_CHARS,
    MINDMATE_COLLAB_MAX_LIVE_SECONDS,
)
from services.features.mindmate_seminar.cited_files import DEFAULT_CITED_FILE_QUERY
from services.features.mindmate_seminar.dify_stream import schedule_assistant_reply
from services.features.mindmate_seminar.dify_stream_control import (
    acquire_dify_stream_lock,
    release_dify_stream_lock,
)
from services.features.mindmate_seminar.group_members import user_observes_seminar
from services.features.mindmate_seminar.manager_access import get_mindmate_seminar_manager
from services.features.mindmate_seminar.mention import (
    collab_message_targets_mindmate,
    extract_mindmate_query,
    format_speaker_query,
    mention_aliases_from_org,
    strip_mindmate_mentions,
)
from services.features.mindmate_seminar.message_files import (
    extract_seminar_message_file_ids,
    strip_seminar_message_file_tokens,
)
from services.features.mindmate_seminar.message_history import PersistedCollabMessage
from services.features.mindmate_seminar.redis_keys import normalize_collab_code, session_meta_key
from services.features.mindmate_seminar.seminar_cos_sync import schedule_seminar_cos_sync
from services.features.mindmate_seminar.ws_broadcast import broadcast_to_all
from services.redis.cache.redis_org_cache import org_cache
from services.redis.redis_async_client import get_async_redis
from services.utils.error_types import REDIS_ERRORS
from utils.db.session_open import system_rls_session

logger = logging.getLogger(__name__)

SEMINAR_MESSAGE_KIND_CHAT = "chat"
SEMINAR_MESSAGE_KIND_MINUTES = "minutes"
SEMINAR_MINUTES_MARKER = "[[seminar-summary]]"
_MESSAGE_KINDS = frozenset({SEMINAR_MESSAGE_KIND_CHAT, SEMINAR_MESSAGE_KIND_MINUTES})
_PENDING_LOCK_WAIT_SECONDS = 0.2
_PENDING_LOCK_ATTEMPTS = max(1, int(MINDMATE_COLLAB_DIFY_STREAM_TTL_SEC / _PENDING_LOCK_WAIT_SECONDS))


@dataclass(frozen=True)
class _PendingMindmateTurn:
    """One @MindMate line waiting for the current room reply to finish."""

    code: str
    session_id: str
    content: str
    sender_user_id: int
    aliases: tuple[str, ...]
    speaker_name: Optional[str]


_PENDING_TURN_CAP = 8


class _PendingMindmateHolder:
    """Waiting turns per room, in the order they were sent."""

    def __init__(self) -> None:
        self.turns: dict[str, list[_PendingMindmateTurn]] = {}
        self.waiters: dict[str, asyncio.Task[None]] = {}


_PENDING_MINDMATE = _PendingMindmateHolder()


def clear_pending_mindmate_turns() -> None:
    """Drop queued @MindMate lines. Tests call this so one case cannot start another's."""
    _PENDING_MINDMATE.turns.clear()
    for waiter in _PENDING_MINDMATE.waiters.values():
        if not waiter.done():
            waiter.cancel()
    _PENDING_MINDMATE.waiters.clear()


class SeminarMessageOutcome(NamedTuple):
    """Saved line, or an error code. ``warning`` is set when the line saved but AI did not start."""

    error: Optional[str]
    saved: Optional[PersistedCollabMessage]
    role: str
    warning: Optional[str]


def _failed(error: str) -> SeminarMessageOutcome:
    return SeminarMessageOutcome(error, None, "", None)


def _live_expires_at(session: MindmateSeminarSession) -> datetime:
    """Clock stored on the Redis hash. Key TTL is the 30-day cap, not this value."""
    if session.expires_at is not None:
        return session.expires_at
    started = session.started_at
    if started.tzinfo is None:
        started = started.replace(tzinfo=UTC)
    return started + timedelta(seconds=MINDMATE_COLLAB_MAX_LIVE_SECONDS)


async def ensure_live_seminar_room(session: MindmateSeminarSession) -> bool:
    """Republish Redis when the Postgres row is still live and the room hash is gone."""
    if session.ended_at is not None:
        return False
    redis = get_async_redis()
    if not redis:
        return False
    norm = normalize_collab_code(session.code)
    try:
        if await redis.hexists(session_meta_key(norm), "session_id"):
            return True
    except REDIS_ERRORS as exc:
        logger.warning("[MindmateSeminar] live room check failed code=%s: %s", norm, exc)
        return False
    async with system_rls_session() as db:
        owner = (await db.execute(select(User).where(User.id == session.owner_user_id))).scalar_one_or_none()
        if owner is None:
            return False
        owner_name = owner.name or owner.phone or owner.email or str(session.owner_user_id)
        bound_org_ids = await bound_org_ids_for_user(db, owner)
    manager = get_mindmate_seminar_manager()
    published = await manager.publish_live_room(
        code=session.code,
        session_id=session.id,
        owner_id=session.owner_user_id,
        owner_name=owner_name,
        org_id=session.organization_id,
        title=session.title,
        visibility=session.visibility,
        expires_at=_live_expires_at(session),
        bound_org_ids=bound_org_ids,
        dify_conversation_id=session.dify_conversation_id,
        started_at=session.started_at,
    )
    if published:
        logger.info("[MindmateSeminar] republished live room session=%s code=%s", session.id, norm)
        schedule_seminar_cos_sync(session.id)
    else:
        logger.warning("[MindmateSeminar] republish failed session=%s code=%s", session.id, norm)
    return published


async def _mention_aliases(session: MindmateSeminarSession) -> tuple[str, ...]:
    org_id = session.organization_id
    if org_id is None:
        return ()
    room_org = await org_cache.get_by_id(int(org_id))
    if room_org is None:
        return ()
    return mention_aliases_from_org(room_org)


async def _launch_mindmate_turn(
    session: MindmateSeminarSession,
    content: str,
    sender_user_id: int,
    aliases: tuple[str, ...],
    speaker_name: Optional[str],
) -> None:
    """Resolve Dify ids and start the room stream. Caller already holds the lock."""
    manager = get_mindmate_seminar_manager()
    conversation_id = await manager.resolve_dify_conversation_id(
        session.code,
        fallback=session.dify_conversation_id,
    )
    conversation_server = await manager.resolve_dify_conversation_server(
        session.code,
        fallback=session.dify_conversation_id,
    )
    file_ids = extract_seminar_message_file_ids(content)
    plain = strip_seminar_message_file_tokens(content)
    question = strip_mindmate_mentions(plain, aliases)
    if not question:
        question = DEFAULT_CITED_FILE_QUERY if file_ids else extract_mindmate_query(plain, aliases)
    logger.info(
        "[MindmateSeminar] mindmate start session=%s files=%s question_chars=%s",
        session.id,
        len(file_ids),
        len(question),
    )
    schedule_assistant_reply(
        code=session.code,
        session_id=session.id,
        org_id=session.organization_id,
        user_message=format_speaker_query(speaker_name, question),
        sender_user_id=sender_user_id,
        conversation_id=conversation_id,
        conversation_server=conversation_server,
        file_ids=file_ids,
    )


async def _start_one_pending(norm: str) -> bool:
    """Start the oldest waiting turn. False when the queue is empty or the wait expired."""
    for _ in range(_PENDING_LOCK_ATTEMPTS):
        queue = _PENDING_MINDMATE.turns.get(norm)
        if not queue:
            return False
        turn = queue[0]
        if not await acquire_dify_stream_lock(turn.code):
            await asyncio.sleep(_PENDING_LOCK_WAIT_SECONDS)
            continue
        queue = _PENDING_MINDMATE.turns.get(norm)
        if not queue:
            await release_dify_stream_lock(turn.code)
            return False
        taken = queue.pop(0)
        if not queue:
            _PENDING_MINDMATE.turns.pop(norm, None)
        session = await get_mindmate_seminar_manager().load_session_by_id(taken.session_id)
        if session is None:
            await release_dify_stream_lock(taken.code)
            await broadcast_to_all(
                taken.code,
                {"type": "error", "code": "dify_error", "message": "AI response failed"},
            )
            continue
        await _launch_mindmate_turn(
            session,
            taken.content,
            taken.sender_user_id,
            taken.aliases,
            taken.speaker_name,
        )
        return True
    logger.warning("[MindmateSeminar] pending @MindMate expired code=%s", norm)
    leftover = _PENDING_MINDMATE.turns.pop(norm, [])
    for item in leftover:
        await broadcast_to_all(item.code, {"type": "error", "code": "mindmate_responding"})
    return False


async def _drain_pending_mindmate(norm: str) -> None:
    """Start every queued @MindMate, in send order, after the room lock frees."""
    try:
        started = True
        while started:
            started = await _start_one_pending(norm)
    finally:
        waiter = asyncio.current_task()
        if _PENDING_MINDMATE.waiters.get(norm) is waiter:
            _PENDING_MINDMATE.waiters.pop(norm, None)


def _queue_mindmate_turn(turn: _PendingMindmateTurn) -> list[_PendingMindmateTurn]:
    """Keep each waiting @MindMate for this room, in send order, and ensure a waiter is running.

    Turns past the cap are returned so the caller can tell those senders the line was not kept.
    """
    norm = normalize_collab_code(turn.code)
    queue = _PENDING_MINDMATE.turns.setdefault(norm, [])
    queue.append(turn)
    overflow = len(queue) - _PENDING_TURN_CAP
    dropped: list[_PendingMindmateTurn] = []
    if overflow > 0:
        dropped = queue[:overflow]
        del queue[:overflow]
    waiter = _PENDING_MINDMATE.waiters.get(norm)
    if waiter is None or waiter.done():
        _PENDING_MINDMATE.waiters[norm] = asyncio.create_task(
            _drain_pending_mindmate(norm),
            name=f"mindmate-seminar-pending:{norm}",
        )
    return dropped


async def _start_mindmate(
    session: MindmateSeminarSession,
    content: str,
    sender_user_id: int,
    aliases: tuple[str, ...],
    speaker_name: Optional[str] = None,
) -> Optional[str]:
    """Start the shared AI reply. A busy room queues this turn instead of dropping it."""
    code = session.code
    if await acquire_dify_stream_lock(code):
        await _launch_mindmate_turn(session, content, sender_user_id, aliases, speaker_name)
        return None
    logger.info("[MindmateSeminar] queue @MindMate session=%s code=%s", session.id, code)
    dropped = _queue_mindmate_turn(
        _PendingMindmateTurn(
            code=code,
            session_id=session.id,
            content=content,
            sender_user_id=sender_user_id,
            aliases=aliases,
            speaker_name=speaker_name,
        )
    )
    for item in dropped:
        await broadcast_to_all(item.code, {"type": "error", "code": "mindmate_responding"})
    return None


async def send_seminar_message(
    *,
    session_id: str,
    user_id: int,
    username: Optional[str],
    content: str,
    to_mindmate: bool,
    kind: str,
) -> SeminarMessageOutcome:
    """Insert one chat or minutes line and broadcast the saved row."""
    text = content.strip()
    if kind not in _MESSAGE_KINDS or not text:
        return _failed("invalid_payload")
    if len(text) > MINDMATE_COLLAB_MAX_CHAT_CONTENT_CHARS:
        return _failed("content_too_long")
    if kind == SEMINAR_MESSAGE_KIND_MINUTES and (to_mindmate or not text.startswith(SEMINAR_MINUTES_MARKER)):
        return _failed("invalid_payload")

    manager = get_mindmate_seminar_manager()
    session = await manager.load_session_by_id(session_id)
    if session is None:
        return _failed("not_found")
    if not await manager.user_may_connect(user_id, session):
        return _failed("forbidden")
    if await user_observes_seminar(session.id, user_id):
        return _failed("observer_readonly")
    if await manager.session_is_closing(session.code):
        return _failed("room_closed")
    if not await manager.session_accepts_chat(session.code):
        return _failed("room_closed")

    await ensure_live_seminar_room(session)
    await manager.refresh_participant_ttl(session.code, user_id)
    await manager.touch_activity(session.code)

    role = "assistant" if kind == SEMINAR_MESSAGE_KIND_MINUTES else "user"
    sender_id = None if kind == SEMINAR_MESSAGE_KIND_MINUTES else user_id
    saved = await manager.persist_message(
        session.id,
        role=role,
        content=text,
        sender_user_id=sender_id,
        room_code=session.code,
    )
    if kind == SEMINAR_MESSAGE_KIND_MINUTES:
        await broadcast_to_all(
            session.code,
            {
                "type": "seminar_minutes",
                "id": saved.id,
                "prev_id": saved.prev_id,
                "created_at": saved.created_at,
                "content": text,
            },
        )
        return SeminarMessageOutcome(None, saved, role, None)

    aliases = await _mention_aliases(session)
    asks_mindmate = collab_message_targets_mindmate(to_mindmate, text, aliases)
    await broadcast_to_all(
        session.code,
        {
            "type": "user_message",
            "id": saved.id,
            "prev_id": saved.prev_id,
            "created_at": saved.created_at,
            "content": text,
            "sender_user_id": user_id,
            "username": username,
            "to_mindmate": asks_mindmate,
        },
    )
    warning = None
    if asks_mindmate:
        warning = await _start_mindmate(session, text, user_id, aliases, username)
    return SeminarMessageOutcome(None, saved, role, warning)
