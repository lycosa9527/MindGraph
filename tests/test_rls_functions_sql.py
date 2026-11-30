"""RLS function SQL helpers."""

from utils.db_rls.functions_sql import (
    build_grant_rls_functions_to_app_sql,
    rls_functions_upgrade_statements,
)
from utils.db_rls.policy_builder import (
    DIRECT_MESSAGE_EXPR,
    MINDMATE_COLLAB_LEGACY_MESSAGE_EXPR,
    MINDMATE_COLLAB_MESSAGE_CHECK,
    MINDMATE_COLLAB_MESSAGE_EXPR,
    USERS_EXPR,
)


def test_rls_functions_upgrade_includes_helpers():
    """Test rls functions upgrade includes helpers."""
    names = " ".join(rls_functions_upgrade_statements())
    assert "CREATE OR REPLACE FUNCTION rls_mode()" in names
    assert "CREATE OR REPLACE FUNCTION rls_org_visible(target_org_id bigint)" in names
    assert "CREATE OR REPLACE FUNCTION rls_panel_org_invited_by_actor(invited_by bigint)" in names
    assert "CREATE OR REPLACE FUNCTION rls_user_bound_to_org(target_user_id bigint, target_org_id bigint)" in names


def test_same_org_users_stays_on_membership():
    """Diagrams and knowledge stay on real organization membership.

    Expert bindings are not part of rls_same_org_users. That function is what
    rls_diagram_visible uses, so a school must not receive an expert's files.
    """
    same_org = next(
        statement for statement in rls_functions_upgrade_statements() if "FUNCTION rls_same_org_users" in statement
    )
    assert "organization_expert_bindings" not in same_org
    assert "rls_user_bound_to_org" not in same_org


def test_seminar_policies_use_the_visibility_function() -> None:
    """Shared seminar rows follow the invite list, not a member-table probe."""
    assert MINDMATE_COLLAB_MESSAGE_EXPR == ("rls_is_system_mode() OR rls_seminar_session_visible(session_id)")
    assert "mindmate_collab_sessions" in MINDMATE_COLLAB_LEGACY_MESSAGE_EXPR
    assert "rls_seminar_session_visible" not in MINDMATE_COLLAB_LEGACY_MESSAGE_EXPR


def test_seminar_message_check_requires_the_current_sender() -> None:
    """A teacher session may insert only rows that teacher sent."""
    assert MINDMATE_COLLAB_MESSAGE_CHECK == (
        "rls_is_system_mode() OR rls_platform_admin_only() "
        "OR (sender_user_id = rls_current_user_id() AND rls_seminar_session_visible(session_id))"
    )


def _function_sql(name: str) -> str:
    return next(statement for statement in rls_functions_upgrade_statements() if f"FUNCTION {name}(" in statement)


def test_users_policy_shows_bound_experts_without_opening_dms():
    """Teachers can read a bound expert's profile, not that expert's other DMs."""
    assert "rls_user_bound_to_org(id, rls_current_org_id())" in USERS_EXPR
    assert "rls_users_share_bound_org" in USERS_EXPR
    assert "rls_user_bound_to_org" not in DIRECT_MESSAGE_EXPR
    assert DIRECT_MESSAGE_EXPR == "rls_is_system_mode() OR rls_current_user_id() IN (sender_id, recipient_id)"


def test_platform_admin_needs_global_panel():
    """School admin and expert panel sessions are not platform admins."""
    body = _function_sql("rls_platform_admin_only")
    assert "rls_is_panel_mode() AND rls_panel_global_read()" in body
    assert "SELECT rls_is_panel_mode()\n" not in body


def test_org_visible_has_no_legacy_branch():
    """A scoped panel session sees its readable list, not every uninvited school."""
    assert "rls_panel_legacy_org_visible" not in " ".join(rls_functions_upgrade_statements())
    assert "rls_panel_legacy_org_visible" not in USERS_EXPR


def test_diagram_visible_is_owner_only_for_teachers():
    """Authenticated sessions fall through to false, not the same-school check."""
    body = _function_sql("rls_diagram_visible")
    assert "ELSE false" in body
    assert "rls_same_org_users" not in body


def test_grant_sql_targets_rls_helpers_only():
    """Test grant sql targets rls helpers only."""
    sql = build_grant_rls_functions_to_app_sql()
    assert "ALL FUNCTIONS IN SCHEMA public" not in sql
    assert "mindgraph_app" in sql
    assert "~ '^rls_'" in sql
