"""Duplicate title suffix and folder placement."""

from unittest.mock import AsyncMock

import pytest

from services.redis.cache.redis_diagram_cache import RedisDiagramCache, duplicated_diagram_title


def test_duplicated_diagram_title_uses_chinese_suffix() -> None:
    """Chinese UI languages append 副本."""
    assert duplicated_diagram_title("导图", "zh") == "导图 副本"
    assert duplicated_diagram_title("導圖", "zh-tw") == "導圖 副本"


def test_duplicated_diagram_title_uses_english_suffix() -> None:
    """Other languages keep the existing (Copy) suffix."""
    assert duplicated_diagram_title("Map", "en") == "Map (Copy)"
    assert duplicated_diagram_title("Map") == "Map (Copy)"


def test_duplicated_diagram_title_truncates_to_column_limit() -> None:
    """Copy titles stay within the 200-character column."""
    title = "x" * 200
    copied = duplicated_diagram_title(title, "en")
    assert len(copied) == 200
    assert copied.endswith("...")


@pytest.mark.asyncio
async def test_duplicate_diagram_keeps_archive_folder() -> None:
    """A filed diagram stays in the same folder after duplicate."""
    cache = RedisDiagramCache()
    cache.get_diagram = AsyncMock(
        return_value={
            "id": "diag-1",
            "title": "Map",
            "diagram_type": "mind_map",
            "spec": {"topic": "root"},
            "language": "zh",
            "thumbnail": None,
            "folder_id": "folder-2",
        }
    )
    cache.save_diagram = AsyncMock(return_value=(True, "diag-copy", None))
    cache.move_diagram_to_folder = AsyncMock(return_value=(True, None))

    success, new_id, error = await cache.duplicate_diagram(7, "diag-1", language="zh")

    assert success is True
    assert new_id == "diag-copy"
    assert error is None
    cache.save_diagram.assert_awaited_once()
    save_call = cache.save_diagram.await_args
    assert save_call is not None
    assert save_call.kwargs["title"] == "Map 副本"
    cache.move_diagram_to_folder.assert_awaited_once_with(7, "diag-copy", "folder-2", None)
