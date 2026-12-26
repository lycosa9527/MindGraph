"""Library membership flag used by the diagram library list."""

from services.diagram.library_saved_flag import list_items_missing_library_saved_field


def test_list_items_missing_library_saved_field() -> None:
    """A cached list without the flag is stale."""
    assert list_items_missing_library_saved_field([{"id": "a"}]) is True
    assert list_items_missing_library_saved_field([{"id": "a", "library_saved_at": None}]) is False
