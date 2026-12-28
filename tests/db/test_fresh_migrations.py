"""End-to-end migration regression against a throwaway local PostgreSQL cluster."""

import asyncio
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, event, inspect, select, text, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm.exc import StaleDataError

from alembic.config import Config
from alembic.script import ScriptDirectory

from config.database import async_engine, close_db
from models.domain.auth import APIKey, Organization, User
from models.domain.diagrams import Diagram
from models.domain.knowledge_space import DocumentBatch, KnowledgeDocument
from models.domain.library import LibraryDocument
from models.domain.registry import Base
from routers.api.knowledge_space.packages import get_package
from services.auth.user_fk_cleanup import delete_user_fk_dependent_rows, evict_deleted_user
from services.knowledge import doc_summary_storage
from services.knowledge.doc_summary_ingest import DocSummaryIngestService
from services.knowledge.doc_summary_recovery import expire_abandoned_extracts, expire_abandoned_indexing
from services.knowledge.document_dispatch import dispatch_documents, release_attempt
from services.knowledge.document_quota import ensure_space
from services.knowledge.knowledge_package_service import KnowledgePackageService
from services.knowledge.package_rag_scope import resolve_package_rag_scope_by_id
from services.knowledge.personal_knowledge_publish import publish_personal_knowledge
from services.knowledge.vibeflow_cut import VibeflowPiece
from services.library.library_service import LibraryService
from services.online_collab.core import (
    online_collab_join,
    online_collab_lifecycle,
    online_collab_manager,
    online_collab_stop,
)
from services.online_collab.core.online_collab_manager_access import get_online_collab_manager
from services.online_collab.redis import online_collab_redis_keys as keys
from services.online_collab.redis import redis8_features
from services.online_collab.spec import online_collab_live_spec_ops as live
from services.online_collab.spec import online_collab_live_spec_persist as persist
from services.redis import redis_async_ops, redis_token_buffer
from services.redis.cache import redis_cache_loader, redis_diagram_cache, redis_org_cache, redis_user_cache
from tests.db.repair_knowledge_space_user_unique import exercise_missing_knowledge_space_user_unique
from tests.isolated_redis import isolated_redis
from utils.auth.api_keys import consume_api_key_request, generate_api_key
from utils.auth.mindbot_token_stats import mindbot_totals_for_org_ids
from utils.db.rls_context import RlsContext, rls_async_session, scoped_rls_context
from utils.db.session_open import system_rls_session

_ROOT = Path(__file__).resolve().parents[2]


def _upgrade() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        capture_output=True,
        text=True,
        check=False,
        timeout=180,
    )
    if result.returncode:
        raise RuntimeError(result.stderr[-2400:])


def _verify_disposable_database() -> None:
    # pg_virtualenv supplies PGHOST, PGPORT, PGUSER and PGDATABASE to libpq.
    assert os.environ["PGPORT"] and os.environ["PGHOST"]
    assert os.environ["DATABASE_URL"] == os.environ["DATABASE_MIGRATION_URL"] == "postgresql+psycopg://"
    engine = create_engine(os.environ["DATABASE_URL"])
    assert not inspect(engine).get_table_names()
    with ThreadPoolExecutor(max_workers=2) as pool:
        workers = [pool.submit(_upgrade) for _ in range(2)]
        for worker in workers:
            worker.result()
    head = ScriptDirectory.from_config(Config("alembic.ini")).get_current_head()
    with engine.connect() as conn:
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == head
        assert conn.execute(text("SELECT to_regclass('ix_diagrams_spec_gin')")).scalar_one()
        assert not conn.execute(text("SELECT to_regclass('mindmate_collab_sessions')")).scalar_one()
        activity_policies = conn.scalars(
            text("SELECT cmd FROM pg_policies WHERE schemaname = 'public' AND tablename = 'training_center_activities'")
        )
        assert sorted(activity_policies) == ["DELETE", "INSERT", "SELECT", "UPDATE"]
        columns = inspect(conn).get_multi_columns()
        for table in Base.metadata.tables.values():
            current = {column["name"] for column in columns.get((table.schema, table.name), [])}
            missing = set(table.columns.keys()) - current
            assert not missing, (table.name, missing)
        exercise_missing_knowledge_space_user_unique(conn)
    engine.dispose()
    # Keep the disposable cluster's libpq transport, but exercise the actual
    # runtime grants and RLS policies rather than PostgreSQL's superuser bypass.
    event.listen(async_engine.sync_engine, "do_connect", _runtime_role)
    asyncio.run(_verify_transactions())


