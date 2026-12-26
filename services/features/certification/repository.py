"""Database reads and writes for the teacher certificate."""

from __future__ import annotations

import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import Integer, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.certification import CertAttempt, CertCertificate, CertExam, CertQuestion
from services.features.certification.attempts import aware, exam_title, question_payload, step_attempt, sweep_open
from services.features.certification.bank_seed import LESSON_SLOT, SEED_EXAM_ID, seed_exam, seed_questions
from services.features.certification.draw import PoolTooSmall, draw_paper, max_pairwise_shared
from services.features.certification.errors import CertError
from services.features.certification.lesson_exam import lesson_exam_card, load_lesson_bank
from services.features.certification.numbers import parse_certificate_number
from services.features.certification.paper import freeze_paper
from services.features.certification.validate import clean_blueprint, clean_question
from services.features.training.courses.serialize import localized_text
from utils.db.session_open import release_open_transaction

_SAMPLE_DRAWS = 12

# Select just the historical question count, never the frozen papers or answer keys.
_CERTIFICATE_ROWS = (
    select(CertCertificate, CertExam, func.jsonb_array_length(CertAttempt.paper, type_=Integer))
    .join_from(CertCertificate, CertExam, CertExam.id == CertCertificate.exam_id)
    .outerjoin(CertAttempt, CertAttempt.id == CertCertificate.attempt_id)
)


async def ensure_seed(db: AsyncSession) -> None:
    """Insert the starter bank and exam once. Later edits are left alone."""
    await db.execute(pg_insert(CertQuestion).values(seed_questions()).on_conflict_do_nothing(index_elements=["id"]))
    await db.execute(pg_insert(CertExam).values(seed_exam()).on_conflict_do_nothing(index_elements=["id"]))
    await db.commit()


async def _managed_exam(db: AsyncSession) -> CertExam:
    """Library, blueprint and sample draws all target the teacher track."""
    await ensure_seed(db)
    return (await db.execute(select(CertExam).where(CertExam.id == SEED_EXAM_ID))).scalar_one()


async def _exam_paper(db: AsyncSession) -> list[dict[str, Any]]:
    """New MindSchool papers always draw from ZGQ, regardless of historical local slots."""
    await release_open_transaction(db)
    items, by_id = await load_lesson_bank()
    try:
        drawn = draw_paper(items, [LESSON_SLOT], secrets.SystemRandom())
    except PoolTooSmall as exc:
        raise CertError("pool_too_small") from exc
    return freeze_paper(by_id, drawn)


async def list_exams(db: AsyncSession, user_id: int, locale: str, holder_name: str) -> dict[str, Any]:
    """Offer the MindSchool exam, retaining earlier open sittings and all issued records."""
    await ensure_seed(db)
    closed = await sweep_open(db, user_id, holder_name)
    open_rows = (
        (await db.execute(select(CertAttempt).where(CertAttempt.user_id == user_id, CertAttempt.status == "open")))
        .scalars()
        .all()
    )
    open_by_exam = {row.exam_id: row for row in open_rows}
    exams = select(CertExam).where(CertExam.status == "published", CertExam.id.in_([SEED_EXAM_ID, *open_by_exam]))
    cards = []
    for exam in await db.scalars(exams):
        current = open_by_exam.get(exam.id)
        if current is not None:
            # Resume the frozen paper immediately, even during a COS outage.
            details = {
                "question_count": len(current.paper),
                "pass_percent": current.pass_percent,
                "time_limit_seconds": int((aware(current.expires_at) - aware(current.started_at)).total_seconds()),
                "ready": True,
            }
        else:
            await release_open_transaction(db)
            details = await lesson_exam_card()
        cards.append(
            {
                "id": exam.id,
                "title": exam_title(exam, locale, details["question_count"]),
                "pass_percent": exam.pass_percent,
                "time_limit_seconds": exam.time_limit_seconds,
                **details,
                "open_attempt_id": current.id if current else None,
            }
        )
    certs = await db.execute(
        _CERTIFICATE_ROWS.where(CertCertificate.user_id == user_id).order_by(
            CertCertificate.issued_at.desc(), CertCertificate.public_number.desc()
        )
    )
    return {
        "exams": cards,
        "closed": closed,
        "certificates": [
            {
                "number": cert.public_number,
                "title": exam_title(exam, locale, size),
                "issued_at": aware(cert.issued_at).isoformat(),
                "status": cert.status,
            }
            for cert, exam, size in certs
        ],
    }


