"""One WAV recording beside the original face-to-face transcript.

The markdown file stays the spoken text. This object is the microphone audio
for that same session, named ``{transcript file id}.wav``, so a later edit can
open both. It is not listed in the seminar folder.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import select

from models.domain.auth import User
from models.domain.mindmate_seminar import MindmateSeminarBackgroundFile, MindmateSeminarSession
from services.features.mindmate_seminar.background_files import STATIC_ROOT, get_background_file
from services.features.mindmate_seminar.face_chat_files import (
    FACE_CHAT_KIND,
    face_chat_locked_file_id,
)
from services.features.mindmate_seminar.seminar_file_storage import (
    put_seminar_bytes_sync,
    read_seminar_bytes_sync,
)
from services.features.workshop_chat.attachment_storage import build_logical_key
from utils.db.session_open import system_rls_session

logger = logging.getLogger(__name__)

FACE_CHAT_AUDIO_KIND = "face_chat_audio"
FACE_CHAT_AUDIO_MAX_BYTES = 120 * 1024 * 1024
_WAV_TYPE = "audio/wav"


def face_chat_audio_filename(parent_file_id: str) -> str:
    """WAV name that points back at the transcript row."""
    return f"{parent_file_id.strip()}.wav"


def validate_face_chat_wav(data: bytes) -> bytes:
    """Accept one PCM WAV. Anything else is not this recording."""
    if len(data) < 44 or not data.startswith(b"RIFF") or data[8:12] != b"WAVE":
        raise ValueError("file_type")
    if len(data) > FACE_CHAT_AUDIO_MAX_BYTES:
        raise ValueError("file_too_large")
    return data


async def _parent_owned(session_id: str, user_id: int, parent_file_id: str) -> bool:
    async with system_rls_session() as db:
        row = await db.get(MindmateSeminarBackgroundFile, parent_file_id)
    if row is None or row.session_id != session_id:
        return False
    return row.kind == FACE_CHAT_KIND and int(row.uploader_user_id) == user_id


async def _audio_id(session_id: str, filename: str) -> str:
    async with system_rls_session() as db:
        found = await db.scalar(
            select(MindmateSeminarBackgroundFile.id).where(
                MindmateSeminarBackgroundFile.session_id == session_id,
                MindmateSeminarBackgroundFile.kind == FACE_CHAT_AUDIO_KIND,
                MindmateSeminarBackgroundFile.filename == filename,
            )
        )
    return str(found) if found else ""


async def _write_audio(storage_key: str, data: bytes) -> None:
    await asyncio.to_thread(
        put_seminar_bytes_sync,
        storage_key,
        data,
        _WAV_TYPE,
        STATIC_ROOT,
    )


async def upsert_face_chat_audio(
    session: MindmateSeminarSession,
    user: User,
    *,
    parent_file_id: str,
    token: str,
    data: bytes,
) -> dict[str, object]:
    """Store the recording for the transcript this recorder just saved."""
    wav = validate_face_chat_wav(data)
    user_id = int(user.id)
    parent = parent_file_id.strip()
    locked = await face_chat_locked_file_id(session.code, user_id, token)
    if locked != parent:
        raise ValueError("face_chat_busy")
    if not await _parent_owned(session.id, user_id, parent):
        raise ValueError("forbidden")
    filename = face_chat_audio_filename(parent)
    existing = await _audio_id(session.id, filename)
    if existing:
        async with system_rls_session() as db:
            row = await db.get(MindmateSeminarBackgroundFile, existing)
            if row is None or row.session_id != session.id:
                raise ValueError("file_missing")
            storage_key = row.storage_key
        await _write_audio(storage_key, wav)
        async with system_rls_session() as db:
            row = await db.get(MindmateSeminarBackgroundFile, existing)
            if row is None:
                raise ValueError("file_missing")
            row.size_bytes = len(wav)
            await db.commit()
        saved_id = existing
    else:
        storage_key = build_logical_key(filename)
        await _write_audio(storage_key, wav)
        saved_id = str(uuid4())
        row = MindmateSeminarBackgroundFile(
            id=saved_id,
            session_id=session.id,
            uploader_user_id=user_id,
            filename=filename,
            content_type=_WAV_TYPE,
            size_bytes=len(wav),
            storage_key=storage_key,
            listed=False,
            artifact=False,
            kind=FACE_CHAT_AUDIO_KIND,
            created_at=datetime.now(tz=UTC),
        )
        async with system_rls_session() as db:
            db.add(row)
            await db.commit()
    saved = await get_background_file(session.id, saved_id)
    if saved is None:
        raise ValueError("upload_failed")
    logger.info(
        "[FaceChatAudio] saved user=%s parent=%s bytes=%s",
        user_id,
        parent,
        len(wav),
    )
    return saved


async def read_face_chat_audio(session_id: str, parent_file_id: str) -> tuple[bytes, str]:
    """WAV stored beside one face-chat transcript. Missing audio is file_missing."""
    parent = parent_file_id.strip()
    if not parent:
        raise ValueError("file_missing")
    async with system_rls_session() as db:
        row = await db.get(MindmateSeminarBackgroundFile, parent)
    if row is None or row.session_id != session_id or row.kind != FACE_CHAT_KIND:
        raise ValueError("file_missing")
    filename = face_chat_audio_filename(parent)
    audio_id = await _audio_id(session_id, filename)
    if not audio_id:
        raise ValueError("file_missing")
    async with system_rls_session() as db:
        audio = await db.get(MindmateSeminarBackgroundFile, audio_id)
        if audio is None or audio.session_id != session_id or audio.kind != FACE_CHAT_AUDIO_KIND:
            raise ValueError("file_missing")
        storage_key = audio.storage_key
    data = await asyncio.to_thread(
        read_seminar_bytes_sync,
        storage_key,
        max_bytes=FACE_CHAT_AUDIO_MAX_BYTES,
    )
    if not data:
        raise ValueError("file_missing")
    return data, filename
