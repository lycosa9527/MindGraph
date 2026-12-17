"""Live face-to-face notes stored as seminar markdown.

One recording session is one COS object. Saves during that session overwrite
it. A later session asks for a fresh file and keeps its own timestamped row.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from sqlalchemy import func, select

from models.domain.auth import User
from models.domain.mindmate_seminar import MindmateSeminarBackgroundFile, MindmateSeminarSession
from services.features.mindmate_seminar.background_files import (
    MAX_BACKGROUND_BYTES,
    MAX_BACKGROUND_FILES,
    STATIC_ROOT,
    get_background_file,
    safe_background_filename,
    seminar_disk_path,
)
from services.features.mindmate_seminar.message_history import seminar_user_label
from services.features.mindmate_seminar.redis_keys import (
    face_chat_lock_key,
    face_chat_lock_scan_pattern,
    face_chat_preview_key,
    face_chat_preview_scan_pattern,
    face_chat_sweep_key,
)
from services.features.mindmate_seminar.seminar_file_storage import (
    cos_seminar_enabled,
    put_seminar_bytes_sync,
    read_seminar_bytes_sync,
)
from services.features.mindmate_seminar.ws_broadcast import broadcast_to_all
from services.features.workshop_chat.attachment_storage import build_logical_key
from services.redis.redis_async_client import get_async_redis
from services.utils.error_types import REDIS_ERRORS
from utils.db.session_open import system_rls_session

logger = logging.getLogger(__name__)

FACE_CHAT_KIND = "face_chat"
FACE_CHAT_LOCK_TTL_SEC = 120
_MAX_CHARS = 400_000
_FANOUT_CHARS = 48_000
_MARKDOWN_TYPE = "text/plain"


def parse_face_chat_lock(raw: object) -> tuple[int, str, str] | None:
    """Return ``(user id, client token, file id)`` for one lock value."""
    if isinstance(raw, bytes):
        text = raw.decode("utf-8", "replace")
    elif isinstance(raw, str):
        text = raw
    else:
        return None
    user_text, sep, rest = text.partition("|")
    if not sep or not user_text.isdigit():
        return None
    token, _, file_id = rest.partition("|")
    token = token.strip()
    if not token:
        return None
    return int(user_text), token, file_id


def face_chat_lock_decision(
    holder: tuple[int, str, str] | None,
    user_id: int,
    token: str,
    *,
    refresh: bool,
) -> str:
    """``acquire`` a free lock, ``refresh`` the same recorder, or ``busy``."""
    if holder is None:
        return "busy" if refresh else "acquire"
    holder_user, holder_token, _file_id = holder
    if holder_user == user_id and holder_token == token:
        return "refresh"
    return "busy"


def _lock_text(user_id: int, token: str, file_id: str = "") -> str:
    return f"{int(user_id)}|{token}|{file_id}"


def _lock_prefix(user_id: int, token: str) -> str:
    return f"{int(user_id)}|{token}|"


_TOUCH_LOCK_LUA = """
local raw = redis.call('GET', KEYS[1])
if not raw then
  return 0