async def _open_attempt(db: AsyncSession, user_id: int, exam_id: str) -> CertAttempt | None:
    return (
        await db.execute(
            select(CertAttempt).where(
                CertAttempt.user_id == user_id,
                CertAttempt.exam_id == exam_id,
                CertAttempt.status == "open",
            )
        )
    ).scalar_one_or_none()


async def start_attempt(
    db: AsyncSession,
    user_id: int,
    exam_id: str,
    locale: str,
    holder_name: str,
) -> dict[str, Any]:
    """Draw a paper once, or resume the current question. A refresh does not redraw."""
    await ensure_seed(db)
    exam = await db.get(CertExam, exam_id)
    if exam is None or exam.status != "published":
        raise CertError("not_found")
    existing = await _open_attempt(db, user_id, exam_id)
    if existing is not None:
        return await step_attempt(db, user_id, existing.id, holder_name, locale, "touch", None)
    if exam_id != SEED_EXAM_ID:
        raise CertError("not_found")
    paper = await _exam_paper(db)
    # A cold COS read must not consume the learner's time or their heartbeat lease.
    now = datetime.now(UTC)
    attempt = CertAttempt(
        id=str(uuid.uuid4()),
        exam_id=exam.id,
        user_id=user_id,
        status="open",
        started_at=now,
        expires_at=now + timedelta(seconds=int(exam.time_limit_seconds)),
        pass_percent=int(exam.pass_percent),
        paper=paper,
        answers={},
        cursor=0,
        seen_at=now,
    )
    db.add(attempt)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        existing = await _open_attempt(db, user_id, exam_id)
        if existing is None:
            raise
        return await step_attempt(db, user_id, existing.id, holder_name, locale, "touch", None)
    await db.refresh(attempt)
    return question_payload(attempt, exam, locale)


def _certificate_payload(cert: CertCertificate, title: str) -> dict[str, str]:
    payload = {
        "number": cert.public_number,
        "holder_name": cert.holder_name,
        "title": title,
        "issued_at": aware(cert.issued_at).isoformat(),
        "status": cert.status,
    }
    if cert.certificate_title and cert.issuer_name:
        payload.update(certificate_title=cert.certificate_title, issuer_name=cert.issuer_name)
    return payload


async def list_certificates(db: AsyncSession, locale: str, *, offset: int, limit: int, q: str) -> dict[str, Any]:
    """Page through all credentials, matching literal substrings rather than SQL patterns."""
    count = select(func.count()).select_from(CertCertificate)
    page = _CERTIFICATE_ROWS
    term = q.strip()
    if term:
        matches = or_(
            CertCertificate.public_number.icontains(term, autoescape=True),
            CertCertificate.holder_name.icontains(term, autoescape=True),
        )
        count = count.where(matches)
        page = page.where(matches)
    total = await db.scalar(count)
    page = page.order_by(CertCertificate.issued_at.desc(), CertCertificate.public_number.desc())
    rows = await db.execute(page.offset(offset).limit(limit))
    return {
        "items": [_certificate_payload(cert, exam_title(exam, locale, size)) for cert, exam, size in rows],
        "total": total,
    }


async def _certificate_by_number(db: AsyncSession, raw_number: str) -> tuple[CertCertificate, CertExam, int | None]:
    number = parse_certificate_number(raw_number)
    if number is None:
        raise CertError("not_found")
    row = (await db.execute(_CERTIFICATE_ROWS.where(CertCertificate.public_number == number))).one_or_none()
    if row is None:
        raise CertError("not_found")
    cert, exam, size = row
    return cert, exam, size


