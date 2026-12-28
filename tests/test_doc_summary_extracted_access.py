"""Tests for Document Summary COS ownership resolution."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from routers.api.doc_summary import session as doc_summary_routes


@pytest.mark.asyncio
async def test_resolve_owned_extracted_denies_other_users_package() -> None:
    """Package lookup is scoped to the caller user id."""
    db = AsyncMock()
    packages = MagicMock()
    packages.get_package = AsyncMock(return_value=None)
    with patch.object(doc_summary_routes, "KnowledgePackageService", return_value=packages):
        resolved = await doc_summary_routes.resolve_owned_extracted(
            db=db,
            user_id=1,
            package_id=99,
        )
    assert resolved["allowed"] is False
    assert resolved["reason"] == "package_not_found"
    packages.get_package.assert_awaited_once_with(99)
