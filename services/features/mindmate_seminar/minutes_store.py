"""Private minutes draft for one person in a seminar.

The row is the kept card. Sending the card to the room deletes it.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any, Optional

from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert as pg_insert

from models.domain.mindmate_seminar import MindmateSeminarMinutesDraft
from utils.db.session_open import system_rls_session

MAX_MINUTES_DRAFT_CHARS = 80_000


def canonical_minutes_draft(raw: object) -> str:
    """JSON text for one kept card. Rejects anything that is not an object."""
    if not isinstance(raw, dict) or not raw:
        raise ValueError("empty")
    text = json.dumps(raw, ensure_ascii=False, separators=(",", ":"))
    if len(text) > MAX_MINUTES_DRAFT_CHARS:
        raise ValueError("draft_too_large")
    return text


def minutes_draft_body(raw: str) -> Optional[dict[str, Any]]:
    """Parse a stored card. A broken row is treated as missing."""
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if not isinstance(parsed, dict) or not parsed:
        return None
    return parsed


async def load_minutes_draft(session_id: str, user_id: int) -> Optional[dict[str, Any]]:
    """Return this person's kept card, or None when they have not kept one."""
    async with system_rls_session() as db:
        row = await db.get(MindmateSeminarMinutesDraft, (session_id, user_id))
        if row is None:
            return None
        return minutes_draft_body(row.body)


async def save_minutes_draft(session_id: str, user_id: int, raw: object) -> dict[str, Any]:
    """Insert or replace this person's kept card."""
    text = canonical_minutes_draft(raw)
    updated_at = datetime.now(UTC)
    stmt = pg_insert(MindmateSeminarMinutesDraft).values(
        session_id=session_id,
        user_id=user_id,
        body=text,
        updated_at=updated_at,
    )
    excluded = stmt.excluded
    stmt = stmt.on_conflict_do_update(
        index_elements=["session_id", "user_id"],
        set_={"body": excluded.body, "updated_at": excluded.updated_at},
    )
    async with system_rls_session() as db:
        await db.execute(stmt)
        await db.commit()
    stored = minutes_draft_body(text)
    if stored is None:
        raise ValueError("empty")
    return stored


async def delete_minutes_draft(session_id: str, user_id: int) -> None:
    """Drop the kept card after it is sent, or when the person clears it."""
    async with system_rls_session() as db:
        await db.execute(
            delete(MindmateSeminarMinutesDraft).where(
                MindmateSeminarMinutesDraft.session_id == session_id,
                MindmateSeminarMinutesDraft.user_id == user_id,
            )
        )
        await db.commit()
