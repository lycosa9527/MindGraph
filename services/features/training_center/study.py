"""Lesson-scoped study data, shared by the classroom, MindMate and map navigation."""

import asyncio
from dataclasses import asdict
from typing import Any

from services.features.training_center.errors import TrainingCenterError
from services.features.training_center.store import lesson_media_source
from services.features.training_center.study_maps import load_map
from services.features.training_center.study_summaries import load_summary
from services.features.training_center.transcript import Transcript, load_transcript
from utils.db.session_open import system_rls_session


async def lesson_transcript(lesson_id: str, *, author: bool) -> tuple[str, Transcript]:
    """Resolve visibility on every request and release the database before reading COS."""
    async with system_rls_session() as db:
        key, duration, title = await lesson_media_source(db, lesson_id, author=author)
    try:
        transcript = await asyncio.to_thread(load_transcript, key, duration)
    except OSError as exc:
        raise TrainingCenterError("transcript_unavailable") from exc
    if transcript is None:
        raise TrainingCenterError("transcript_unavailable")
    return title, transcript


async def lesson_study(lesson_id: str, *, author: bool) -> dict[str, Any]:
    """Return cues, a summary and a diagram from the same transcript revision."""
    title, transcript = await lesson_transcript(lesson_id, author=author)
    diagram, summary = await asyncio.gather(
        asyncio.to_thread(load_map, lesson_id, transcript),
        asyncio.to_thread(load_summary, lesson_id, transcript),
    )
    if diagram:
        diagram["spec"]["topic"] = title
    return {
        "revision": transcript.revision,
        "summary": summary,
        "cues": [asdict(cue) for cue in transcript.cues],
        "map": diagram,
    }


async def map_destination(lesson_id: str, revision: str, node_id: str, *, author: bool) -> int:
    """Resolve a node against the current map; clients cannot supply a timestamp."""
    _, transcript = await lesson_transcript(lesson_id, author=author)
    if revision != transcript.revision:
        raise TrainingCenterError("stale_map")
    diagram = await asyncio.to_thread(load_map, lesson_id, transcript)
    if not diagram or node_id not in diagram["anchors"]:
        raise TrainingCenterError("stale_map")
    return int(diagram["anchors"][node_id])
