"""Expert school bindings are per school and do not consume a home organization."""

from services.auth.expert_school_binding import (
    binding_user_ids_to_add,
    binding_user_ids_to_remove,
    bound_account_display_name,
    creator_should_auto_bind,
)


def test_adding_a_school_keeps_the_other_bindings() -> None:
    """Selecting an expert for this school does not drop their other schools."""
    current = {1, 2}
    desired = {2, 3}
    assert binding_user_ids_to_add(current, desired) == [3]
    assert binding_user_ids_to_remove(current, desired) == [1]


def test_clearing_this_school_does_not_invent_other_rows() -> None:
    """An empty save removes only the ids currently stored for this school."""
    assert binding_user_ids_to_remove({4, 9}, set()) == [4, 9]
    assert binding_user_ids_to_add(set(), {4}) == [4]


def test_expert_created_orgs_auto_bind() -> None:
    """Experts and regional experts auto-bind a school they create."""
    assert creator_should_auto_bind("expert")
    assert creator_should_auto_bind("regional_expert")
    assert not creator_should_auto_bind("teacher")
    assert not creator_should_auto_bind("superadmin")
    assert not creator_should_auto_bind(None)


def test_bound_account_display_name_falls_back_to_phone_then_id() -> None:
    """Org list labels stay visible when a bound expert has no display name."""
    assert bound_account_display_name("  李老师  ", "13800000001", 9) == "李老师"
    assert bound_account_display_name("  ", "13800000001", 9) == "13800000001"
    assert bound_account_display_name(None, None, 9) == "9"
