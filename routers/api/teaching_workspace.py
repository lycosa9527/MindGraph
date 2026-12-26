"""Signed-in task history and immutable style imports under /interactive-pages."""

import json
from collections.abc import Awaitable, Callable, Iterator
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response
from pydantic import BaseModel, ConfigDict, Field, JsonValue, TypeAdapter, ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from config.database import get_async_db
from models.domain.auth import User
from services.features.teaching_workspace import ITEM_PATTERN, Collection, Summary, WorkspaceFiles
from services.utils.error_types import BACKGROUND_INFRA_ERRORS, COS_SDK_ERRORS, SQLAlchemyError
from utils.auth import get_current_user

# The interactive_pages parent supplies the prefix and tags.
router = APIRouter()
ItemId = Annotated[str, Path(pattern=ITEM_PATTERN)]
_TASK_BYTES = 5 * 1024 * 1024
_SKILL_BYTES = 512 * 1024
_HEADER_BYTES = 2048  # Includes worst-case JSON escaping of a 200-character title.


class TaskWrite(BaseModel):
    """The client owns the entire editor snapshot, but not the storage identity."""

    model_config = ConfigDict(extra="forbid")
    title: str = Field(max_length=200)
    version: int = Field(ge=0, strict=True)
    state: dict[str, JsonValue]


class TaskSummary(Summary):
    """Server-assigned revision metadata; no content in the history list."""

    title: str
    updated_at: str
    version: int


class TaskDetail(TaskSummary):
    """The editor snapshot, including its retained output revisions."""

    state: dict[str, JsonValue]


class SkillWrite(BaseModel):
    """A normalized style bundle, treated exclusively as inert JSON."""

    model_config = ConfigDict(extra="forbid")
    name: str = Field(max_length=200)
    skill: dict[str, JsonValue]


class InstalledSkill(SkillWrite):
    """One account-local installation."""

    id: str


class SkillCatalog(BaseModel):
    """Only the bounded identity fields from an optional imported catalog entry."""

    slug: str = Field(min_length=1, max_length=128)
    version: str = Field(min_length=1, max_length=64)
    publisher: str = Field(max_length=160)


class SkillSummary(Summary):
    """No skill guidance is included in the picker."""

    name: str
    catalog: SkillCatalog | None = None


class PageQuery(BaseModel):
    """Limit response size independently of the owner's collection size."""

    limit: int = Field(default=30, ge=1, le=100)
    offset: int = Field(default=0, ge=0)
    q: str = Field(default="", max_length=200)


class Page[T: Summary](BaseModel):
    """Total counts all matching summaries, before slicing."""

    items: list[T]
    total: int


def _task_summary(raw: bytes) -> TaskSummary:
    return TaskSummary.model_validate_json(raw[:_HEADER_BYTES].partition(b"\n")[0])


def _skill_summary(raw: bytes) -> SkillSummary:
    item = InstalledSkill.model_validate_json(raw)
    catalog = None
    if item.skill.get("catalog") is not None:
        try:
            catalog = SkillCatalog.model_validate(item.skill["catalog"])
        except ValidationError:
            # Older imports accepted arbitrary JSON. Ignore unusable provenance.
            pass
    return SkillSummary(id=item.id, name=item.name, catalog=catalog)


_TASKS = Collection[TaskSummary]("tasks", _HEADER_BYTES, _task_summary, TypeAdapter(list[TaskSummary]))
_SKILLS = Collection[SkillSummary]("skills", _SKILL_BYTES, _skill_summary, TypeAdapter(list[SkillSummary]))


def _workspace(response: Response, user: User = Depends(get_current_user)) -> Iterator[WorkspaceFiles]:
    response.headers["Cache-Control"] = "private, no-store"
    try:
        yield WorkspaceFiles(int(user.id))
    except (*BACKGROUND_INFRA_ERRORS, *COS_SDK_ERRORS, SQLAlchemyError, KeyError) as exc:
        raise HTTPException(status_code=503, detail="Teaching workspace unavailable") from exc


Files = Annotated[WorkspaceFiles, Depends(_workspace, scope="function")]


def _locked(collection: Collection) -> Callable[..., Awaitable[WorkspaceFiles]]:
    # A list can rebuild the same index that two different item writes would update.
    # Keep the transaction open until the synchronous handler finishes its COS operations.
    async def acquire(files: Files, db: AsyncSession = Depends(get_async_db, scope="function")) -> WorkspaceFiles:
        if not files.local:
            key = func.hashtextextended(f"{files.prefix}/{collection.name}", 0)
            await db.scalar(select(func.pg_advisory_xact_lock(key)))
        return files

    return acquire


LockedTasks = Annotated[WorkspaceFiles, Depends(_locked(_TASKS))]
LockedSkills = Annotated[WorkspaceFiles, Depends(_locked(_SKILLS))]


def _encode(data: dict, limit: int, *, sort_keys: bool = False) -> bytes:
    try:
        raw = json.dumps(data, separators=(",", ":"), ensure_ascii=False, allow_nan=False, sort_keys=sort_keys).encode()
    except (ValueError, RecursionError) as exc:
        raise HTTPException(status_code=422, detail="Invalid workspace JSON") from exc
    if len(raw) > limit:
        raise HTTPException(status_code=413, detail="Workspace record too large")
    return raw


