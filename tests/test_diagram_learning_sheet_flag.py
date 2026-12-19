"""Learning-sheet flags used by the diagram library list."""

from services.diagram.learning_sheet_flag import (
    list_items_missing_learning_sheet_field,
    spec_is_learning_sheet,
)


def test_spec_is_learning_sheet_reads_saved_flags() -> None:
    """Snake case and camel case flags both mark a learning sheet."""
    assert spec_is_learning_sheet({"is_learning_sheet": True}) is True
    assert spec_is_learning_sheet({"isLearningSheet": True}) is True
    assert spec_is_learning_sheet({"is_learning_sheet": False}) is False
    assert spec_is_learning_sheet({}) is False
    assert spec_is_learning_sheet(None) is False


def test_list_items_missing_learning_sheet_field() -> None:
    """A cached list without the flag is stale."""
    assert list_items_missing_learning_sheet_field([{"id": "a"}]) is True
    assert list_items_missing_learning_sheet_field([{"id": "a", "is_learning_sheet": False}]) is False