def _runtime_role(_dialect, _record, _args, params) -> None:
    params["options"] = f"{params.get('options', '')} -c role=mindgraph_app"


async def _verify_quota() -> None:
    """Concurrent requests at a quota boundary must not overrun it."""
    async with system_rls_session() as db:
        assert await db.scalar(text("SELECT current_user")) == "mindgraph_app"
        key = await generate_api_key("test", "", 1, db)
        expired = await generate_api_key("expired", "", None, db, expires_at=datetime.now(UTC) - timedelta(days=1))

    async def request(value: str) -> int:
        async with system_rls_session() as db:
            try:
                return 200 if await consume_api_key_request(value, db) else 401
            except HTTPException as exc:
                return exc.status_code

    assert sorted(await asyncio.gather(request(key), request(key))) == [200, 429]
    assert await request(expired) == 401
    assert await request("missing") == 401
    async with system_rls_session() as db:
        assert await db.scalar(select(APIKey.usage_count).where(APIKey.key == key)) == 1
        assert await db.scalar(select(APIKey.usage_count).where(APIKey.key == expired)) == 0


async def _verify_library(user_id: int) -> None:
    """Two viewers of one page must see the same counts but different like state."""
    with tempfile.TemporaryDirectory() as storage, patch.dict(os.environ, LIBRARY_STORAGE_DIR=storage):
        async with system_rls_session() as db:
            document = LibraryDocument(title="Page", file_path="test", file_size=0, uploader_id=user_id)
            db.add(document)
            await db.commit()
            service = LibraryService(db, user_id)
            entry = await service.create_danmaku(document.id, "comment", 1, selected_text="sample")
            assert await service.toggle_like(entry.id) == {"is_liked": True, "likes_count": 1}
            await service.create_reply(entry.id, "reply")
            page = await service.get_danmaku(document.id, 1)
            assert page[0]["is_liked"] and page[0]["replies_count"] == 1
            guest = LibraryService(db)
            assert not (await guest.get_danmaku(document.id, 1))[0]["is_liked"]
            assert (await guest.get_recent_danmaku())[0]["likes_count"] == 1
            assert not await guest.get_danmaku(document.id, 1, "other")
            assert await service.delete_danmaku(entry.id)
            assert not await guest.get_danmaku(document.id, 1)


async def _verify_transactions() -> None:
    try:
        await _verify_quota()
        async with rls_async_session(RlsContext.for_celery_user(42, 7)) as db:
            scope = text("SELECT rls_current_user_id(), rls_current_org_id(), rls_allow_public_org_list()")
            assert (await db.execute(scope)).one() == (42, 7, False)
            async with scoped_rls_context(db, RlsContext.for_public_org_list()):
                assert (await db.execute(scope)).one() == (None, None, True)
            assert (await db.execute(scope)).one() == (42, 7, False)
        if shutil.which("redis-server"):
            await _verify_cache_round_trip()
    finally:
        await close_db()


