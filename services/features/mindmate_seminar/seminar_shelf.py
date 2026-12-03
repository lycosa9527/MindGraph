"""Move a chat file or shared diagram onto the seminar resource or artifact shelf."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Optional
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from models.domain.auth import User
from models.domain.mindmate_seminar import MindmateSeminarBackgroundFile, MindmateSeminarSession
from services.features.mindmate_seminar.background_files import (
    DIAGRAM_REF_TYPE,
    MAX_BACKGROUND_FILES,
    get_background_file,
    store_background_bytes,
)
from services.features.mindmate_seminar.message_history import seminar_user_label
from services.features.mindmate_seminar.share_canvas import (
    normalize_canvas_diagram_id,
    session_contains_canvas_diagram,
)
from services.features.mindmate_seminar.ws_broadcast import broadcast_to_all
from utils.db.session_open import system_rls_session


def shelf_flags(destination: str) -> tuple[bool, bool]:
    """Return ``(listed, artifact)`` for one shelf destination."""
    if destination == "resource":
        return True, False
    if destination == "artifact":
        return False, True
    raise ValueError("file_type")


def retained_shelf_flags(
    destination: str,
    *,
    already_listed: bool,
    already_artifact: bool,
) -> tuple[bool, bool]:
    """Keep a conversation diagram on the other shelf when it gains one."""
    listed, artifact = shelf_flags(destination)
    return already_listed or listed, already_artifact or artifact


def shelf_title(raw: str) -> str:
    """Keep a diagram caption as a folder filename."""
    cleaned = " ".join((raw or "").replace("\x00", "").split())
    if not cleaned:
        cleaned = "MindGraph"
    return cleaned[:180]


async def shelve_seminar_item(
    session: MindmateSeminarSession,
    user: User,
    *,
    kind: str,
    destination: str,
    file_id: str = "",
    diagram_id: str = "",
    title: str = "",
) -> dict[str, object]:
    """Place one chat file or shared diagram on the chosen shelf."""
    if kind == "file":
        listed, artifact = shelf_flags(destination)
        payload = await _shelve_existing_file(session.id, file_id, listed=listed, artifact=artifact)
    elif kind == "diagram":
        payload = await _shelve_diagram(
            session,
            user,
            diagram_id,
            title,
            destination=destination,
        )
    else:
        raise ValueError("file_type")
    actor_name = seminar_user_label(user) or ""
    await broadcast_to_all(
        session.code,
        {
            "type": "seminar_shelf",
            "destination": destination,
            "file": payload,
            "actor_user_id": int(user.id),
            "actor_name": actor_name,
        },
    )
    return payload


async def _shelf_count(session_id: str, *, artifact: bool) -> int:
    column = MindmateSeminarBackgroundFile.artifact if artifact else MindmateSeminarBackgroundFile.listed
    async with system_rls_session() as db:
        count = await db.scalar(
            select(func.count())
            .select_from(MindmateSeminarBackgroundFile)
            .where(
                MindmateSeminarBackgroundFile.session_id == session_id,
                column.is_(True),
            )
        )
    return int(count or 0)


async def _ensure_room(
    session_id: str,
    *,
    entering_listed: bool,
    entering_artifact: bool,
    already_listed: bool,
    already_artifact: bool,
) -> None:
    if entering_listed and not already_listed:
        if await _shelf_count(session_id, artifact=False) >= MAX_BACKGROUND_FILES:
            raise ValueError("file_limit")
    if entering_artifact and not already_artifact:
        if await _shelf_count(session_id, artifact=True) >= MAX_BACKGROUND_FILES:
            raise ValueError("file_limit")


async def _shelve_existing_file(
    session_id: str,
    file_id: str,
    *,
    listed: bool,
    artifact: bool,
    retain: bool = False,
    destination: str = "",
) -> dict[str, object]:
    cleaned = file_id.strip()
    if not cleaned:
        raise ValueError("room_not_found")
    async with system_rls_session() as db:
        row = await db.get(MindmateSeminarBackgroundFile, cleaned)
        if row is None or row.session_id != session_id:
            raise ValueError("room_not_found")
        already_listed = bool(row.listed)
        already_artifact = bool(row.artifact)
    await _ensure_room(
        session_id,
        entering_listed=listed,
        entering_artifact=artifact,
        already_listed=already_listed,
        already_artifact=already_artifact,
    )
    async with system_rls_session() as db:
        row = await db.get(MindmateSeminarBackgroundFile, cleaned)
        if row is None or row.session_id != session_id:
            raise ValueError("room_not_found")
        if retain:
            row.listed, row.artifact = retained_shelf_flags(
                destination,
                already_listed=bool(row.listed),
                already_artifact=bool(row.artifact),
            )
        else:
            row.listed = listed
            row.artifact = artifact
        await db.commit()
    payload = await get_background_file(session_id, cleaned)
    if payload is None:
        raise ValueError("room_not_found")
    return payload


async def _find_diagram_row(session_id: str, diagram_id: str) -> Optional[str]:
    async with system_rls_session() as db:
        result = await db.execute(
            select(MindmateSeminarBackgroundFile.id).where(
                MindmateSeminarBackgroundFile.session_id == session_id,
                MindmateSeminarBackgroundFile.diagram_id == diagram_id,
            )
        )
        found = result.scalars().first()
        if found is None:
            return None
        return str(found)


async def _shelve_diagram(
    session: MindmateSeminarSession,
    user: User,
    diagram_id: str,
    title: str,
    *,
    destination: str,
) -> dict[str, object]:
    listed, artifact = shelf_flags(destination)
    cleaned = normalize_canvas_diagram_id(diagram_id)
    if cleaned is None or not await session_contains_canvas_diagram(session.id, cleaned):
        raise ValueError("room_not_found")
    existing = await _find_diagram_row(session.id, cleaned)
    if existing is not None:
        return await _shelve_existing_file(
            session.id,
            existing,
            listed=listed,
            artifact=artifact,
            retain=True,
            destination=destination,
        )
    await _ensure_room(
        session.id,
        entering_listed=listed,
        entering_artifact=artifact,
        already_listed=False,
        already_artifact=False,
    )
    body = json.dumps({"diagram_id": cleaned}).encode("utf-8")
    storage_key = await store_background_bytes(f"diagram-{cleaned}.txt", body, "text/plain")
    row = MindmateSeminarBackgroundFile(
        id=str(uuid4()),
        session_id=session.id,
        uploader_user_id=int(user.id),
        filename=shelf_title(title),
        content_type=DIAGRAM_REF_TYPE,
        size_bytes=len(body),
        storage_key=storage_key,
        listed=listed,
        artifact=artifact,
        diagram_id=cleaned,
        created_at=datetime.now(tz=UTC),
    )
    try:
        async with system_rls_session() as db:
            db.add(row)
            await db.commit()
    except IntegrityError:
        raced = await _find_diagram_row(session.id, cleaned)
        if raced is None:
            raise
        return await _shelve_existing_file(
            session.id,
            raced,
            listed=listed,
            artifact=artifact,
            retain=True,
            destination=destination,
        )
    payload = await get_background_file(session.id, row.id)
    if payload is None:
        raise ValueError("room_not_found")
    return payload
