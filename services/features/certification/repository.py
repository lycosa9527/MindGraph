"""Database reads and writes for the teacher certificate."""

from __future__ import annotations

import random
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.certification import CertAttempt, CertCertificate, CertExam, CertQuestion
from services.features.certification.attempts import question_payload, step_attempt, sweep_open
from services.features.certification.bank_seed import seed_exam, seed_questions
from services.features.certification.draw import (
    BankItem,
    PoolTooSmall,
    SlotSpec,
    blueprint_block,
    draw_paper,
    max_pairwise_shared,
)
from services.features.certification.errors import CertError
from services.features.certification.numbers import parse_certificate_number
from services.features.certification.paper import freeze_paper
from services.features.certification.validate import clean_blueprint, clean_question
from services.features.training.courses.serialize import localized_text

_SAMPLE_DRAWS = 12


def _slots(raw: object) -> list[SlotSpec]:
    if not isinstance(raw, list):
        return []
    specs: list[SlotSpec] = []
    for item in raw:
        if isinstance(item, dict) and item.get("topic") in {"theory", "platform"}:
            specs.append(SlotSpec(topic=str(item["topic"]), count=int(item["count"])))
    return specs


def _aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


async def ensure_seed(db: AsyncSession) -> None:
    """Insert the starter bank and exam once. Later edits are left alone."""
    for row in seed_questions():
        stmt = (
            pg_insert(CertQuestion)
            .values(
                id=row["id"],
                topic=row["topic"],
                family_key=row["family_key"],
                stem=row["stem"],
                choices=row["choices"],
                correct_choice_id=row["correct_choice_id"],
                status="active",
                created_at=datetime.now(UTC),
            )
            .on_conflict_do_nothing(index_elements=["id"])
        )
        await db.execute(stmt)
    exam = seed_exam()
    stmt = (
        pg_insert(CertExam)
        .values(
            id=exam["id"],
            title=exam["title"],
            status="published",
            pass_percent=exam["pass_percent"],
            time_limit_seconds=exam["time_limit_seconds"],
            slots=exam["slots"],
            updated_at=datetime.now(UTC),
        )
        .on_conflict_do_nothing(index_elements=["id"])
    )
    await db.execute(stmt)
    await db.commit()


async def _active_bank(db: AsyncSession) -> tuple[list[BankItem], dict[str, dict[str, Any]]]:
    rows = (await db.execute(select(CertQuestion).where(CertQuestion.status == "active"))).scalars().all()
    items: list[BankItem] = []
    by_id: dict[str, dict[str, Any]] = {}
    for row in rows:
        choices = list(row.choices or [])
        items.append(
            BankItem(
                question_id=row.id,
                topic=row.topic,
                family_key=row.family_key,
                choice_ids=tuple(str(choice["id"]) for choice in choices),
            )
        )
        by_id[row.id] = {
            "stem": row.stem,
            "choices": choices,
            "correct_choice_id": row.correct_choice_id,
        }
    return items, by_id


