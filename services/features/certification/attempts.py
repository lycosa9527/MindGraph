"""Persist a sequential sitting and build the one-question payload."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.certification import CertAttempt, CertCertificate, CertExam
from models.domain.training_center import (
    DEFAULT_CERTIFICATE_ISSUER,
    DEFAULT_CERTIFICATE_TITLE,
    DEFAULT_SERIAL_PREFIX,
    SETTINGS_ID,
    TrainingCenterSettings,
)
from services.features.certification.bank_seed import LEGACY_EXAM_TITLE, LESSON_EXAM_TITLE, LESSON_SLOT, SEED_EXAM_ID
from services.features.certification.errors import CertError
from services.features.certification.numbers import make_certificate_number
from services.features.certification.sitting import (
    LEASE_SECONDS,
    Action,
    BadChoice,
    Sitting,
    open_view,
    reduce_sitting,
    should_issue,
)
from services.features.training.courses.serialize import localized_text


def aware(value: datetime) -> datetime:
    """Attach UTC when the driver returned a naive timestamp."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


def string_answers(raw: object) -> dict[str, str]:
    """Keep only string choices. Anything else is ignored."""
    if not isinstance(raw, dict):
        return {}
    return {str(key): value for key, value in raw.items() if isinstance(value, str)}


def sitting_from(attempt: CertAttempt) -> Sitting:
    """Copy one row into the pure sitting state."""
    seen_at = aware(attempt.seen_at) if attempt.seen_at is not None else None
    submitted_at = aware(attempt.submitted_at) if attempt.submitted_at is not None else None
    return Sitting(
        cursor=int(attempt.cursor or 0),
        answers=string_answers(attempt.answers),
        paper=list(attempt.paper or []),
        pass_percent=int(attempt.pass_percent),
        expires_at=aware(attempt.expires_at),
        seen_at=seen_at,
        started_at=aware(attempt.started_at),
        status=attempt.status,
        score_percent=attempt.score_percent,
        passed=attempt.passed,
        submitted_at=submitted_at,
    )


def write_sitting(attempt: CertAttempt, state: Sitting) -> None:
    """Write a new answers dict so the JSON column notices the change."""
    attempt.cursor = state.cursor
    attempt.answers = dict(state.answers)
    attempt.seen_at = state.seen_at
    attempt.status = state.status
    if state.status == "open":
        return
    attempt.score_percent = state.score_percent
    attempt.passed = bool(state.passed)
    attempt.submitted_at = state.submitted_at


def exam_title(exam: CertExam, locale: str, paper_size: int | None = LESSON_SLOT.count) -> str:
    """Both tracks share an ID. Use the frozen paper, not today's editable blueprint."""
    title = exam.title
    if exam.id == SEED_EXAM_ID and paper_size is not None and isinstance(title, dict) and title:
        # Older installations may have only one language. Preserve any custom wording.
        if any(title.items() <= seed.items() for seed in (LEGACY_EXAM_TITLE, LESSON_EXAM_TITLE)):
            title = LESSON_EXAM_TITLE if paper_size == LESSON_SLOT.count else LEGACY_EXAM_TITLE
    return localized_text(title, locale)


def question_payload(attempt: CertAttempt, exam: CertExam, locale: str) -> dict[str, Any]:
    """One question, the clock, and the lease. The rest of the paper stays on the server."""
    paper = list(attempt.paper or [])
    cursor = int(attempt.cursor or 0)
    view = open_view(paper, cursor, string_answers(attempt.answers), locale)
    return {
        "kind": "question",
        "attempt_id": attempt.id,
        "exam_id": exam.id,
        "title": exam_title(exam, locale, len(paper)),
        "expires_at": aware(attempt.expires_at).isoformat(),
        "index": cursor + 1,
        "total": len(paper),
        "question": view["question"],
        "selected": view["selected"],
        "lease_seconds": LEASE_SECONDS,
        "review": "withheld",
    }


async def result_body(db: AsyncSession, attempt: CertAttempt) -> dict[str, Any]:
    """The score stays final, but only a still-active credential appears on the result."""
    number = None
    if attempt.passed:
        number = await db.scalar(
            select(CertCertificate.public_number).where(
                CertCertificate.attempt_id == attempt.id, CertCertificate.status == "active"
            )
        )
    return {
        "kind": "result",
        "ended": attempt.status,
        "attempt_id": attempt.id,
        "score_percent": int(attempt.score_percent or 0),
        "passed": bool(attempt.passed),
        "certificate_number": number,
        "review": "withheld",
    }