async def _verify_expired_workshop(diagram_id: str, user_id: int) -> None:
    """Exercise real RedisJSON, PostgreSQL row locks and the expired-room final save."""
    async with isolated_redis(redisjson=True) as redis:
        with (
            patch.object(persist, "get_async_redis", return_value=redis),
            patch.object(persist, "tdigest_record_latency", AsyncMock()),
            patch.object(redis8_features, "get_async_redis", return_value=redis),
            patch.object(online_collab_manager, "get_async_redis", return_value=redis),
            patch.object(online_collab_join, "get_async_redis", return_value=redis),
            patch.object(online_collab_stop, "get_async_redis", return_value=redis),
            patch.object(online_collab_lifecycle, "get_async_redis", return_value=redis),
            patch.object(online_collab_stop, "broadcast_workshop_session_closing", AsyncMock()),
            patch.object(online_collab_stop, "broadcast_workshop_session_ended", AsyncMock()),
        ):
            manager = get_online_collab_manager()
            code, error, _, _ = await manager.start_online_collab(diagram_id, user_id, duration="1h")
            assert code and not error, error
            assert await redis.ttl(keys.session_key(code)) < await redis.ttl(keys.code_to_diagram_key(code))
            await redis.delete(keys.session_key(code), keys.code_to_diagram_key(code), keys.session_meta_key(code))
            assert await manager.join_online_collab(code, user_id)
            spec = {"type": "tree_map", "nodes": [], "connections": [], "title": "first"}
            assert await live.mutate_live_spec_after_ws_update(redis, code, diagram_id, 60, spec=spec)
            assert await live.flush_live_spec_to_db(code, diagram_id)
            assert not await redis.exists(keys.live_changed_keys_key(code))
            nodes = [{"id": "n1", "text": "last edit"}]
            assert await live.mutate_live_spec_after_ws_update(redis, code, diagram_id, 60, nodes=nodes)
            active, binding = keys.session_key(code), keys.code_to_diagram_key(code)
            meta = await redis.hgetall(keys.session_meta_key(code))
            binding_expiry = await redis.expiretime(binding)
            await redis.delete(active)
            await redis.set(keys.session_closing_key(code), "closing")
            assert not await manager.join_online_collab(code, user_id)
            assert not await redis.exists(active)
            await redis.delete(keys.session_closing_key(code))
            await redis.set(binding, "different", keepttl=True)
            assert not await manager.join_online_collab(code, user_id)
            assert not await redis.exists(active)
            await redis.set(binding, diagram_id, keepttl=True)
            assert await manager.join_online_collab(code, user_id)
            assert 0 < await redis.ttl(active) <= 3600
            assert await redis.expiretime(binding) == binding_expiry
            assert await redis.hgetall(keys.session_meta_key(code)) == meta
            async with system_rls_session() as db:
                await db.execute(
                    update(Diagram)
                    .where(Diagram.id == diagram_id)
                    .values(workshop_expires_at=datetime.now(UTC).replace(tzinfo=None) - timedelta(seconds=1))
                )
                await db.commit()
            await redis.delete(keys.session_key(code))
            assert not await manager.join_online_collab(code, user_id)
            assert not await redis.exists(active)
            assert await online_collab_lifecycle.cleanup_expired_online_collabs_impl() == 1
            await manager.touch_activity(code)
            assert not await redis.exists(keys.live_spec_key(code), keys.session_meta_key(code), keys.idle_scores_key())
            # Even with leftover keys, a delayed debounce cannot overwrite the retired room.
            await redis.set(keys.code_to_diagram_key(code), diagram_id)
            assert not await live.flush_live_spec_to_db(code, diagram_id)
    async with system_rls_session() as db:
        row = await db.get(Diagram, diagram_id)
        assert row and row.workshop_code is None
        assert row.spec["title"] == "first" and row.spec["nodes"][0]["text"] == "last edit"


async def _verify_document_retirement(user_id: int, diagram_id: str) -> None:
    """Check replacement and package rollback with actual FKs, RLS and private storage."""
    with (
        tempfile.TemporaryDirectory() as directory,
        patch.dict(os.environ, KNOWLEDGE_STORAGE_DIR=directory),
        patch.object(doc_summary_storage, "cos_documents_enabled", return_value=False),
        patch.object(doc_summary_storage, "build_local_fallback_path", side_effect=lambda oid: Path(directory) / oid),
    ):
        async with rls_async_session(RlsContext.for_celery_user(user_id)) as db:
            packages = KnowledgePackageService(db, user_id)
            package_id = (await packages.create_package("Extract", source="doc_summary")).id
            ingest = DocSummaryIngestService(db, user_id)

            async def publish(kind: str, value: str) -> Path:
                source = await ingest.persist_extracted(
                    package_id=package_id,
                    markdown=value,
                    source_filename="example.md",
                    source_mime="text/markdown",
                    file_size=len(value),
                    ingest_source=kind,
                )
                assert source.doc_metadata
                return Path(source.doc_metadata["local_path"])

            original = await publish("paste", "original")
            previous = await publish("voice_notes", "first")
            current = await publish("voice_notes", "second")
            assert original.exists() and not previous.exists() and current.exists()
            restored = await ingest.fetch_package_extract(package_id, "paste")
            assert restored and restored[0] == "original" and restored[1]["object_id"] == original.name
            await db.execute(update(Diagram).where(Diagram.id == diagram_id).values(knowledge_package_id=package_id))
            await db.commit()

            def fail_removal(session, _flush_context):
                if session.deleted:
                    raise SQLAlchemyError("forced rollback")

            event.listen(db.sync_session, "after_flush", fail_removal)
            with pytest.raises(SQLAlchemyError, match="forced rollback"):
                await publish("paste", "replacement")
            assert set(Path(directory).iterdir()) == {original, current}
            assert len(await ingest.list_package_documents(package_id)) == 2
            with pytest.raises(SQLAlchemyError, match="forced rollback"):
                await packages.delete_package(package_id)
            event.remove(db.sync_session, "after_flush", fail_removal)
            assert original.exists() and current.exists()
            assert await db.get(DocumentBatch, package_id)
            assert len(await ingest.list_package_documents(package_id)) == 2
            linked = select(Diagram.knowledge_package_id).where(Diagram.id == diagram_id)
            assert await db.scalar(linked) == package_id
            await packages.delete_package(package_id)
            assert not original.exists() and not current.exists()
            assert await db.scalar(linked) is None
            assert await db.get(DocumentBatch, package_id) is None
            assert not await db.scalar(select(KnowledgeDocument.id).where(KnowledgeDocument.batch_id == package_id))


