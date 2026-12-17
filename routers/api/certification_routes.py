"""Teacher certification routes.

Each candidate gets a paper drawn once from the bank. The sitting returns one
question at a time. A pass returns a public number, never which items were correct.
"""

from __future__ import annotations

from typing import Annotated, Any, NoReturn

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, StrictInt

from models.domain.auth import User
from services.features.certification.attempts import beat_attempt, next_attempt
from services.features.certification.errors import CertError
from services.features.certification.repository import (
    add_question,
    library_state,
    list_certificates,
    list_exams,
    retire_question,
    revoke_certificate,
    sample_overlap,
    save_blueprint,
    start_attempt,
    verify_certificate,
)
from utils.auth import get_current_user
from utils.auth.roles import is_expert, is_school_admin, is_superadmin, is_teacher
from utils.db.session_open import system_rls_session


async def _no_store(response: Response) -> None:
    """Do not cache questions, answer keys, or verification results that can be revoked."""
    response.headers["Cache-Control"] = "private, no-store"


router = APIRouter(prefix="/certification", tags=["certification"], dependencies=[Depends(_no_store)])

_STATUS = {
    "not_found": 404,
    "pool_too_small": 409,
    "lesson_bank_unavailable": 503,
    "bad_question": 400,
    "bad_choice": 400,
}


class ChoiceBody(BaseModel):
    """The choice on the current question. Letters are not accepted."""

    choice_id: str | None = None


class QuestionBody(BaseModel):
    """One new bank item. ``correct_index`` is the position in ``choices``."""

    topic: str
    family_key: str
    stem_zh: str
    stem_en: str = ""
    choices: list[dict[str, str]]
    correct_index: StrictInt


class BlueprintBody(BaseModel):
    """The question source and draw size are fixed for the course exam."""

    model_config = ConfigDict(extra="forbid")
    pass_percent: StrictInt
    time_limit_seconds: StrictInt


def _locale(request: Request) -> str:
    raw = request.headers.get("x-language") or "zh"
    return "zh" if raw.lower().startswith("zh") else "en"


def _holder_name(user: User) -> str:
    name = (user.name or "").strip()
    return name or "教师"


def can_sit_certification(user: object) -> bool:
    """Allow teachers, school admins, experts and superadmins to learn and sit exams."""
    return is_teacher(user) or is_school_admin(user) or is_expert(user) or is_superadmin(user)


def require_certification_manager(user: User) -> None:
    """Only superadmins manage the question bank, credentials and certificate settings."""
    if not is_superadmin(user):
        raise HTTPException(status_code=403, detail="forbidden")


def _raise(error: CertError) -> NoReturn:
    raise HTTPException(status_code=_STATUS.get(error.code, 400), detail=error.code) from error


def _require_sitter(user: User) -> None:
    if not can_sit_certification(user):
        raise HTTPException(status_code=403, detail="forbidden")


@router.get("/exams")
async def get_exams(request: Request, current_user: User = Depends(get_current_user)) -> dict[str, Any]:
    """Exam cards and this person's certificates."""
    _require_sitter(current_user)
    async with system_rls_session() as db:
        return await list_exams(db, int(current_user.id), _locale(request), _holder_name(current_user))


@router.post("/exams/{exam_id}/attempts")
async def post_attempt(
    exam_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Start, or resume the paper already drawn for this person."""
    _require_sitter(current_user)
    async with system_rls_session() as db:
        try:
            return await start_attempt(
                db,
                int(current_user.id),
                exam_id,
                _locale(request),
                _holder_name(current_user),
            )
        except CertError as error:
            _raise(error)


def _choice(raw: str | None) -> str | None:
    if raw is None:
        return None
    text = raw.strip()
    if not text:
        return None
    return text


@router.post("/attempts/{attempt_id}/next")
async def post_next(
    attempt_id: str,
    body: ChoiceBody,
    request: Request,
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Save this question and move forward. There is no way to move back."""
    _require_sitter(current_user)
    async with system_rls_session() as db:
        try:
            return await next_attempt(
                db,
                int(current_user.id),
                attempt_id,
                _choice(body.choice_id),
                _holder_name(current_user),
                _locale(request),
            )
        except CertError as error:
            _raise(error)


@router.post("/attempts/{attempt_id}/heartbeat")
async def post_heartbeat(
    attempt_id: str,
    body: ChoiceBody,
    request: Request,
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Prove the browser is still on this question. A missed lease fails the attempt."""
    _require_sitter(current_user)
    async with system_rls_session() as db:
        try:
            return await beat_attempt(
                db,
                int(current_user.id),
                attempt_id,
                _choice(body.choice_id),
                _holder_name(current_user),
                _locale(request),
            )
        except CertError as error:
            _raise(error)


@router.get("/verify/{number}")
async def get_verify(number: str, request: Request) -> dict[str, Any]:
    """Public check. No session, no score."""
    async with system_rls_session() as db:
        try:
            return await verify_certificate(db, number, _locale(request))
        except CertError as error:
            _raise(error)


@router.get("/library")
async def get_library(request: Request, current_user: User = Depends(get_current_user)) -> dict[str, Any]:
    """Question bank and the current blueprint, including the answer key."""
    require_certification_manager(current_user)
    async with system_rls_session() as db:
        return await library_state(db, _locale(request))


@router.post("/library/questions")
async def post_question(
    body: QuestionBody,
    current_user: User = Depends(get_current_user),
) -> dict[str, str]:
    """Add one item. Shuffle-unsafe wording is rejected."""
    require_certification_manager(current_user)
    async with system_rls_session() as db:
        try:
            question_id = await add_question(db, body.model_dump())
        except CertError as error:
            _raise(error)
    return {"id": question_id}


@router.post("/library/questions/{question_id}/retire")
async def post_retire(question_id: str, current_user: User = Depends(get_current_user)) -> dict[str, bool]:
    """Retire one item. Papers already drawn keep their copy."""
    require_certification_manager(current_user)
    async with system_rls_session() as db:
        try:
            await retire_question(db, question_id)
        except CertError as error:
            _raise(error)
    return {"ok": True}


@router.put("/library/blueprint")
async def put_blueprint(body: BlueprintBody, current_user: User = Depends(get_current_user)) -> dict[str, bool]:
    """Save the time limit and pass mark for future sittings."""
    require_certification_manager(current_user)
    async with system_rls_session() as db:
        try:
            await save_blueprint(db, body.model_dump())
        except CertError as error:
            _raise(error)
    return {"ok": True}


@router.get("/library/overlap")
async def get_overlap(current_user: User = Depends(get_current_user)) -> dict[str, int]:
    """Worst shared-item count across a sample of papers. The papers themselves stay hidden."""
    require_certification_manager(current_user)
    async with system_rls_session() as db:
        try:
            return await sample_overlap(db)
        except CertError as error:
            _raise(error)


@router.get("/certificates")
async def get_certificates(
    request: Request,
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    q: Annotated[str, Query(max_length=100, pattern=r"^[^\x00]*$")] = "",
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Search issued and revoked credentials by public number or holder name."""
    require_certification_manager(current_user)
    async with system_rls_session() as db:
        return await list_certificates(db, _locale(request), offset=offset, limit=limit, q=q)


@router.post("/certificates/{number}/revoke")
async def post_revoke(number: str, current_user: User = Depends(get_current_user)) -> dict[str, bool]:
    """Revoke a number. The public page still resolves it."""
    require_certification_manager(current_user)
    async with system_rls_session() as db:
        try:
            await revoke_certificate(db, number)
        except CertError as error:
            _raise(error)
    return {"ok": True}
