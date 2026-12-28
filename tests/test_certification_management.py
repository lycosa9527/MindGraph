"""Offline HTTP and persistence contracts for certification, courses and completion."""

import json
from collections.abc import AsyncIterator
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, Mock

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import Base, User
from models.domain.certification import CertAttempt, CertCertificate, CertExam
from models.domain.training_center import TrainingCenterCourse, TrainingCenterLesson, TrainingCenterWatch
from routers.api import certification_routes as cert
from routers.api import training_center_routes as center
from services.features.certification import lesson_exam
from services.features.certification.bank_seed import LEGACY_EXAM_TITLE, LESSON_EXAM_TITLE, SEED_EXAM_ID
from services.features.training_center import shared_catalog, store
from services.features.training_center.course_storage import lesson_key
from services.features.training_center.quiz_bank import QuizBank
from services.features.training_center.zgq_outline import COURSE_ID, SECTIONS
from tests.training_center_quiz_support import quiz_bank

_DESIGN = {
    "certificate_title": "Completion",
    "issuer_name": "Institute",
    "template_id": "jade",
    "serial_prefix": "MS-26",
}
_SETTINGS = {**_DESIGN, "watch_percent": 85}
_BLUEPRINT = {"pass_percent": 75, "time_limit_seconds": 600}
_QUESTION = {
    "topic": "theory",
    "family_key": "added",
    "stem_zh": "选择一种图",
    "stem_en": "Choose a map",
    "choices": [{"zh": "气泡图", "en": "Bubble"}, {"zh": "树形图", "en": "Tree"}],
    "correct_index": 1,
}
_NUMBER = "MG-T-0000-00000"
_ISSUED = datetime(2026, 12, 1, 16, tzinfo=UTC)


def _lesson_bank(lesson_id: str, key: str, duration: int) -> QuizBank:
    section = next(item for item in SECTIONS if item.lesson_id == lesson_id)
    assert (key, duration) == (section.object_key, section.duration_ms)
    bank = quiz_bank(lesson_id)
    questions = tuple(q.model_copy(update={"stem": f"{lesson_id}: {q.stem}"}) for q in bank.questions)
    return bank.model_copy(update={"questions": questions})