async def verify_certificate(db: AsyncSession, raw_number: str, locale: str) -> dict[str, Any]:
    """Public lookup. Score and school stay off this payload."""
    cert, exam, size = await _certificate_by_number(db, raw_number)
    return _certificate_payload(cert, exam_title(exam, locale, size))


async def library_state(db: AsyncSession, locale: str) -> dict[str, Any]:
    """Superadmin view, including which choice is correct."""
    exam = await _managed_exam(db)
    questions = (await db.scalars(select(CertQuestion).order_by(CertQuestion.created_at, CertQuestion.id))).all()
    await release_open_transaction(db)
    details = await lesson_exam_card(validate_bank=True)
    return {
        "exam": {
            "id": exam.id,
            "title": exam_title(exam, locale),
            "pass_percent": exam.pass_percent,
            "time_limit_seconds": exam.time_limit_seconds,
            **details,
        },
        "questions": [
            {
                "id": row.id,
                "topic": row.topic,
                "family_key": row.family_key,
                "stem_zh": localized_text(row.stem, "zh"),
                "stem_en": localized_text(row.stem, "en"),
                "choices": row.choices,
                "correct_choice_id": row.correct_choice_id,
                "status": row.status,
            }
            for row in questions
        ],
    }


async def add_question(db: AsyncSession, raw: dict[str, Any]) -> str:
    """Add one bank item. Positional wording such as "all of the above" is refused."""
    cleaned = clean_question(raw)
    if cleaned is None:
        raise CertError("bad_question")
    question_id = str(uuid.uuid4())
    db.add(
        CertQuestion(
            id=question_id,
            topic=cleaned["topic"],
            family_key=cleaned["family_key"],
            stem=cleaned["stem"],
            choices=cleaned["choices"],
            correct_choice_id=cleaned["correct_choice_id"],
            status="active",
            created_at=datetime.now(UTC),
        )
    )
    await db.commit()
    return question_id


async def retire_question(db: AsyncSession, question_id: str) -> None:
    """Stop offering an item. Open papers that already drew it stay as stored."""
    row = await db.get(CertQuestion, question_id)
    if row is None:
        raise CertError("not_found")
    row.status = "retired"
    await db.commit()


async def save_blueprint(db: AsyncSession, raw: dict[str, Any]) -> None:
    """Administrators control the pass mark and timer, not the lesson draw size."""
    cleaned = clean_blueprint(raw)
    if cleaned is None:
        raise CertError("bad_question")
    exam = await _managed_exam(db)
    exam.pass_percent = cleaned["pass_percent"]
    exam.time_limit_seconds = cleaned["time_limit_seconds"]
    exam.slots = seed_exam()["slots"]
    exam.updated_at = datetime.now(UTC)
    await db.commit()


async def sample_overlap(db: AsyncSession) -> dict[str, int]:
    """How many items two random papers share, across a small sample. Not the papers."""
    await release_open_transaction(db)
    items, _by_id = await load_lesson_bank()
    papers: list[list[str]] = []
    try:
        for _index in range(_SAMPLE_DRAWS):
            drawn = draw_paper(items, [LESSON_SLOT], secrets.SystemRandom())
            papers.append([slot.question_id for slot in drawn])
    except PoolTooSmall as exc:
        raise CertError("pool_too_small") from exc
    return {
        "draws": len(papers),
        "paper_size": len(papers[0]) if papers else 0,
        "max_shared": max_pairwise_shared(papers),
    }


async def revoke_certificate(db: AsyncSession, raw_number: str) -> None:
    """Mark a number revoked. The public page keeps showing it as revoked."""
    cert, _, _ = await _certificate_by_number(db, raw_number)
    cert.status = "revoked"
    await db.commit()
