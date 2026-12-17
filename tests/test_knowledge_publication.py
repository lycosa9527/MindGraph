"""Failure injection for versioned VibeFlow publication and file-backed uploads."""

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.exc import StaleDataError

from models.domain.knowledge_space import KnowledgeDocument
from services.knowledge import personal_knowledge_publish as publish
from services.knowledge import vibeflow_store as store
from services.knowledge.knowledge_package_service import KnowledgePackageService
from services.knowledge.package_rag_scope import PackageRagScope
from services.knowledge.vibeflow_cut import VibeflowPiece


@pytest.mark.asyncio
@pytest.mark.parametrize("previous", [None, "existing"])
@pytest.mark.parametrize("failure", ["piece", "manifest", "superseded", "flush", "commit", None])
async def test_publish_preserves_previous_revision_until_commit(
    tmp_path: Path, previous: str | None, failure: str | None
) -> None:
    """Exercise the real OSS layout with an in-memory bucket, including legacy manifests."""
    original = tmp_path / "source.md"
    original.write_bytes(b"replacement")
    metadata = {"vibeflow": True, "vibeflow_revision": previous}
    document = KnowledgeDocument(
        id=4,
        file_name="source.md",
        file_path=str(original),
        batch_id=9,
        version=2,
        doc_metadata=metadata,
        processing_task_id="run",
        status="processing",
    )
    db = AsyncMock(spec=AsyncSession)
    db.scalar.side_effect = ["canvas", "canvas", None if failure == "superseded" else document]
    if failure == "flush":
        db.flush.side_effect = SQLAlchemyError("flush failed")
    prefix = store.document_prefix(7, 9, 4)
    old = f"{prefix}/_revisions/{previous}" if previous else prefix
    old_piece = f"{old}/1/0001.md"
    old_manifest = store.toc_object_key(7, 9, 4, previous)
    objects = {old_piece: b"previous", old_manifest: json.dumps([{"key": old_piece}]).encode()}
    snapshot = objects.copy()
    scope = PackageRagScope(9, document_ids=[4], revisions={4: previous} if previous else {})
    pieces = [VibeflowPiece("1", "", "replacement", 1), VibeflowPiece("2", "", "last", 2)]

    def put(key: str, content: bytes, *_args: object) -> bool:
        if failure == "piece" and key.endswith("0002.md"):
            return False
        if failure == "manifest" and key.endswith(".json"):
            return False
        objects[key] = content
        return True

    def commit() -> None:
        assert objects[old_piece] == b"previous" and original.exists()
        assert store.load_package_manifest(7, scope) == [{"key": old_piece}]
        if document.status == "completed" and failure == "commit":
            raise SQLAlchemyError("lost acknowledgement")

    db.commit.side_effect = commit
    with (
        patch.object(publish, "build_vibeflow_pieces", return_value=pieces),
        patch.object(store, "oss_credentials_configured", return_value=True),
        patch.object(store, "_put_bytes", side_effect=put),
        patch.object(store, "read_object_text", side_effect=lambda key: objects[key].decode()),
        patch.object(
            store,
            "list_prefix",
            side_effect=lambda root: [{"key": key} for key in objects if key.startswith(root + "/")],
        ),
        patch.object(store, "delete_object", side_effect=lambda key: objects.pop(key, None)),
    ):
        if failure:
            expected = {
                "piece": ValueError,
                "manifest": ValueError,
                "superseded": StaleDataError,
                "flush": SQLAlchemyError,
                "commit": SQLAlchemyError,
            }
            with pytest.raises(expected[failure]):
                await publish.publish_personal_knowledge(db, 7, document, "replacement", [])
            assert original.is_file()
            assert store.load_package_manifest(7, scope) == [{"key": old_piece}]
            if failure != "commit":
                assert objects == snapshot
                return
            assert snapshot.items() <= objects.items()
        else:
            assert await publish.publish_personal_knowledge(db, 7, document, "replacement", [])
            assert not original.exists()
            assert old_piece not in objects and old_manifest not in objects
        assert document.doc_metadata
        scope.revisions[4] = document.doc_metadata["vibeflow_revision"]
        assert [objects[item["key"]] for item in store.load_package_manifest(7, scope)] == [b"replacement", b"last"]


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["partial", "short", "flush", "commit"])
async def test_text_upload_cleanup_respects_commit_boundary(tmp_path: Path, failure: str) -> None:
    """Discard incomplete bytes, but keep files when a commit might have succeeded."""
    db = AsyncMock(spec=AsyncSession)
    service = KnowledgePackageService(db, 7)
    service.ks.storage_dir = tmp_path
    result = MagicMock()
    result.scalars.return_value.all.return_value = []
    db.execute.return_value = result
    if failure == "flush":
        db.flush.side_effect = [None, SQLAlchemyError("flush failed")]
    if failure == "commit":
        db.commit.side_effect = SQLAlchemyError("uncertain commit")
    write = Path.write_bytes

    def write_source(path: Path, data: bytes) -> int:
        if failure == "partial":
            write(path, data[:2])
            raise OSError("disk full")
        if failure == "short":
            return write(path, data[:2])
        return write(path, data)

    with (
        patch.object(service.ks, "reserve_upload", return_value=1),
        patch.object(Path, "write_bytes", write_source),
        pytest.raises(OSError if failure in {"partial", "short"} else SQLAlchemyError),
    ):
        await service.add_text_source(9, "example", "Note")
    db.rollback.assert_awaited_once()
    files = list((tmp_path / "7").iterdir())
    if failure == "commit":
        db.commit.assert_awaited_once()
        assert len(files) == 1 and files[0].read_bytes() == b"example"
    else:
        db.commit.assert_not_awaited()
        assert not files