async def list_exams(db: AsyncSession, user_id: int, locale: str, holder_name: str) -> dict[str, Any]:
    """Published exams plus this person's certificates. No question text."""
    await ensure_seed(db)
    closed = await sweep_open(db, user_id, holder_name)
    exams = (await db.execute(select(CertExam).where(CertExam.status == "published"))).scalars().all()
    items, _by_id = await _active_bank(db)
    open_rows = (
        (await db.execute(select(CertAttempt).where(CertAttempt.user_id == user_id, CertAttempt.status == "open")))
        .scalars()
        .all()
    )
    open_by_exam = {row.exam_id: row.id for row in open_rows}
    cards = []
    for exam in exams:
        slots = _slots(exam.slots)
        cards.append(
            {
                "id": exam.id,
                "title": localized_text(exam.title, locale),
                "pass_percent": exam.pass_percent,
                "time_limit_seconds": exam.time_limit_seconds,
                "question_count": sum(slot.count for slot in slots),
                "ready": blueprint_block(items, slots) is None,
                "open_attempt_id": open_by_exam.get(exam.id),
            }
        )
    certs = (
        (
            await db.execute(
                select(CertCertificate)
                .where(CertCertificate.user_id == user_id)
                .order_by(CertCertificate.issued_at.desc())
            )
        )
        .scalars()
        .all()
    )
    exam_titles = {exam.id: localized_text(exam.title, locale) for exam in exams}
    return {
        "exams": cards,
        "closed": closed,
        "certificates": [
            {
                "number": cert.public_number,
                "title": exam_titles.get(cert.exam_id, ""),
                "issued_at": _aware(cert.issued_at).isoformat(),
                "status": cert.status,
            }
            for cert in certs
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
    now = datetime.now(UTC)
    existing = await _open_attempt(db, user_id, exam_id)
    if existing is not None:
        return await step_attempt(db, user_id, existing.id, holder_name, locale, "touch", None)
    items, by_id = await _active_bank(db)
    slots = _slots(exam.slots)
    rng = random.Random(secrets.randbits(64))
    try:
        drawn = draw_paper(items, slots, rng)
    except PoolTooSmall as exc:
        raise CertError("pool_too_small") from exc
    attempt = CertAttempt(
        id=str(uuid.uuid4()),
        exam_id=exam.id,
        user_id=user_id,
        status="open",
        started_at=now,
        expires_at=now + timedelta(seconds=int(exam.time_limit_seconds)),
        pass_percent=int(exam.pass_percent),
        paper=freeze_paper(by_id, drawn),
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


async def verify_certificate(db: AsyncSession, raw_number: str, locale: str) -> dict[str, Any]:
    """Public lookup. Score and school stay off this payload."""
    number = parse_certificate_number(raw_number)
    if number is None:
        raise CertError("not_found")
    cert = (
        await db.execute(select(CertCertificate).where(CertCertificate.public_number == number))
    ).scalar_one_or_none()
    if cert is None:
        raise CertError("not_found")
    exam = await db.get(CertExam, cert.exam_id)
    title = localized_text(exam.title, locale) if exam is not None else ""
    return {
        "number": cert.public_number,
        "holder_name": cert.holder_name,
        "title": title,
        "issued_at": _aware(cert.issued_at).isoformat(),
        "status": cert.status,
    }


async def library_state(db: AsyncSession, locale: str) -> dict[str, Any]:
    """Author view, including which choice is correct."""
    await ensure_seed(db)
    exam = (await db.execute(select(CertExam).limit(1))).scalar_one()
    questions = (await db.execute(select(CertQuestion).order_by(CertQuestion.created_at))).scalars().all()
    items, _by_id = await _active_bank(db)
    slots = _slots(exam.slots)
    return {
        "exam": {
            "id": exam.id,
            "title": localized_text(exam.title, locale),
            "pass_percent": exam.pass_percent,
            "time_limit_seconds": exam.time_limit_seconds,
            "theory_count": next((slot.count for slot in slots if slot.topic == "theory"), 0),
            "platform_count": next((slot.count for slot in slots if slot.topic == "platform"), 0),
            "ready": blueprint_block(items, slots) is None,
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
    """Replace the draw counts. Refused when the bank cannot feed the new draw."""
    await ensure_seed(db)
    cleaned = clean_blueprint(raw)
    if cleaned is None:
        raise CertError("bad_question")
    exam = (await db.execute(select(CertExam).limit(1))).scalar_one()
    items, _by_id = await _active_bank(db)
    slots = _slots(cleaned["slots"])
    if blueprint_block(items, slots) is not None:
        raise CertError("pool_too_small")
    exam.pass_percent = cleaned["pass_percent"]
    exam.time_limit_seconds = cleaned["time_limit_seconds"]
    exam.slots = cleaned["slots"]
    exam.updated_at = datetime.now(UTC)
    await db.commit()


async def sample_overlap(db: AsyncSession) -> dict[str, int]:
    """How many items two random papers share, across a small sample. Not the papers."""
    await ensure_seed(db)
    exam = (await db.execute(select(CertExam).limit(1))).scalar_one()
    items, _by_id = await _active_bank(db)
    slots = _slots(exam.slots)
    papers: list[list[str]] = []
    try:
        for _index in range(_SAMPLE_DRAWS):
            drawn = draw_paper(items, slots, random.Random(secrets.randbits(64)))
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
    number = parse_certificate_number(raw_number)
    if number is None:
        raise CertError("not_found")
    cert = (
        await db.execute(select(CertCertificate).where(CertCertificate.public_number == number))
    ).scalar_one_or_none()
    if cert is None:
        raise CertError("not_found")
    cert.status = "revoked"
    await db.commit()