def _retry_matches(files: WorkspaceFiles, item_id: str, body: TaskWrite, previous: TaskSummary) -> bool:
    """Read full state only for a potential retry of the immediately preceding save."""
    if previous.version != body.version + 1 or previous.title != body.title:
        return False
    raw = files.read(_TASKS, item_id, _TASK_BYTES + _HEADER_BYTES)
    if raw is None:
        return False
    # Compare JSON independent of object key order without conflating true with 1.
    saved = json.loads(raw.partition(b"\n")[2])
    return _encode(saved, _TASK_BYTES, sort_keys=True) == _encode(body.state, _TASK_BYTES, sort_keys=True)


@router.get("/tasks")
def list_tasks(files: LockedTasks, query: Annotated[PageQuery, Query()]) -> Page[TaskSummary]:
    """Search task titles and return the newest matching revisions first."""
    needle = query.q.strip().casefold()
    items = [item for item in files.summaries(_TASKS) if needle in item.title.casefold()]
    items.sort(key=lambda item: (item.updated_at, item.id), reverse=True)
    return Page[TaskSummary](items=items[query.offset : query.offset + query.limit], total=len(items))


@router.get("/tasks/{item_id}")
def get_task(item_id: ItemId, files: Files) -> TaskDetail:
    """Read metadata and content from the same committed snapshot."""
    raw = files.read(_TASKS, item_id, _TASK_BYTES + _HEADER_BYTES)
    if raw is None:
        raise HTTPException(status_code=404, detail="Task not found")
    header, _, state = raw.partition(b"\n")
    task = TaskDetail(**json.loads(header), state=json.loads(state))
    if task.id != item_id:
        raise OSError("Workspace task identity mismatch")
    return task


@router.put("/tasks/{item_id}")
def save_task(item_id: ItemId, body: TaskWrite, files: LockedTasks) -> TaskSummary:
    """Create at zero, replace the expected revision, or acknowledge an identical retry."""
    state = _encode(body.state, _TASK_BYTES)
    with files.writing(_TASKS):
        previous = files.summary(_TASKS, item_id)
        if body.version != (previous.version if previous else 0):
            if previous and _retry_matches(files, item_id, body, previous):
                return previous
            raise HTTPException(status_code=409, detail="Task version conflict")
        item = TaskSummary(
            id=item_id,
            title=body.title,
            updated_at=datetime.now(UTC).isoformat(timespec="microseconds"),
            version=body.version + 1,
        )
        files.replace(_TASKS, item_id, _encode(item.model_dump(), _HEADER_BYTES - 1) + b"\n" + state)
    return item


@router.delete("/tasks/{item_id}", status_code=204)
def delete_task(item_id: ItemId, version: Annotated[int, Query(ge=1)], files: LockedTasks) -> None:
    """Only delete the exact revision the caller saw."""
    with files.writing(_TASKS):
        previous = files.summary(_TASKS, item_id)
        if previous is None or previous.version != version:
            raise HTTPException(status_code=409, detail="Task version conflict")
        files.replace(_TASKS, item_id, None)


@router.get("/skills")
def list_skills(files: LockedSkills, query: Annotated[PageQuery, Query()]) -> Page[SkillSummary]:
    """Search installed names in deterministic order without returning skill payloads."""
    needle = query.q.strip().casefold()
    items = [item for item in files.summaries(_SKILLS) if needle in item.name.casefold()]
    items.sort(key=lambda item: (item.name.casefold(), item.id))
    return Page[SkillSummary](items=items[query.offset : query.offset + query.limit], total=len(items))


@router.get("/skills/{item_id}")
def get_skill(item_id: ItemId, files: Files) -> InstalledSkill:
    """Load a single installed bundle when selected."""
    raw = files.read(_SKILLS, item_id, _SKILL_BYTES)
    if raw is None:
        raise HTTPException(status_code=404, detail="Skill not found")
    skill = InstalledSkill.model_validate_json(raw)
    if skill.id != item_id:
        raise OSError("Workspace skill identity mismatch")
    return skill


@router.put("/skills/{item_id}")
def install_skill(item_id: ItemId, body: SkillWrite, files: LockedSkills) -> InstalledSkill:
    """Allow identical retries, but never replace an installed bundle."""
    item = InstalledSkill(id=item_id, **body.model_dump())
    raw = _encode(item.model_dump(), _SKILL_BYTES, sort_keys=True)
    with files.writing(_SKILLS):
        existing = files.read(_SKILLS, item_id, _SKILL_BYTES)
        if existing is None:
            files.replace(_SKILLS, item_id, raw)
        elif _encode(json.loads(existing), _SKILL_BYTES, sort_keys=True) != raw:
            raise HTTPException(status_code=409, detail="Skill already installed")
    return item


@router.delete("/skills/{item_id}", status_code=204)
def delete_skill(item_id: ItemId, files: LockedSkills) -> None:
    """Uninstall one bundle from the signed-in account."""
    with files.writing(_SKILLS):
        files.replace(_SKILLS, item_id, None)
