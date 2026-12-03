"""Shelf destination flags for seminar files and diagrams."""

import pytest

from services.features.mindmate_seminar.seminar_shelf import retained_shelf_flags, shelf_flags, shelf_title


def test_resource_shelf_is_listed_and_not_an_artifact() -> None:
    """资源 keeps the file in the shared folder."""
    assert shelf_flags("resource") == (True, False)


def test_artifact_shelf_stays_out_of_the_folder() -> None:
    """产物 stays out of the shared folder."""
    assert shelf_flags("artifact") == (False, True)


def test_diagram_keeps_the_other_shelf() -> None:
    """A conversation mind map can be 资源 and 产物 together."""
    assert retained_shelf_flags("resource", already_listed=False, already_artifact=True) == (True, True)
    assert retained_shelf_flags("artifact", already_listed=True, already_artifact=False) == (True, True)


def test_diagram_shelf_still_records_the_first_destination() -> None:
    """The first archive only sets the shelf that was chosen."""
    assert retained_shelf_flags("resource", already_listed=False, already_artifact=False) == (True, False)
    assert retained_shelf_flags("artifact", already_listed=False, already_artifact=False) == (False, True)


def test_unknown_shelf_is_rejected() -> None:
    """Only the two shelves are valid."""
    with pytest.raises(ValueError, match="file_type"):
        shelf_flags("chat")


def test_shelf_title_falls_back_and_caps_length() -> None:
    """Empty captions become MindGraph, long ones stay within the filename cap."""
    assert shelf_title("  ") == "MindGraph"
    assert len(shelf_title("图" * 200)) == 180