async def _verify_uploads(user_id: int) -> None:
    """Exercise the same staging, dispatch, processing and retrieval path as the app."""
    with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, KNOWLEDGE_STORAGE_DIR=directory):
        async with rls_async_session(RlsContext.for_celery_user(user_id)) as db:
            packages = KnowledgePackageService(db, user_id)
            service = packages.ks
            package_id = (await packages.create_package("Sources", source="knowledge_space")).id
            original = Path(directory) / "source"
            with pytest.raises(FileNotFoundError):
                await service.upload_document("a.txt", str(original), "text/plain", 5, package_id)
            assert not await packages.get_package_documents(package_id)
            original.write_bytes(b"hello")
            document = await service.upload_document("a.txt", str(original), "text/plain", 5, package_id)
            document_id = document.id
            stored = Path(document.file_path)
            assert stored.read_bytes() == b"hello"
            submit = MagicMock()
            assert await dispatch_documents(db, user_id, [document_id], submit) == [document_id]
            abandoned = submit.call_args.args[-1]
            assert not await expire_abandoned_indexing(db)
            stale = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=1)
            await db.execute(
                update(KnowledgeDocument).where(KnowledgeDocument.id == document_id).values(updated_at=stale)
            )
            await db.commit()
            assert await expire_abandoned_indexing(db) == 1
            assert await dispatch_documents(db, user_id, [document_id], submit) == [document_id]
            claim = submit.call_args.args[-1]
            assert claim != abandoned
            assert not await service.process_document(document_id, abandoned, "late")
            with (
                patch("services.knowledge.personal_knowledge_publish.upload_pieces", return_value=True) as upload,
                patch(
                    "services.knowledge.personal_knowledge_publish.build_vibeflow_pieces",
                    return_value=[VibeflowPiece("1", "one", "hello", 1)],
                ),
            ):
                async with rls_async_session(RlsContext.for_celery_user(user_id)) as other:
                    delayed = KnowledgePackageService(other, user_id).ks
                    old = await delayed.get_document(document_id)
                    assert old and old.status == "processing"
                    assert await service.process_document(document_id, claim, "winner")
                    old.doc_metadata = {"stale": True}
                    with pytest.raises(StaleDataError):
                        await publish_personal_knowledge(other, user_id, old, "obsolete", [])
                    assert not await release_attempt(other, document_id, (claim, "late"), ValueError("late"))
                    assert not await delayed.process_document(document_id, claim, "duplicate")
                upload.assert_called_once()
            assert not stored.exists()
            scope = await resolve_package_rag_scope_by_id(db, user_id, package_id)
            assert scope and scope.revisions == {document_id: upload.call_args.args[-1]}
            assert scope.document_ids == [document_id]
            original.write_bytes(b"replacement")
            with patch(
                "services.knowledge.knowledge_space_service.extract_and_clean_text", side_effect=ValueError("bad file")
            ):
                failed = await service.update_document(document_id, str(original), "a.txt")
                assert failed.status == "failed" and failed.version == 2 and Path(failed.file_path).is_file()
            assert not await service.process_document(document_id, claim, "old-version")
            restored = await resolve_package_rag_scope_by_id(db, user_id, package_id)
            assert restored and restored.has_corpus and restored.revisions == scope.revisions
            stats = (await packages.get_package_stats([package_id]))[package_id]
            assert stats == {"total": 1, "failed": 1, "processing": 0, "completed": 0, "available": 1}
            detail = await get_package(package_id, User(id=user_id), db)
            assert detail.package.failed_count == detail.package.document_count == 1
            assert detail.documents[0].status == "failed"
            assert detail.package.personal_rag_ready
            note = await packages.add_text_source(package_id, "hello 世界", "Note")
            assert Path(note.file_path).read_text(encoding="utf-8") == "hello 世界"
            with patch("services.knowledge.document_cleanup.delete_document_objects"):
                await packages.delete_package(package_id)
            assert not list((Path(directory) / str(user_id)).iterdir())
            assert not await db.scalar(select(DocumentBatch.id).where(DocumentBatch.user_id == user_id))


