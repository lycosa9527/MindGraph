"""Offline MindAgent library HTTP, privacy and evidence tests without database RLS."""

from collections.abc import AsyncIterator
from contextlib import nullcontext

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import Base, User
from routers.api import mindagent
from routers.api.mindagent import library as routes
from services.mindagent.library import SourceInput, ingest_sources, recall, retrieve
from services.mindagent.models import Memory, Source

pytestmark = pytest.mark.asyncio


@pytest.fixture(name="actor")
def _actor() -> User:
    return User(id=10, organization_id=20, role="teacher")


@pytest_asyncio.fixture(name="db")
async def _database() -> AsyncIterator[AsyncSession]:
    """Run real SQL against isolated tables; the application must enforce visibility itself."""
    engine = create_engine("sqlite://")
    tables = [Base.metadata.tables[model.__tablename__] for model in (Memory, Source)]
    with engine.begin() as connection:
        driver = connection.connection.driver_connection
        assert driver is not None
        driver.create_function("set_config", 3, lambda _key, value, _local: value)
        Base.metadata.create_all(connection, tables=tables)
    async with AsyncSession() as session:
        session.sync_session.bind = engine
        yield session
    engine.dispose()


@pytest_asyncio.fixture(name="api")
async def _api(db: AsyncSession, actor: User, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[AsyncClient]:
    app = FastAPI()
    app.include_router(mindagent.router)
    app.dependency_overrides[routes.get_current_user] = lambda: actor
    monkeypatch.setattr(routes, "session_scope", lambda _user: nullcontext(db))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test/mindagent/") as client:
        yield client


async def test_memories_are_private_and_subject_exact(api: AsyncClient, actor: User, db: AsyncSession) -> None:
    """Moving schools or changing users revokes listing, recall and removal."""
    body = {"subject": "  ", "content": " Use examples "}
    global_note = (await api.post("/memories", json=body)).json()
    assert global_note == {"id": global_note["id"], "subject": "", "content": "Use examples"}
    assert (await api.post("/memories", json=body)).json() == global_note
    for subject in ("Math", "Mathematics", "math"):
        await api.post("/memories", json={"subject": subject, "content": subject})
    response = await api.get("/memories")
    assert "no-store" in response.headers["cache-control"]
    assert len(response.json()) == 4
    assert await recall(db, actor, "") == ["Use examples"]
    assert await recall(db, actor, "Math") == ["Math", "Use examples"]
    path = f"/memories/{global_note['id']}"
    for actor.id, actor.organization_id in ((11, 20), (10, 21), (10, None)):
        assert (await api.get("/memories")).json() == []
        assert await recall(db, actor, "Math") == []
        assert (await api.delete(path)).status_code == 404
    actor.id, actor.organization_id = 10, 20
    assert (await api.delete(path)).status_code == 204
    assert await recall(db, actor, "") == []


async def test_subject_not_displaced_by_recent_global_memories(api: AsyncClient, actor: User, db: AsyncSession) -> None:
    """Apply the scope priority before the recall budget, not after it."""
    await api.post("/memories", json={"subject": "Physics", "content": "Use SI units"})
    for number in range(14):
        await api.post("/memories", json={"content": f"General {number}"})
    notes = await recall(db, actor, "Physics")
    assert len(notes) == 12 and notes[0] == "Use SI units"
    assert "Use SI units" not in await recall(db, actor, "Math")


async def test_publication_is_explicit_and_scoped(api: AsyncClient, actor: User, db: AsyncSession) -> None:
    """Never promote another row, leak private data or let a colleague delete it."""
    body = {"title": "Optics", "subject": "Physics", "content": "Light refracts."}
    private = (await api.post("/sources", json=body)).json()
    assert private == {"id": private["id"], "title": "Optics", "subject": "Physics", "shared": False, "owned": True}
    assert (await api.post("/sources", json=body)).json() == private
    published = (await api.post("/sources", json={**body, "shared": True})).json()
    assert published["shared"] and private["id"] != published["id"]
    await api.post("/sources", json={**body, "content": "Private mirrors."})
    assert len((await api.get("/sources")).json()) == 3
    path = f"/sources/{published['id']}"
    actor.id = 11
    assert (await api.get("/sources")).json() == [{**published, "owned": False}]
    assert await retrieve(db, actor, "Physics", "mirrors") == []
    assert await retrieve(db, actor, "Chemistry", "light") == []
    assert await retrieve(db, actor, "", "light") == []
    (hit,) = await retrieve(db, actor, "Physics", "light")
    assert hit.label(1) == "[1] Optics (chars 1-15)" and hit.text == "Light refracts."
    assert (await api.delete(path)).status_code == 404
    for actor.id, actor.organization_id in ((11, 21), (10, 21), (10, None)):
        assert (await api.get("/sources")).json() == []
        assert await retrieve(db, actor, "Physics", "light") == []
        assert (await api.delete(path)).status_code == 404
    actor.id, actor.organization_id = 10, 20
    assert (await api.delete(path)).status_code == 204
    actor.id = 11
    assert await retrieve(db, actor, "Physics", "light") == []


async def test_null_membership_is_not_a_school(api: AsyncClient, actor: User, db: AsyncSession) -> None:
    """An unassigned teacher can save privately but cannot publish or see another account."""
    actor.organization_id = None
    body = {"title": "Notes", "content": "Decimals"}
    assert (await api.post("/sources", json={**body, "shared": True})).status_code == 403
    assert (await api.post("/sources", json=body)).status_code == 200
    assert await retrieve(db, actor, "Math", "decimals")
    db.add(Source(user_id=99, organization_id=None, shared=True, **body))
    await db.commit()
    actor.id = 11
    assert (await api.get("/sources")).json() == []
    assert await retrieve(db, actor, "Math", "decimals") == []


@pytest.mark.parametrize(
    ("path", "payload"),
    [
        ("/memories", {"content": "  "}),
        ("/memories", {"content": "x" * 1001}),
        ("/memories", {"content": "x", "subject": "x" * 81}),
        ("/memories", {"content": "x", "user_id": 11}),
        ("/sources", {"title": "x", "content": "x" * 50001}),
        ("/sources", {"title": "x" * 121, "content": "y"}),
        ("/sources", {"title": "x", "content": "y", "shared": "true"}),
        ("/sources", {"title": "x", "content": "y", "organization_id": 21}),
        ("/sources", {"title": "x", "content": "y\x00z"}),
    ],
)
async def test_library_rejects_invalid_fields(api: AsyncClient, path: str, payload: dict) -> None:
    """Validate the strict write contract before any insertion."""
    assert (await api.post(path, json=payload)).status_code == 422
    assert (await api.get(path)).json() == []


async def test_bilingual_retrieval_and_ingestion(db: AsyncSession, actor: User) -> None:
    """Rank the actual matching passage, not just new documents or repeated keywords."""
    text = "前言。" * 16000 + "叶绿体中的光合作用需要阳光。"
    chinese = SourceInput(title="植物", content=text)
    english = SourceInput(title="Botany", content="Photosynthesis converts light into chemical energy.")
    entries = [
        chinese,
        chinese,
        english,
        SourceInput(title="Copy", content=english.content.upper()),
        SourceInput(title="Weather", content="Light " * 30),
        SourceInput(title="阳光", content="阳光与天气。"),
    ]
    inserted = await ingest_sources(db, actor, entries)
    assert inserted[0].id == inserted[1].id
    await db.commit()
    hits = await retrieve(db, actor, "Biology", "请解释光合作用为什么需要阳光")
    assert hits[0].label(1).startswith("[1] 植物 (chars 47881-")
    assert "光合作用需要阳光" in hits[0].text
    assert hits[1].title == "阳光"
    hits = await retrieve(db, actor, "Biology", "What is PHOTOSYNTHESIS light energy?")
    assert len(hits) == 2
    assert "chemical energy" in hits[0].text.lower() and hits[1].title == "Weather"
    assert await retrieve(db, actor, "Biology", "%_ ") == []
    assert await retrieve(db, actor, "Biology", "bot") == []
    assert await retrieve(db, actor, "Biology", "volcano") == []


async def test_bounded_stable_citations(db: AsyncSession, actor: User) -> None:
    """Repeated requests have stable numbering even when many sources tie."""
    entries = [SourceInput(title=str(i), content=f"{i} inertia " + "x" * 500) for i in range(40)]
    await ingest_sources(db, actor, entries)
    await db.commit()
    hits = await retrieve(db, actor, "", "inertia")
    assert len(hits) == 5
    assert all(hit.label(i).startswith(f"[{i}] ") and len(hit.text) <= 480 for i, hit in enumerate(hits, 1))
    assert hits == await retrieve(db, actor, "", "inertia")


async def test_title_only_documents_cannot_hide_a_matching_passage(db: AsyncSession, actor: User) -> None:
    """A keyword in a long document title cannot justify citing an arbitrary excerpt."""
    source = SourceInput(title="Workbook", content="The root absorbs water.")
    await ingest_sources(db, actor, [source])
    await ingest_sources(db, actor, [SourceInput(title=f"Roots {i}", content="Blank page. " * 80) for i in range(35)])
    await db.commit()
    (hit,) = await retrieve(db, actor, "", "roots")
    assert hit.text == source.content


async def test_math_term_is_not_removed_as_a_conjunction(db: AsyncSession, actor: User) -> None:
    """Preserve the word for sum in an arithmetic question."""
    await ingest_sources(db, actor, [SourceInput(title="加法", content="两个加数相加得到和。")])
    await db.commit()
    (hit,) = await retrieve(db, actor, "", "什么是和")
    assert hit.title == "加法"
