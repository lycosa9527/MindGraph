"""Course Builder video library and the required-tutorial gate."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from models.domain.auth import User
from services.features.training.tutorial_gate import (
    complete_required_course,
    required_course_payload,
)
from services.features.training.vod_library import (
    TrainingVodError,
    create_author_folder,
    delete_author_folder,
    delete_author_media,
    list_author_library,
    play_for_training,
    register_author_media,
    rename_author_folder,
    rename_author_media,
    sign_author_upload,
)
from services.features.vod.catalog import serialize_media
from services.features.vod.folders import serialize_folder
from utils.auth import get_current_user
from utils.db.session_open import system_rls_session

router = APIRouter()


def _locale(user: User) -> str:
    return str(getattr(user, "preferred_language", None) or "zh")


def _vod_error(exc: TrainingVodError) -> HTTPException:
    return HTTPException(status_code=exc.http_status, detail=exc.code)


class TrainingFolderBody(BaseModel):
    """Name for a new library folder."""

    name: str = Field(..., min_length=1, max_length=80)


class TrainingTitleBody(BaseModel):
    """New title for a library video."""

    title: str = Field(..., min_length=1, max_length=200)


class TrainingUploadSignBody(BaseModel):
    """Folder the upload should land in. Empty means unfiled."""

    folder_id: Optional[str] = None


class TrainingRegisterBody(BaseModel):
    """Finished client upload to store in the library."""

    file_id: str = Field(..., min_length=1, max_length=64)
    title: str = Field(..., min_length=1, max_length=200)
    folder_id: Optional[str] = None
    source_context: str = Field(default="", max_length=256)


@router.post("/vod/folders")
async def training_vod_folder(
    body: TrainingFolderBody,
    current_user: User = Depends(get_current_user),
) -> dict:
    """Add a folder in the author's school."""
    async with system_rls_session() as db:
        try:
            row = await create_author_folder(db, current_user, body.name)
            payload = serialize_folder(row)
            await db.commit()
        except TrainingVodError as exc:
            raise _vod_error(exc) from exc
    return payload


@router.patch("/vod/folders/{folder_id}")
async def training_vod_rename_folder(
    folder_id: str,
    body: TrainingFolderBody,
    current_user: User = Depends(get_current_user),
) -> dict:
    """Rename a folder in the author's library."""
    async with system_rls_session() as db:
        try:
            row = await rename_author_folder(db, current_user, folder_id, body.name)
            payload = serialize_folder(row)
            await db.commit()
        except TrainingVodError as exc:
            raise _vod_error(exc) from exc
    return payload


@router.delete("/vod/folders/{folder_id}")
async def training_vod_delete_folder(
    folder_id: str,
    current_user: User = Depends(get_current_user),
) -> dict:
    """Delete a folder. Videos inside it become unfiled."""
    async with system_rls_session() as db:
        try:
            await delete_author_folder(db, current_user, folder_id)
            await db.commit()
        except TrainingVodError as exc:
            raise _vod_error(exc) from exc
    return {"ok": True, "id": folder_id}


@router.patch("/vod/media/{media_id}")
async def training_vod_rename_media(
    media_id: str,
    body: TrainingTitleBody,
    current_user: User = Depends(get_current_user),
) -> dict:
    """Rename a video in the author's library."""
    async with system_rls_session() as db:
        try:
            row = await rename_author_media(db, current_user, media_id, body.title)
            payload = serialize_media(row)
            await db.commit()
        except TrainingVodError as exc:
            raise _vod_error(exc) from exc
    return payload


@router.delete("/vod/media/{media_id}")
async def training_vod_delete_media(
    media_id: str,
    current_user: User = Depends(get_current_user),
) -> dict:
    """Remove a video from the library."""
    async with system_rls_session() as db:
        try:
            await delete_author_media(db, current_user, media_id)
            await db.commit()
        except TrainingVodError as exc:
            raise _vod_error(exc) from exc
    return {"ok": True, "id": media_id}


@router.post("/vod/uploads/sign")
async def training_vod_sign(
    body: TrainingUploadSignBody,
    current_user: User = Depends(get_current_user),
) -> dict:
    """One-time signature so the browser can upload into the open folder."""
    async with system_rls_session() as db:
        try:
            return await sign_author_upload(db, current_user, body.folder_id)
        except TrainingVodError as exc:
            raise _vod_error(exc) from exc


@router.post("/vod/media")
async def training_vod_media(
    body: TrainingRegisterBody,
    current_user: User = Depends(get_current_user),
) -> dict:
    """Store a video after the browser finishes uploading it."""
    async with system_rls_session() as db:
        try:
            row = await register_author_media(
                db,
                current_user,
                body.file_id,
                body.title,
                body.folder_id,
                body.source_context,
            )
            payload = serialize_media(row)
            await db.commit()
        except TrainingVodError as exc:
            raise _vod_error(exc) from exc
    return payload


@router.get("/vod/library")
async def training_vod_library(current_user: User = Depends(get_current_user)) -> dict:
    """Folders and ready videos a course author can place on a step."""
    async with system_rls_session() as db:
        try:
            return await list_author_library(db, current_user)
        except TrainingVodError as exc:
            raise _vod_error(exc) from exc


@router.get("/vod/play/{media_id}")
async def training_vod_play(
    media_id: str,
    current_user: User = Depends(get_current_user),
) -> dict:
    """TCPlayer token for an author, or a video placed on a published course."""
    async with system_rls_session() as db:
        try:
            return await play_for_training(db, current_user, media_id)
        except TrainingVodError as exc:
            raise _vod_error(exc) from exc


@router.get("/required")
async def training_required_course(current_user: User = Depends(get_current_user)) -> dict:
    """The published mandatory course this user still has to finish."""
    async with system_rls_session() as db:
        course = await required_course_payload(db, int(current_user.id), _locale(current_user))
        return {"course": course}


@router.post("/courses/{course_id}/complete")
async def training_complete_course(
    course_id: str,
    current_user: User = Depends(get_current_user),
) -> dict:
    """Mark a required course finished for the current user."""
    async with system_rls_session() as db:
        try:
            await complete_required_course(db, int(current_user.id), course_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="not_required") from exc
        await db.commit()
    return {"ok": True}