async def _verify_folder_limits(user_id: int) -> None:
    """Concurrent writers must not share the last remaining folder or file slot."""

    async def create(index: int) -> int | None:
        async with rls_async_session(RlsContext.for_celery_user(user_id)) as db:
            try:
                return (await KnowledgePackageService(db, user_id).create_package(f"Folder {index}")).id
            except ValueError as exc:
                assert "Maximum 3 packages" in str(exc)
                return None

    async def upload(package_id: int) -> bool:
        async with rls_async_session(RlsContext.for_celery_user(user_id)) as db:
            try:
                await KnowledgePackageService(db, user_id).add_text_source(package_id, "shared quota", "Note")
            except ValueError as exc:
                assert "Maximum 1 documents" in str(exc)
                return False
            return True

    with (
        tempfile.TemporaryDirectory() as directory,
        patch.dict(os.environ, KNOWLEDGE_STORAGE_DIR=directory, MAX_DOCUMENTS_PER_USER="1"),
    ):
        results = await asyncio.gather(*(create(index) for index in range(4)))
        folders = [item for item in results if item is not None]
        assert len(folders) == 3
        assert sum(await asyncio.gather(*(upload(item) for item in folders))) == 1
        async with rls_async_session(RlsContext.for_celery_user(user_id)) as db:
            packages = KnowledgePackageService(db, user_id)
            summary = await packages.create_package("Summary", source="doc_summary")
            assert summary.source == "doc_summary"
            with patch("services.knowledge.document_cleanup.delete_document_objects"):
                for package_id in [*folders, summary.id]:
                    await packages.delete_package(package_id)
        assert not list((Path(directory) / str(user_id)).iterdir())


async def _verify_extract_recovery(user_id: int) -> None:
    """An orphan cannot block retries; a live job or a different pipeline cannot be reclaimed."""
    async with rls_async_session(RlsContext.for_celery_user(user_id)) as db:
        packages = KnowledgePackageService(db, user_id)
        package_id = (await packages.create_package("Recovery", source="doc_summary")).id
        other_id = (await packages.create_package("Ordinary", source="canvas")).id
        space_id = (await ensure_space(db, user_id)).id
        stale = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=7)
        rows = [
            KnowledgeDocument(
                space_id=space_id,
                batch_id=batch_id,
                file_name=name,
                file_path="",
                file_type="text/plain",
                file_size=1,
                status="processing",
                updated_at=updated,
                doc_metadata={"doc_summary_lite": True},
            )
            for name, batch_id, updated in (
                ("old", package_id, stale),
                ("active", package_id, datetime.now(UTC).replace(tzinfo=None)),
                ("other", other_id, stale),
            )
        ]
        db.add_all(rows)
        await db.commit()
        ingest = DocSummaryIngestService(db, user_id)
        lock = AsyncMock()
        lock.acquire.return_value = True
        with patch("services.knowledge.doc_summary_ingest.DistributedLock", return_value=lock):
            with pytest.raises(ValueError, match="already in progress"):
                await ingest.ingest_text(package_id, "retry", "test")
            statuses = {row.file_name: row.status for row in await ingest.list_package_documents(package_id)}
            assert statuses == {"old": "failed", "active": "processing"}
            await db.execute(
                update(KnowledgeDocument).where(KnowledgeDocument.id == rows[1].id).values(updated_at=stale)
            )
            await db.commit()
            assert await expire_abandoned_extracts(db) == 1
            assert (
                await db.scalar(select(KnowledgeDocument.status).where(KnowledgeDocument.id == rows[2].id))
                == "processing"
            )
            with patch.object(ingest, "persist_extracted", return_value=rows[1]) as publish:
                await ingest.ingest_text(package_id, "retry", "test")
                publish.assert_awaited_once()
        await packages.delete_package(package_id)
        await packages.delete_package(other_id)