@pytest_asyncio.fixture(name="db")
async def _database(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[AsyncSession]:
    """Use the ORM and a private SQLite database without a network catalog or Postgres."""
    monkeypatch.setattr(store, "ensure_shared_catalog", AsyncMock())
    lessons = [
        {"id": item.lesson_id, "object_key": item.object_key, "duration_ms": item.duration_ms} for item in SECTIONS
    ]
    catalog = {"courses": [{"id": COURSE_ID, "lessons": lessons}]}
    monkeypatch.setattr(lesson_exam, "load_shared_catalog", Mock(return_value=catalog))
    monkeypatch.setattr(lesson_exam, "load_quiz", _lesson_bank)
    monkeypatch.setattr(lesson_exam, "monotonic", lambda: -300)
    engine = create_engine("sqlite://")
    monkeypatch.setattr(engine.dialect.type_compiler_instance, "visit_JSONB", Mock(return_value="JSON"), raising=False)
    with engine.begin() as connection:
        driver = connection.connection.driver_connection
        assert driver is not None
        driver.create_function("set_config", 3, lambda _key, value, _local: value)
        driver.create_function("jsonb_array_length", 1, lambda raw: len(json.loads(raw)) if raw else None)
        tables = [
            table for name, table in Base.metadata.tables.items() if name.startswith(("cert_", "training_center_"))
        ]
        Base.metadata.create_all(connection, tables=tables)
    async with AsyncSession(expire_on_commit=False) as session:
        session.sync_session.bind = engine
        yield session
    engine.dispose()


@pytest.fixture(name="actor")
def _actor() -> User:
    """Default to an administrator; individual tests switch the same request identity."""
    return User(id=23, role="superadmin", name="Teacher")


@pytest_asyncio.fixture(name="api")
async def _api(db: AsyncSession, actor: User, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[AsyncClient]:
    """Mount only these two routers. Do not connect to the application, Redis or COS."""
    app = FastAPI()
    app.include_router(cert.router, prefix="/api")
    app.include_router(center.router, prefix="/api/certification/courses")
    monkeypatch.setattr(cert, "system_rls_session", lambda: nullcontext(db))
    monkeypatch.setattr(center, "system_rls_session", lambda: nullcontext(db))
    app.dependency_overrides[cert.get_current_user] = lambda: actor
    monkeypatch.setattr(center, "check_endpoint_rate_limit", AsyncMock())
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test/api/certification/") as client:
        yield client


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "role",
    [
        "expert",
        "teacher",
        "school_admin",
        "manager",
        "user",
        "platform_bd",
        "student",
        "personal_trial",
        "personal_paid",
    ],
)
async def test_management_denied(api: AsyncClient, actor: User, role: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Every management action must refuse a non-superadmin before opening a system session."""
    actor.role = role
    for routes in (cert, center):
        monkeypatch.setattr(routes, "system_rls_session", Mock(side_effect=AssertionError("unexpected DB access")))
    for method, path, body in (
        ("GET", "library", None),
        ("GET", "library/overlap", None),
        ("POST", "library/questions", _QUESTION),
        ("POST", "library/questions/question/retire", None),
        ("PUT", "library/blueprint", _BLUEPRINT),
        ("GET", "certificates", None),
        ("POST", f"certificates/{_NUMBER}/revoke", None),
        ("GET", "courses/settings", None),
        ("PUT", "courses/settings", _SETTINGS),
        ("POST", "courses/certificate/preview", _DESIGN),
    ):
        response = await api.request(method, path, json=body)
        assert response.status_code == 403, (method, path, response.text)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("role", "learner", "author"),
    [
        ("superadmin", True, True),
        ("admin", True, True),
        ("expert", True, True),
        ("school_admin", True, False),
        ("manager", True, False),
        ("teacher", True, False),
        ("user", True, False),
        ("student", False, False),
        ("platform_bd", False, False),
        ("personal_trial", False, False),
        ("personal_paid", False, False),
    ],
)
async def test_program_and_learner_access(
    api: AsyncClient, actor: User, role: str, learner: bool, author: bool
) -> None:
    """Course authors retain draft access, but even their program excludes certificate settings."""
    actor.role = role
    created = await api.post("courses", json={"title": "Draft"})
    assert created.status_code == (200 if author else 403)
    expected = 200 if learner else 403
    program = await api.get("courses/program")
    assert program.status_code == expected
    assert (await api.get("exams")).status_code == expected
    assert (await api.get("courses/certificate")).status_code == expected
    assert (await api.get("courses/certificate.pdf")).status_code == (409 if learner else 403)
    assert (await api.post(f"exams/{SEED_EXAM_ID}/attempts")).status_code == expected
    if learner:
        body = program.json()
        assert set(body) == {"author", "watch_percent", "courses"}
        assert body["author"] is author and body["watch_percent"] == 95
        assert bool(body["courses"]) is author


@pytest.mark.asyncio
async def test_manage_library_and_settings(api: AsyncClient, db: AsyncSession) -> None:
    """Edits survive later seeding, and management never chooses an unrelated exam."""
    other = CertExam(id="other", title={"zh": "其他"}, slots=[])
    db.add(other)
    await db.commit()
    assert (await api.get("courses/settings")).json()["watch_percent"] == 95
    assert (await api.put("courses/settings", json=_SETTINGS)).json() == {"ok": True}
    assert (await api.get("courses/settings")).json() == _SETTINGS
    assert (await api.put("courses/settings", json={**_SETTINGS, "watch_percent": 49})).status_code == 400
    assert (await api.get("courses/program")).json() == {"author": True, "watch_percent": 85, "courses": []}

    added = (await api.post("library/questions", json=_QUESTION)).json()["id"]
    assert (await api.put("library/blueprint", json=_BLUEPRINT)).json() == {"ok": True}
    assert (await api.get("library/overlap")).json()["paper_size"] == 50
    assert (await api.put("library/blueprint", json={**_BLUEPRINT, "theory_count": 2})).status_code == 422
    assert (await api.post(f"library/questions/{added}/retire")).json() == {"ok": True}
    library = (await api.get("library")).json()
    assert library["exam"]["id"] == SEED_EXAM_ID and other.slots == []
    assert library["exam"]["question_count"] == 50 and library["exam"]["pool_size"] == 600
    assert all(library["exam"][key] == value for key, value in _BLUEPRINT.items())
    question = next(item for item in library["questions"] if item["id"] == added)
    assert question["status"] == "retired" and question["correct_choice_id"] == "c2"


@pytest.mark.asyncio
async def test_certificate_draw_from_lesson_quizzes(
    api: AsyncClient, db: AsyncSession, actor: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An existing 3+2 exam uses shared content, even if its old slots were customized."""
    db.add(
        CertExam(
            id=SEED_EXAM_ID,
            title={"zh": "思维教学与平台认证"},
            slots=[{"topic": "platform", "count": 2}],
            time_limit_seconds=2400,
            pass_percent=68,
        )
    )
    await db.commit()
    card = (await api.get("exams")).json()["exams"][0]
    assert card["ready"] and card["title"] == "创新教学设计与思维发展"
    assert (card["question_count"], card["lesson_count"], card["pool_size"]) == (50, 30, 600)
    assert (card["pass_percent"], card["time_limit_seconds"]) == (68, 2400)
    url = f"exams/{SEED_EXAM_ID}/attempts"
    first = (await api.post(url, headers={"X-Language": "en"})).json()
    assert first["total"] == 50 and len(first["question"]["choices"]) == 4
    assert "correct_choice_id" not in first["question"]
    attempt = await db.get(CertAttempt, first["attempt_id"])
    assert attempt and len(attempt.paper) == 50
    stems = {row["stem"]["zh"] for row in attempt.paper}
    assert len(stems) == 50
    assert stems <= {f"{s.lesson_id}: Question {i}" for s in SECTIONS for i in range(20)}
    assert len({choice["id"] for row in attempt.paper for choice in row["choices"]}) == 200
    for row in attempt.paper:
        index = int(row["stem"]["zh"].split()[-1])
        correct = next(choice for choice in row["choices"] if choice["id"] == row["correct_choice_id"])
        assert correct["zh"] == ("One", "Two", "Three", "Four")[index % 4]
    actor.id = 24
    second = (await api.post(url)).json()
    other = await db.get(CertAttempt, second["attempt_id"])
    assert other and stems != {row["stem"]["zh"] for row in other.paper}
    other.paper = other.paper[:5]
    await db.commit()
    actor.role = "superadmin"
    assert (await api.put("library/blueprint", json=_BLUEPRINT)).status_code == 200
    catalog = Mock(return_value={"courses": []})
    monkeypatch.setattr(lesson_exam, "load_shared_catalog", catalog)
    card = (await api.get("exams")).json()["exams"][0]
    assert card["open_attempt_id"] == second["attempt_id"] and card["question_count"] == 5
    assert (card["pass_percent"], card["time_limit_seconds"]) == (68, 2400)
    resumed = (await api.post(url)).json()
    catalog.assert_not_called()
    assert resumed["total"] == 5
    assert card["title"] == resumed["title"] == LEGACY_EXAM_TITLE["zh"]
    assert resumed["attempt_id"] == second["attempt_id"] and resumed["question"] == second["question"]
    actor.id = 25
    assert (await api.post(url)).status_code == 503
    assert not (await api.get("exams")).json()["exams"][0]["ready"]
    assert not await db.scalar(select(CertAttempt).where(CertAttempt.user_id == 25))


@pytest.mark.asyncio
async def test_only_zgq_can_start_new_papers(api: AsyncClient, db: AsyncSession) -> None:
    """A published local blueprint can have history but must not offer an alternate assessment."""
    other = CertExam(id="other", title={"zh": "旧考试"}, slots=[{"topic": "theory", "count": 1}])
    db.add_all([other, _credential(_NUMBER, "Teacher", exam_id=other.id)])
    await db.commit()
    home = (await api.get("exams")).json()
    assert [card["id"] for card in home["exams"]] == [SEED_EXAM_ID]
    assert home["certificates"][0]["title"] == "旧考试"
    assert (await api.get(f"verify/{_NUMBER}")).json()["status"] == "active"
    assert not (await api.get("courses/certificate")).json()["exam_passed"]
    assert (await api.post("exams/other/attempts")).status_code == 404
    assert not await db.scalar(select(CertAttempt))


@pytest.mark.asyncio
async def test_shared_catalog_exam_and_pdf_scope(
    api: AsyncClient, db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An old COS catalog and a studio release share completion requirements, not an exam bank."""
    lessons = [
        {"id": s.lesson_id, "title": s.title, "duration_ms": s.duration_ms, "object_key": s.object_key}
        for s in SECTIONS
    ]
    studio_id = "77a16e47-0168-44c8-b7cb-adf1bb9c2491"
    new_lesson = {
        "id": "14abe38f-1563-4143-875f-d93c92c59bcc",
        "title": "Studio lesson",
        "duration_ms": 3_600_000,
        "object_key": lesson_key(studio_id, "studio.mp4"),
        "status": "published",
    }
    studio = {"id": studio_id, "title": "Studio", "status": "draft", "lessons": [new_lesson]}
    zgq = {"id": COURSE_ID, "title": "思维发展型课堂理论", "lessons": lessons}

    def publish() -> None:
        raw = json.dumps({"courses": [studio, zgq]}).encode()
        catalog = shared_catalog.parse_shared_catalog(raw)
        assert not catalog.get("partial")
        for module in (shared_catalog, lesson_exam):
            monkeypatch.setattr(module, "load_shared_catalog", Mock(return_value=catalog))

    publish()
    render = Mock(return_value=b"PDF")
    monkeypatch.setattr(store, "build_certificate_pdf", render)
    monkeypatch.setattr(store, "ensure_shared_catalog", shared_catalog.ensure_shared_catalog)
    await api.get("exams")
    db.add(_credential(_NUMBER, "Teacher"))
    for section in SECTIONS:
        db.add(
            TrainingCenterWatch(
                user_id=23, lesson_id=section.lesson_id, watched_ranges=[[0, section.duration_ms]], quiz_score=0
            )
        )
    await db.commit()
    status = (await api.get("courses/certificate")).json()
    assert status["ready"] and status["lesson_total"] == status["lesson_done"] == 30

    studio["status"] = "published"
    publish()
    card = (await api.get("library")).json()["exam"]
    assert card["ready"] and (card["lesson_count"], card["pool_size"], card["question_count"]) == (30, 600, 50)
    status = (await api.get("courses/certificate")).json()
    assert status["exam_passed"] and status["lesson_done"] == 30 and status["lesson_total"] == 31
    watch = TrainingCenterWatch(user_id=23, lesson_id=new_lesson["id"], watched_ranges=[[0, 3_420_000]])
    db.add(watch)
    await db.commit()
    assert (await api.get("courses/certificate.pdf")).status_code == 409
    render.assert_not_called()
    watch.quiz_score = 0
    await db.commit()
    assert (await api.get("courses/certificate.pdf")).content == b"PDF"
    assert render.call_args.kwargs["number"] == _NUMBER

    lessons[0]["status"] = "draft"
    publish()
    assert not (await api.get("exams")).json()["exams"][0]["ready"]
    assert (await api.post(f"exams/{SEED_EXAM_ID}/attempts")).status_code == 503
    assert (await api.get("courses/certificate")).json()["lesson_total"] == 30
    zgq["status"] = "draft"
    publish()
    assert not (await api.get("library")).json()["exam"]["ready"]
    status = (await api.get("courses/certificate")).json()
    assert status["ready"] and status["lesson_total"] == 1 and status["certificate_number"] == _NUMBER


@pytest.mark.asyncio
async def test_missing_lesson_bank_blocks_draw(
    api: AsyncClient, db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A published catalog alone is not enough to open a partial or local paper."""
    monkeypatch.setattr(lesson_exam, "monotonic", lambda: -600)
    unavailable = Mock(side_effect=OSError("unavailable"))
    monkeypatch.setattr(lesson_exam, "load_quiz", unavailable)
    assert (await api.get("exams")).json()["exams"][0]["ready"]
    unavailable.assert_not_called()
    assert not (await api.get("library")).json()["exam"]["ready"]
    unavailable.assert_called()
    response = await api.post(f"exams/{SEED_EXAM_ID}/attempts")
    assert response.status_code == 503 and response.json()["detail"] == "lesson_bank_unavailable"
    assert not await db.scalar(select(CertAttempt))
    monkeypatch.setattr(lesson_exam, "load_quiz", _lesson_bank)
    assert (await api.get("library")).json()["exam"]["ready"]
    assert (await api.post(f"exams/{SEED_EXAM_ID}/attempts")).json()["total"] == 50


@pytest.mark.asyncio
async def test_certificate_sample_does_not_issue_or_publish(api: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """The sample endpoint accepts only design fields and never opens a database session."""
    sample = Mock(return_value=b"preview")
    monkeypatch.setattr(center, "certificate_sample", sample)
    monkeypatch.setattr(center, "system_rls_session", Mock(side_effect=AssertionError("unexpected DB access")))
    for output, mime in (("jpeg", "image/jpeg"), ("pdf", "application/pdf")):
        response = await api.post(f"courses/certificate/preview?output={output}", json=_DESIGN)
        assert response.headers["content-type"] == mime
        assert response.headers["cache-control"] == "private, no-store"
        assert response.content == b"preview"
        sample.assert_called_with(
            title="Completion", issuer="Institute", template_id="jade", serial_prefix="MS-26", pdf=output == "pdf"
        )
    for invalid in (
        {"serial_prefix": "123"},
        {"serial_prefix": "MS--26"},
        {"serial_prefix": "AB1234567"},
        {"template_id": "missing"},
        {"holder_name": "Name"},
        {"number": "MG-T-0000-00000"},
    ):
        response = await api.post("courses/certificate/preview", json={**_DESIGN, **invalid})
        assert response.status_code == 422
        assert (await api.put("courses/settings", json={**_SETTINGS, **invalid})).status_code == 422
    assert sample.call_count == 2


@pytest.mark.asyncio
async def test_question_validation_matches_editor(api: AsyncClient) -> None:
    """Do not silently truncate questions or store choices indistinguishable in English."""
    duplicate = [{"zh": "一", "en": "One"}, {"zh": "二", "en": " ONE "}]
    for fields in ({"choices": duplicate}, {"stem_zh": "文" * 401}, {"family_key": "f" * 41}):
        response = await api.post("library/questions", json={**_QUESTION, **fields})
        assert response.status_code == 400
    response = await api.post("library/questions", json={**_QUESTION, "correct_index": True})
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_late_answer_cannot_change_the_next_question(api: AsyncClient) -> None:
    """A stale tab must not select an answer or advance twice with one submission."""
    first = (await api.post(f"exams/{SEED_EXAM_ID}/attempts")).json()
    path = f"attempts/{first['attempt_id']}"
    answer = {"choice_id": first["question"]["choices"][0]["id"]}
    second = (await api.post(f"{path}/next", json=answer)).json()
    assert second["index"] == 2
    assert (await api.post(f"{path}/next", json=answer)).status_code == 400
    current = (await api.post(f"{path}/heartbeat", json=answer)).json()
    assert current["question"] == second["question"] and current["selected"] is None


def _credential(number: str, name: str, *, exam_id: str = SEED_EXAM_ID, user_id: int = 23) -> CertCertificate:
    """An already issued number, with a fixed timestamp to exercise tie breaking."""
    return CertCertificate(
        public_number=number, holder_name=name, user_id=user_id, exam_id=exam_id, attempt_id=number, issued_at=_ISSUED
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("stored", "size", "expected"),
    [
        (LEGACY_EXAM_TITLE, 5, LEGACY_EXAM_TITLE),
        (LEGACY_EXAM_TITLE, 50, LESSON_EXAM_TITLE),
        (LESSON_EXAM_TITLE, 5, LEGACY_EXAM_TITLE),
        (LESSON_EXAM_TITLE, 50, LESSON_EXAM_TITLE),
        ({"zh": "思维教学与平台认证", "en": "Custom"}, 50, {"zh": "思维教学与平台认证", "en": "Custom"}),
        ({"zh": "自定义", "en": "Custom"}, 5, {"zh": "自定义", "en": "Custom"}),
    ],
)
async def test_credential_track_title(
    api: AsyncClient, db: AsyncSession, stored: dict[str, str], size: int, expected: dict[str, str]
) -> None:
    """Changing the blueprint must not rename earlier passes or invalidate eligibility."""
    cert_row = _credential(_NUMBER, "Teacher")
    attempt = CertAttempt(
        id=cert_row.attempt_id,
        user_id=cert_row.user_id,
        exam_id=SEED_EXAM_ID,
        status="submitted",
        expires_at=_ISSUED,
        passed=True,
        pass_percent=80,
        paper=[{}] * size,
    )
    db.add_all([CertExam(id=SEED_EXAM_ID, title=stored, slots=[]), attempt, cert_row])
    await db.commit()
    assert (await api.put("library/blueprint", json=_BLUEPRINT)).status_code == 200
    assert (await api.get("courses/certificate")).json()["exam_passed"]
    for lang, title in expected.items():
        headers = {"X-Language": lang}
        assert (await api.get(f"verify/{_NUMBER}", headers=headers)).json()["title"] == title
        assert (await api.get("certificates", headers=headers)).json()["items"][0]["title"] == title
        assert (await api.get("exams", headers=headers)).json()["certificates"][0]["title"] == title


@pytest.mark.asyncio
async def test_register_search_and_pagination(api: AsyncClient, db: AsyncSession) -> None:
    """Return only the public fields, stable pages, literal matches and the full filtered count."""
    first = _credential(_NUMBER, "Alice_100%")
    first.status = "revoked"
    latest = _credential("MG-T-2222-2222G", "王老师")
    latest.issued_at += timedelta(seconds=1)
    second = _credential("MG-T-1111-11118", "ALICE")
    db.add_all([CertExam(id=SEED_EXAM_ID, title={"en": "Exam", "zh": "考试"}, slots=[]), first, second, latest])
    await db.commit()
    headers = {"X-Language": "en"}
    page = await api.get("certificates?limit=2", headers=headers)
    assert page.headers["cache-control"] == "private, no-store"
    assert page.json()["total"] == 3
    assert [item["number"] for item in page.json()["items"]] == [latest.public_number, second.public_number]
    assert (await api.get("certificates?offset=2&limit=2", headers=headers)).json()["items"] == [
        {
            "number": _NUMBER,
            "holder_name": first.holder_name,
            "issued_at": _ISSUED.isoformat(),
            "title": "Exam",
            "status": "revoked",
        }
    ]
    for term, total in ((" alice ", 2), ("王", 1), ("mg-t-111", 1), ("_", 1), ("%", 1), ("  ", 3), ("none", 0)):
        found = (await api.get("certificates", params={"q": term, "limit": 1})).json()
        assert found["total"] == total and len(found["items"]) == min(1, total)
    assert (await api.get("certificates?q=Alice&offset=2")).json() == {"total": 2, "items": []}
    for params in ({"limit": 0}, {"limit": 101}, {"offset": -1}, {"offset": 1_000_001}, {"q": "x" * 101}):
        assert (await api.get("certificates", params=params)).status_code == 422


@pytest.mark.asyncio
async def test_pass_revoke_and_pdf(
    api: AsyncClient, db: AsyncSession, actor: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Issue through a real sitting, then revoke without losing verification or reopening the PDF."""
    render = Mock(return_value=b"PDF")
    monkeypatch.setattr(store, "build_certificate_pdf", render)
    assert (await api.put("courses/settings", json=_SETTINGS)).status_code == 200
    actor.role = "teacher"
    step = (await api.post(f"exams/{SEED_EXAM_ID}/attempts")).json()
    attempt = await db.get(CertAttempt, step["attempt_id"])
    assert attempt is not None
    for row in attempt.paper:
        assert "correct_choice_id" not in step["question"]
        step = (await api.post(f"attempts/{attempt.id}/next", json={"choice_id": row["correct_choice_id"]})).json()
    assert step["passed"]
    number = step["certificate_number"]
    assert number.startswith("MS-26-") and len(number) == 21
    actor.role = "superadmin"
    revised = {**_SETTINGS, "certificate_title": "New title", "issuer_name": "New", "template_id": "blueprint"}
    assert (await api.put("courses/settings", json={**revised, "serial_prefix": "NEW"})).status_code == 200
    actor.role = "teacher"
    verified = (await api.get(f"verify/{number.lower()}")).json()
    assert verified["certificate_title"] == "Completion"
    assert verified["issuer_name"] == "Institute"
    assert (await api.get("courses/certificate.pdf")).status_code == 409
    db.add(TrainingCenterCourse(id="course", title="Course", status="published"))
    db.add(TrainingCenterLesson(id="lesson", course_id="course", title="Lesson", duration_ms=1000, status="published"))
    watch = TrainingCenterWatch(user_id=actor.id, lesson_id="lesson", credited_ms=849)
    db.add(watch)
    await db.commit()
    assert (await api.get("courses/certificate.pdf")).status_code == 409
    render.assert_not_called()
    watch.credited_ms = 850
    await db.commit()
    assert (await api.get("courses/certificate")).json()["ready"]
    assert (await api.get("courses/certificate.pdf")).content == b"PDF"
    assert render.call_args.kwargs["number"] == number
    assert render.call_args.kwargs["title"] == _SETTINGS["certificate_title"]
    assert render.call_args.kwargs["issuer"] == _SETTINGS["issuer_name"]
    assert render.call_args.kwargs["template_id"] == "jade"

    actor.role = "superadmin"
    assert (await api.post("certificates/invalid/revoke")).status_code == 404
    for _ in range(2):
        assert (await api.post(f"certificates/{number}/revoke")).json() == {"ok": True}
    listed = (await api.get("certificates")).json()["items"]
    assert listed[0]["status"] == "revoked"
    actor.role = "student"
    verified = await api.get(f"verify/{number}")
    assert verified.headers["cache-control"] == "private, no-store"
    assert verified.json() == listed[0]
    actor.role = "teacher"
    replay = (await api.post(f"attempts/{attempt.id}/heartbeat", json={})).json()
    assert replay["passed"] and replay["certificate_number"] is None
    assert (await api.get("exams")).json()["certificates"][0]["status"] == "revoked"
    db.add_all(
        [
            CertExam(id="other", title={"zh": "其他"}, slots=[]),
            _credential(_NUMBER, "Unrelated", exam_id="other"),
            _credential("MG-T-1111-11118", "Other", user_id=24),
        ]
    )
    await db.commit()
    status = (await api.get("courses/certificate")).json()
    assert status["hours_ready"] and not status["ready"] and not status["exam_passed"]
    assert status["certificate_number"] is None and status["holder_name"] is None
    assert (await api.get("courses/certificate.pdf")).status_code == 409
    render.assert_called_once()