end
if string.sub(raw, 1, #ARGV[1]) ~= ARGV[1] then
  return 0
end
local file_id = ARGV[2]
if file_id == '' then
  file_id = string.sub(raw, #ARGV[1] + 1)
end
redis.call('SET', KEYS[1], ARGV[1] .. file_id, 'EX', ARGV[3])
return 1
"""

_RELEASE_LOCK_LUA = """
local raw = redis.call('GET', KEYS[1])
if not raw then
  return 0
end
if string.sub(raw, 1, #ARGV[1]) ~= ARGV[1] then
  return 0
end
return redis.call('DEL', KEYS[1])
"""

_DROP_USER_LOCK_LUA = """
local raw = redis.call('GET', KEYS[1])
if not raw then
  return 0
end
local prefix = ARGV[1]
if string.sub(raw, 1, #prefix) ~= prefix then
  return 0
end
return redis.call('DEL', KEYS[1])
"""


async def _touch_face_chat_lock(code: str, user_id: int, token: str, file_id: str) -> bool:
    redis = get_async_redis()
    try:
        touched = await redis.eval(
            _TOUCH_LOCK_LUA,
            1,
            face_chat_lock_key(code),
            _lock_prefix(user_id, token),
            file_id,
            str(FACE_CHAT_LOCK_TTL_SEC),
        )
    except REDIS_ERRORS as exc:
        logger.warning("[MindmateSeminarFaceChat] lock refresh failed code=%s user=%s: %s", code, user_id, exc)
        return False
    return bool(touched)


async def hold_face_chat_lock(code: str, user_id: int, token: str, *, refresh: bool) -> bool:
    """Keep the single-recorder lock for this client token."""
    cleaned = token.strip()
    if not cleaned:
        return False
    if not refresh:
        redis = get_async_redis()
        try:
            acquired = await redis.set(
                face_chat_lock_key(code),
                _lock_text(user_id, cleaned),
                nx=True,
                ex=FACE_CHAT_LOCK_TTL_SEC,
            )
        except REDIS_ERRORS as exc:
            logger.warning("[MindmateSeminarFaceChat] lock acquire failed code=%s user=%s: %s", code, user_id, exc)
            return False
        if acquired:
            return True
    return await _touch_face_chat_lock(code, user_id, cleaned, "")


async def remember_face_chat_file(code: str, user_id: int, token: str, file_id: str) -> None:
    """Attach the notes file to the recorder lock and extend its TTL."""
    cleaned = token.strip()
    if not cleaned or not file_id:
        return
    await _touch_face_chat_lock(code, user_id, cleaned, file_id)


async def face_chat_locked_file_id(code: str, user_id: int, token: str) -> str:
    """Return the notes file already bound to this recorder, if any."""
    cleaned = token.strip()
    if not cleaned:
        return ""
    redis = get_async_redis()
    try:
        holder = parse_face_chat_lock(await redis.get(face_chat_lock_key(code)))
    except REDIS_ERRORS as exc:
        logger.warning("[MindmateSeminarFaceChat] lock read failed code=%s user=%s: %s", code, user_id, exc)
        return ""
    if holder is None:
        return ""
    if face_chat_lock_decision(holder, user_id, cleaned, refresh=True) != "refresh":
        return ""
    return holder[2]


async def release_face_chat_lock(code: str, user_id: int, token: str) -> bool:
    """Drop the lock when this recorder stops. Another token is left alone."""
    cleaned = token.strip()
    if not cleaned:
        return False
    redis = get_async_redis()
    try:
        released = await redis.eval(
            _RELEASE_LOCK_LUA,
            1,
            face_chat_lock_key(code),
            _lock_prefix(user_id, cleaned),
        )
    except REDIS_ERRORS as exc:
        logger.warning("[MindmateSeminarFaceChat] lock release failed code=%s user=%s: %s", code, user_id, exc)
        return False
    return bool(released)


async def release_face_chat_for_user(code: str, user_id: int) -> bool:
    """Drop this person's recorder lock when they leave the seminar."""
    if user_id <= 0 or not code.strip():
        return False
    redis = get_async_redis()
    try:
        dropped = await redis.eval(
            _DROP_USER_LOCK_LUA,
            1,
            face_chat_lock_key(code),
            f"{int(user_id)}|",
        )
    except REDIS_ERRORS as exc:
        logger.warning(
            "[MindmateSeminarFaceChat] leave release failed code=%s user=%s: %s",
            code,
            user_id,
            exc,
        )
        return False
    if not dropped:
        return False
    await clear_face_chat_preview(code)
    await broadcast_to_all(code, face_chat_status_frame("stopped", int(user_id), ""))
    return True


def normalize_face_chat_filename(raw: str) -> str:
    """Keep a markdown basename for the archived notes."""
    name = safe_background_filename((raw or "").strip() or "face-chat.md")
    if Path(name).suffix.lower() != ".md":
        name = safe_background_filename(f"{Path(name).stem}.md")
    return name


def face_chat_body(content: str) -> bytes:
    """UTF-8 bytes for one notes snapshot. Empty text is rejected."""
    text = (content or "").replace("\x00", "").strip()
    if not text:
        raise ValueError("empty_reply")
    if len(text) > _MAX_CHARS:
        raise ValueError("file_too_large")
    data = text.encode("utf-8")
    if len(data) > MAX_BACKGROUND_BYTES:
        raise ValueError("file_too_large")
    return data


async def upsert_face_chat_document(
    session: MindmateSeminarSession,
    user: User,
    *,
    content: str,
    filename: str = "",
    file_id: str = "",
    token: str = "",
    fresh: bool = False,
) -> dict[str, object]:
    """Create or overwrite the recorder's markdown artifact and tell the room.

    ``fresh`` starts another timestamped file while this recorder still holds
    the lock. The previous session stays on COS.
    """
    data = face_chat_body(content)
    user_id = int(user.id)
    requested = file_id.strip()
    target = requested
    if not target:
        if not await hold_face_chat_lock(session.code, user_id, token, refresh=False):
            raise ValueError("face_chat_busy")
        if not fresh:
            target = await face_chat_locked_file_id(session.code, user_id, token)
    saved_id = ""
    if target:
        try:
            saved_id = await _replace_face_chat(session.id, user_id, target, data)
        except ValueError as exc:
            if requested or str(exc) != "file_missing":
                raise
    if not saved_id:
        saved_id = await _create_face_chat(
            session.id,
            user_id,
            normalize_face_chat_filename(filename),
            data,
        )
    await remember_face_chat_file(session.code, user_id, token, saved_id)
    saved = await get_background_file(session.id, saved_id)
    if saved is None:
        raise ValueError("upload_failed")
    await broadcast_to_all(session.code, {"type": "seminar_artifact", "file": saved})
    await announce_face_chat_text(session.code, user, token, content, file_id=saved_id)
    return saved


async def _replace_face_chat(session_id: str, user_id: int, file_id: str, data: bytes) -> str:
    async with system_rls_session() as db:
        row = await db.get(MindmateSeminarBackgroundFile, file_id)
        if row is None or row.session_id != session_id:
            raise ValueError("file_missing")
        if row.kind != FACE_CHAT_KIND or int(row.uploader_user_id) != user_id:
            raise ValueError("forbidden")
        storage_key = row.storage_key
        content_type = row.content_type or _MARKDOWN_TYPE
    await asyncio.to_thread(
        put_seminar_bytes_sync,
        storage_key,
        data,
        content_type,
        STATIC_ROOT,
    )
    async with system_rls_session() as db:
        row = await db.get(MindmateSeminarBackgroundFile, file_id)
        if row is None or row.session_id != session_id:
            raise ValueError("file_missing")
        row.size_bytes = len(data)
        await db.commit()
    return file_id


async def _create_face_chat(session_id: str, user_id: int, filename: str, data: bytes) -> str:
    async with system_rls_session() as db:
        count = await db.scalar(
            select(func.count())
            .select_from(MindmateSeminarBackgroundFile)
            .where(
                MindmateSeminarBackgroundFile.session_id == session_id,
                MindmateSeminarBackgroundFile.artifact.is_(True),
            )
        )
    if int(count or 0) >= MAX_BACKGROUND_FILES:
        raise ValueError("file_limit")
    storage_key = await asyncio.to_thread(
        put_seminar_bytes_sync,
        build_logical_key(filename),
        data,
        _MARKDOWN_TYPE,
        STATIC_ROOT,
    )
    row_id = str(uuid4())
    row = MindmateSeminarBackgroundFile(
        id=row_id,
        session_id=session_id,
        uploader_user_id=user_id,
        filename=filename,
        content_type=_MARKDOWN_TYPE,
        size_bytes=len(data),
        storage_key=storage_key,
        listed=False,
        artifact=True,
        kind=FACE_CHAT_KIND,
        created_at=datetime.now(tz=UTC),
    )
    async with system_rls_session() as db:
        db.add(row)
        await db.commit()
    return row_id


def clip_face_chat_fanout(content: str) -> str:
    """Keep the newest lines inside one seminar websocket frame."""
    text = (content or "").replace("\x00", "").strip()
    if len(text) <= _FANOUT_CHARS:
        return text
    return text[-_FANOUT_CHARS:]


def face_chat_status_frame(phase: str, user_id: int, name: str, file_id: str = "") -> dict[str, object]:
    """Room frame that opens or closes the shared face-to-face notes."""
    return {
        "type": "face_chat_status",
        "phase": phase,
        "user_id": int(user_id),
        "name": name,
        "file_id": file_id,
    }


def face_chat_text_frame(user_id: int, name: str, file_id: str, content: str) -> dict[str, object]:
    """Room frame carrying the transcript everyone else should read."""
    return {
        "type": "face_chat_live",
        "user_id": int(user_id),
        "name": name,
        "file_id": file_id,
        "content": content,
    }


def _read_face_chat_bytes(storage_key: str) -> bytes:
    if cos_seminar_enabled():
        stored = read_seminar_bytes_sync(storage_key, max_bytes=MAX_BACKGROUND_BYTES)
        if stored:
            return stored
    path = seminar_disk_path(storage_key)
    if path is None or not path.is_file():
        return b""
    try:
        return path.read_bytes()
    except OSError as exc:
        logger.warning("[MindmateSeminarFaceChat] local read failed: %s", exc)
        return b""


async def _stored_face_chat_text(session_id: str, file_id: str) -> str:
    if not file_id:
        return ""
    async with system_rls_session() as db:
        row = await db.get(MindmateSeminarBackgroundFile, file_id)
        if row is None or row.session_id != session_id or row.kind != FACE_CHAT_KIND:
            return ""
        storage_key = row.storage_key
    data = await asyncio.to_thread(_read_face_chat_bytes, storage_key)
    if not data:
        return ""
    return clip_face_chat_fanout(data.decode("utf-8", "replace"))


async def _preview_text(code: str) -> str:
    redis = get_async_redis()
    try:
        raw = await redis.get(face_chat_preview_key(code))
    except REDIS_ERRORS as exc:
        logger.warning("[MindmateSeminarFaceChat] preview read failed code=%s: %s", code, exc)
        return ""
    if isinstance(raw, bytes):
        return raw.decode("utf-8", "replace")
    if isinstance(raw, str):
        return raw
    return ""


async def remember_face_chat_preview(code: str, content: str) -> None:
    """Keep the latest shared transcript for teachers who join mid-recording."""
    text = clip_face_chat_fanout(content)
    if not text:
        return
    redis = get_async_redis()
    try:
        await redis.set(face_chat_preview_key(code), text, ex=FACE_CHAT_LOCK_TTL_SEC)
    except REDIS_ERRORS as exc:
        logger.warning("[MindmateSeminarFaceChat] preview write failed code=%s: %s", code, exc)


async def clear_face_chat_locks_after_restart() -> int:
    """Drop recorder locks left behind when this process died.

    The lock outlives the microphone socket in Redis. A restart would otherwise
    tell the room that someone is still recording.
    """
    redis = get_async_redis()
    try:
        owned = await redis.set(face_chat_sweep_key(), "1", nx=True, ex=20)
    except REDIS_ERRORS as exc:
        logger.warning("[MindmateSeminarFaceChat] restart sweep skipped: %s", exc)
        return 0
    if not owned:
        return 0
    keys: list[str] = []
    try:
        for pattern in (face_chat_lock_scan_pattern(), face_chat_preview_scan_pattern()):
            async for key in redis.scan_iter(match=pattern, count=100):
                keys.append(key.decode("utf-8") if isinstance(key, bytes) else str(key))
        if not keys:
            logger.info("[MindmateSeminarFaceChat] no stale recorder locks after restart")
            return 0
        deleted = await redis.delete(*keys)
    except REDIS_ERRORS as exc:
        logger.warning("[MindmateSeminarFaceChat] restart sweep failed: %s", exc)
        return 0
    count = int(deleted or 0)
    logger.info("[MindmateSeminarFaceChat] cleared %s stale recorder key(s) after restart", count)
    return count


async def clear_face_chat_preview(code: str) -> None:
    """Drop the shared transcript when recording starts over or stops."""
    redis = get_async_redis()
    try:
        await redis.delete(face_chat_preview_key(code))
    except REDIS_ERRORS as exc:
        logger.warning("[MindmateSeminarFaceChat] preview clear failed code=%s: %s", code, exc)


async def announce_face_chat_status(code: str, phase: str, user: User, file_id: str = "") -> None:
    """Tell the room that face-to-face notes started or stopped."""
    if phase == "stopped":
        await clear_face_chat_preview(code)
    elif phase == "started":
        await clear_face_chat_preview(code)
    await broadcast_to_all(
        code,
        face_chat_status_frame(phase, int(user.id), seminar_user_label(user) or "", file_id),
    )


async def publish_face_chat_text(
    code: str,
    user: User,
    token: str,
    content: str,
    *,
    file_id: str = "",
) -> None:
    """Fan the recorder's transcript out to every teacher in the seminar."""
    text = clip_face_chat_fanout(content)
    if not text:
        raise ValueError("empty_reply")
    holder = parse_face_chat_lock(await _lock_raw(code))
    if holder is None or face_chat_lock_decision(holder, int(user.id), token, refresh=True) != "refresh":
        raise ValueError("face_chat_busy")
    bound_file = file_id or holder[2]
    await remember_face_chat_preview(code, text)
    await broadcast_to_all(
        code,
        face_chat_text_frame(int(user.id), seminar_user_label(user) or "", bound_file, text),
    )


async def announce_face_chat_text(
    code: str,
    user: User,
    token: str,
    content: str,
    *,
    file_id: str = "",
) -> None:
    """Share a saved snapshot. A missed fan-out does not undo the COS write."""
    try:
        await publish_face_chat_text(code, user, token, content, file_id=file_id)
    except ValueError as exc:
        logger.warning("[MindmateSeminarFaceChat] text fan-out skipped code=%s: %s", code, exc)


async def _lock_raw(code: str) -> object:
    redis = get_async_redis()
    try:
        return await redis.get(face_chat_lock_key(code))
    except REDIS_ERRORS as exc:
        logger.warning("[MindmateSeminarFaceChat] lock read failed code=%s: %s", code, exc)
        return None


async def face_chat_join_state(session: MindmateSeminarSession) -> dict[str, object] | None:
    """Transcript already on the way, for a teacher who opens the room mid-recording."""
    holder = parse_face_chat_lock(await _lock_raw(session.code))
    if holder is None:
        return None
    user_id, _token, file_id = holder
    content = await _preview_text(session.code)
    if not content:
        content = await _stored_face_chat_text(session.id, file_id)
    name = ""
    async with system_rls_session() as db:
        speaker = await db.get(User, user_id)
        if speaker is not None:
            name = seminar_user_label(speaker) or ""
    return {
        "user_id": user_id,
        "name": name,
        "file_id": file_id,
        "content": content,
    }


async def list_face_chat_documents(session_id: str) -> list[dict[str, object]]:
    """Newest timestamped face-to-face markdown files for this seminar."""
    async with system_rls_session() as db:
        result = await db.execute(
            select(MindmateSeminarBackgroundFile)
            .where(
                MindmateSeminarBackgroundFile.session_id == session_id,
                MindmateSeminarBackgroundFile.kind == FACE_CHAT_KIND,
                MindmateSeminarBackgroundFile.artifact.is_(True),
            )
            .order_by(MindmateSeminarBackgroundFile.created_at.desc())
        )
        rows = list(result.scalars().all())
    return [
        {
            "id": row.id,
            "filename": row.filename,
            "created_at": row.created_at.isoformat(),
            "size_bytes": row.size_bytes,
        }
        for row in rows
    ]