async def _fresh_number(db: AsyncSession, prefix: str) -> str:
    number = make_certificate_number(prefix)
    while (await db.execute(select(CertCertificate.id).where(CertCertificate.public_number == number))).first():
        number = make_certificate_number(prefix)
    return number


async def _issue_certificate(db: AsyncSession, attempt: CertAttempt, holder_name: str, now: datetime) -> None:
    await db.execute(
        update(CertCertificate)
        .where(
            CertCertificate.user_id == attempt.user_id,
            CertCertificate.exam_id == attempt.exam_id,
            CertCertificate.status == "active",
        )
        .values(status="revoked")
    )
    name = (holder_name or "教师").strip()[:100]
    school = attempt.exam_id == SEED_EXAM_ID
    settings = await db.get(TrainingCenterSettings, SETTINGS_ID) if school else None
    prefix = settings.serial_prefix if settings else DEFAULT_SERIAL_PREFIX
    certificate = CertCertificate(
        id=str(uuid.uuid4()),
        public_number=await _fresh_number(db, prefix),
        user_id=attempt.user_id,
        exam_id=attempt.exam_id,
        attempt_id=attempt.id,
        holder_name=name or "教师",
        issued_at=now,
        status="active",
    )
    if school:
        certificate.certificate_title = settings.certificate_title if settings else DEFAULT_CERTIFICATE_TITLE
        certificate.issuer_name = settings.issuer_name if settings else DEFAULT_CERTIFICATE_ISSUER
        certificate.template_id = settings.template_id if settings else "classic"
    db.add(certificate)


async def _locked(db: AsyncSession, user_id: int, attempt_id: str) -> CertAttempt | None:
    # A resume may already have loaded the row before another request closed it.
    stmt = (
        select(CertAttempt)
        .where(CertAttempt.id == attempt_id, CertAttempt.user_id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def _apply(
    db: AsyncSession,
    attempt: CertAttempt,
    now: datetime,
    action: Action,
    choice_id: str | None,
    holder_name: str,
) -> None:
    before = attempt.status
    try:
        state = reduce_sitting(sitting_from(attempt), now, action, choice_id)
    except BadChoice as exc:
        raise CertError("bad_choice") from exc
    write_sitting(attempt, state)
    if before == "open" and should_issue(state):
        await _issue_certificate(db, attempt, holder_name, now)


async def step_attempt(
    db: AsyncSession,
    user_id: int,
    attempt_id: str,
    holder_name: str,
    locale: str,
    action: Action,
    choice_id: str | None,
) -> dict[str, Any]:
    """Lock the row, apply one sitting step, and return either the question or the result."""
    attempt = await _locked(db, user_id, attempt_id)
    if attempt is None:
        raise CertError("not_found")
    exam = await db.get(CertExam, attempt.exam_id)
    now = datetime.now(UTC)
    await _apply(db, attempt, now, action, choice_id, holder_name)
    await db.commit()
    if attempt.status != "open":
        return await result_body(db, attempt)
    if exam is None:
        raise CertError("not_found")
    return question_payload(attempt, exam, locale)


async def next_attempt(
    db: AsyncSession,
    user_id: int,
    attempt_id: str,
    choice_id: str | None,
    holder_name: str,
    locale: str,
) -> dict[str, Any]:
    """Save the current choice and move forward. The last question closes the paper."""
    return await step_attempt(db, user_id, attempt_id, holder_name, locale, "next", choice_id)


async def beat_attempt(
    db: AsyncSession,
    user_id: int,
    attempt_id: str,
    choice_id: str | None,
    holder_name: str,
    locale: str,
) -> dict[str, Any]:
    """Refresh the lease. A choice is saved when it belongs to the current question."""
    return await step_attempt(db, user_id, attempt_id, holder_name, locale, "touch", choice_id)


async def sweep_open(db: AsyncSession, user_id: int, holder_name: str) -> list[dict[str, Any]]:
    """Close open sittings whose clock or lease has already run out. Still-live rows stay put."""
    now = datetime.now(UTC)
    rows = (
        (
            await db.execute(
                select(CertAttempt)
                .where(CertAttempt.user_id == user_id, CertAttempt.status == "open")
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        )
        .scalars()
        .all()
    )
    closed: list[dict[str, Any]] = []
    for attempt in rows:
        state = reduce_sitting(sitting_from(attempt), now, "check", None)
        if state.status == "open":
            continue
        write_sitting(attempt, state)
        if should_issue(state):
            await _issue_certificate(db, attempt, holder_name, now)
        await db.flush()
        closed.append(await result_body(db, attempt))
    if closed:
        await db.commit()
    return closed
