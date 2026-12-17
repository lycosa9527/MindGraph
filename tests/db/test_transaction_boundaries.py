"""Regression tests for side effects around database commits."""

from io import BytesIO
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException, UploadFile
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy import inspect
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm.attributes import set_committed_value

from models.domain.auth import Organization, User
from models.domain.knowledge_space import KnowledgeDocument
from routers.auth import avatar_image
from routers.auth.admin import organizations
from services.knowledge.document_processing import extract_and_clean_text


@pytest.mark.asyncio
async def test_org_delete_rollback_preserves_cache_and_files() -> None:
    """A late constraint failure must not evict users or remove stored avatars."""
    org_result, users_result = MagicMock(), MagicMock()
    org_result.scalar_one_or_none.return_value = Organization(id=3, code="TEST", invitation_code="OLD")
    users_result.scalars.return_value.all.return_value = [User(id=7, phone="1001")]
    db = AsyncMock()
    db.execute.side_effect = [org_result, users_result]
    db.commit.side_effect = SQLAlchemyError("constraint failed")
    with (
        patch.object(organizations, "delete_user_fk_dependent_rows"),
        patch.object(organizations, "evict_deleted_user") as evict,
        patch.object(organizations.org_cache, "invalidate") as invalidate,
        patch.object(organizations, "purge_org_mindmate_avatar_storage") as purge,
        pytest.raises(HTTPException) as error,
    ):
        await organizations.delete_organization_admin(3, MagicMock(), MagicMock(), db, "en", delete_users=True)
    assert error.value.status_code == 500
    db.rollback.assert_awaited_once()
    evict.assert_not_called()
    invalidate.assert_not_called()
    purge.assert_not_called()


@pytest.mark.asyncio
async def test_avatar_redis_error_does_not_undo_commit() -> None:
    """A successful photo update stays successful if cache publication fails."""
    result = MagicMock()
    user = User(id=7, phone="1002", avatar="old")
    result.scalar_one_or_none.return_value = user
    db = AsyncMock()
    db.execute.return_value = result
    with (
        patch.object(avatar_image, "avatar_photos_enabled", return_value=True),
        patch.object(avatar_image, "publish_user_avatar_png", return_value="new"),
        patch.object(avatar_image.user_cache, "invalidate", side_effect=RedisConnectionError("offline")),
        patch.object(avatar_image, "release_replaced_avatar") as release,
    ):
        response = await avatar_image.upload_user_avatar_image(UploadFile(BytesIO(b"photo")), user, db)
    assert response == {"avatar": "new"}
    db.commit.assert_awaited_once()
    db.rollback.assert_not_awaited()
    db.refresh.assert_not_awaited()
    release.assert_called_once_with("old", "new")


@pytest.mark.asyncio
async def test_extraction_tracks_jsonb_changes_without_mutating_original() -> None:
    """The caller's next transaction must include new and preexisting metadata."""
    document = KnowledgeDocument(file_path="sample.txt", file_type="text/plain")
    previous = {"folder": "demo"}
    set_committed_value(document, "doc_metadata", previous)
    processor, cleaner = MagicMock(), MagicMock()
    processor.extract_text.return_value = ["first", "second"]
    processor.detect_language.return_value = "en"
    processor.extract_metadata.return_value = {"pages": 2}
    cleaner.clean.return_value = "clean"
    assert await extract_and_clean_text(processor, cleaner, document, None) == ("clean", None, [])
    processor.extract_text.assert_called_once_with("sample.txt", "text/plain")
    cleaner.clean.assert_called_once_with("first\nsecond", remove_extra_spaces=True, remove_urls_emails=False)
    assert document.language == "en"
    assert previous == {"folder": "demo"}
    assert document.doc_metadata == {"folder": "demo", "pages": 2}
    assert inspect(document).attrs.doc_metadata.history.has_changes()
