"""Share-link permission rules that do not need a database."""

from services.diagram_shares.link_rules import (
    link_grants_edit,
    link_open_allowed,
    normalize_share_permission,
    share_link_token_ok,
)


def test_normalize_share_permission_accepts_known_values() -> None:
    """Only the five link permissions are stored."""
    assert normalize_share_permission("specified") == "specified"
    assert normalize_share_permission(" anyone_edit ") == "anyone_edit"
    assert normalize_share_permission("public") == ""


def test_share_link_token_rejects_short_or_ambiguous_values() -> None:
    """Tokens stay in the unambiguous alphabet used by the share panel."""
    assert share_link_token_ok("AbCdEfGh2345") is True
    assert share_link_token_ok("short") is False
    assert share_link_token_ok("OOOOOOOOOO") is False
    assert share_link_token_ok("IlIlIlIlIlIl") is False


def test_specified_link_needs_an_existing_grant() -> None:
    """A specified link opens for the owner or someone already listed."""
    assert link_open_allowed("specified", is_owner=True, already_granted=False, same_org=False) is True
    assert link_open_allowed("specified", is_owner=False, already_granted=True, same_org=False) is True
    assert link_open_allowed("specified", is_owner=False, already_granted=False, same_org=True) is False


def test_org_and_anyone_links_grant_the_matching_edit_flag() -> None:
    """School and anyone links open for the matching audience."""
    assert link_open_allowed("org_view", is_owner=False, already_granted=False, same_org=True) is True
    assert link_open_allowed("org_edit", is_owner=False, already_granted=False, same_org=False) is False
    assert link_open_allowed("anyone_view", is_owner=False, already_granted=False, same_org=False) is True
    assert link_grants_edit("org_edit") is True
    assert link_grants_edit("anyone_view") is False