async def _verify_cache_round_trip() -> None:
    """Use real PostgreSQL sessions and a private Redis socket in the child process."""
    async with system_rls_session() as db:
        org = Organization(name="Audit", code="AUDIT", invitation_code="ORG-7")
        db.add(org)
        await db.flush()
        user = User(phone="1004", name="Teacher", password_hash="", organization_id=org.id)
        db.add(user)
        await db.commit()
        assert not await mindbot_totals_for_org_ids(db, [org.id])
    await _verify_library(user.id)
    async with isolated_redis() as client:
        with pytest.MonkeyPatch.context() as patches:
            for module in (
                redis_cache_loader,
                redis_user_cache,
                redis_org_cache,
                redis_diagram_cache,
                redis_token_buffer,
            ):
                patches.setattr(module, "get_async_redis", lambda: client)
                patches.setattr(module, "is_redis_available", lambda: True)
            assert await redis_cache_loader.reload_cache_from_database()
            assert await client.get("user:phone:1004") == str(user.id)
            assert await client.get("org:invite:ORG-7") == str(org.id)
            cache = redis_diagram_cache.RedisDiagramCache()
            saves = await asyncio.gather(
                *(cache.save_diagram(user.id, None, title, "mind_map", {}, max_per_user=1) for title in ("A", "B"))
            )
            assert sum(ok for ok, _, _ in saves) == 1, saves
            saved_id = next(identifier for ok, identifier, _ in saves if ok)
            assert saved_id and await cache.get_diagram(user.id, saved_id)
            with (
                patch.object(redis_async_ops, "get_async_redis", return_value=client),
                patch.object(redis_async_ops, "_is_redis_available", return_value=True),
            ):
                await _verify_folder_limits(user.id)
                await _verify_document_retirement(user.id, saved_id)
                await _verify_uploads(user.id)
                with (
                    tempfile.TemporaryDirectory() as directory,
                    patch.dict(os.environ, KNOWLEDGE_STORAGE_DIR=directory),
                ):
                    await _verify_extract_recovery(user.id)
            with patch.object(redis_diagram_cache, "is_redis_available", return_value=False):
                assert await cache.get_diagram(user.id, saved_id)
            if Path("/usr/lib/redis/modules/rejson.so").is_file():
                await _verify_expired_workshop(saved_id, user.id)
            patches.setenv("TOKEN_TRACKER_ENABLED", "true")
            buffer = redis_token_buffer.RedisTokenBuffer()
            assert await buffer.track_usage("qwen", 10, 5)
            assert await client.xlen(redis_token_buffer.STREAM_KEY) == 1
            await buffer.flush()
            assert await client.xlen(redis_token_buffer.STREAM_KEY) == 0
            async with system_rls_session() as db:
                result = await db.execute(text("SELECT total_tokens FROM token_usage"))
                assert result.scalar_one() == 15
            async with system_rls_session() as db:
                await delete_user_fk_dependent_rows(db, user.id)
                await db.delete(user)
                await db.commit()
            await evict_deleted_user(user.id, user.phone, user.email)
            assert not await client.exists(f"user:{user.id}", "user:phone:1004")
            async with system_rls_session() as db:
                assert await db.get(User, user.id) is None


@pytest.mark.integration
def test_concurrent_fresh_upgrades() -> None:
    """Both workers must reach the same head without Redis or duplicate DDL."""
    runner = shutil.which("pg_virtualenv")
    if not runner or os.geteuid() == 0:
        pytest.skip("Requires pg_virtualenv and a non-root Linux user")
    env = {key: value for key, value in os.environ.items() if not key.startswith("PG")}
    env.update(
        DATABASE_URL="postgresql+psycopg://",
        DATABASE_MIGRATION_URL="postgresql+psycopg://",
        MINDGRAPH_APP_PASSWORD="disposable-app",
        MINDGRAPH_MIGRATE_PASSWORD="disposable-migrate",
    )
    result = subprocess.run(
        [runner, "-t", sys.executable, "-m", "tests.db.test_fresh_migrations"],
        cwd=_ROOT,
        capture_output=True,
        text=True,
        env=env,
        check=False,
        timeout=240,
    )
    assert result.returncode == 0, result.stderr[-3600:] or result.stdout[-1500:]


if __name__ == "__main__":
    _verify_disposable_database()
