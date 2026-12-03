"""
Generate ENABLE ROW LEVEL SECURITY + policies per table group.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from utils.db_rls.gap_policies import iter_gap_table_policies
from utils.db_rls.split_policies import iter_split_policies, split_policy_tables


def _public_table_exists(table: str) -> bool:
    """True when this database already has ``table``.

    Revisions 0044–0046 apply the live policy catalog. Tables added in later
    revisions are missing on upgraded databases; those revisions install RLS
    themselves after CREATE TABLE.
    """
    return bool(sa.inspect(op.get_bind()).has_table(table))


def _enable_force(table: str) -> None:
    if not _public_table_exists(table):
        return
    op.execute(sa.text(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY'))
    op.execute(sa.text(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY'))


def _drop_policy(table: str, name: str) -> None:
    if not _public_table_exists(table):
        return
    op.execute(sa.text(f'DROP POLICY IF EXISTS "{name}" ON "{table}"'))


def _create_all_policy(table: str, name: str, using_expr: str, check_expr: str | None = None) -> None:
    if not _public_table_exists(table):
        return
    check_sql = check_expr if check_expr is not None else using_expr
    _drop_policy(table, name)
    op.execute(sa.text(f'CREATE POLICY "{name}" ON "{table}" FOR ALL USING ({using_expr}) WITH CHECK ({check_sql})'))


# Group A — user_id column (or diagram/knowledge helpers)
USER_OWNED_EXPR = "rls_diagram_visible(user_id)"
DEVICE_EXPR = "(student_id IS NULL AND rls_platform_admin_only()) OR rls_diagram_visible(student_id)"
CANVAS_INPUT_DEVICE_EXPR = (
    "rls_platform_admin_only() OR ("
    "rls_current_user_id() IS NOT NULL AND "
    "device_id = rls_setting_text('app.canvas_device_id'))"
)
CLIENT_SHELL_DEVICE_EXPR = (
    "rls_platform_admin_only() OR ("
    "rls_current_user_id() IS NOT NULL AND "
    "device_id = rls_setting_text('app.client_shell_device_id'))"
)
# Login and usage events. Panel and system read across users; a teacher session
# reads only its own rows.
USER_ACTIVITY_LOG_TABLE = "user_activity_log"
USER_ACTIVITY_LOG_EXPR = (
    "rls_is_system_mode() "
    "OR (rls_is_panel_mode() AND rls_diagram_visible(user_id)) "
    "OR (NOT rls_is_deny_mode() AND user_id = rls_current_user_id())"
)
USER_OWNED_TABLES = [
    "diagram_snapshots",
    "knowledge_spaces",
    "pinned_conversations",
    "user_api_tokens",
    "user_usage_stats",
    "user_usage_activities",
    "kitty_one_sentence_sessions",
    "kitty_one_sentence_turns",
    "library_bookmarks",
    "market_orders",
    "market_entitlements",
    "market_subscriptions",
]

MARKET_CHILD_TABLES = [
    (
        "market_payments",
        ("EXISTS (SELECT 1 FROM market_orders mo WHERE mo.id = order_id AND rls_diagram_visible(mo.user_id))"),
    ),
]

GEWE_TABLES = [
    "gewe_messages",
    "gewe_contacts",
    "gewe_group_members",
]
GEWE_EXPR = "rls_platform_admin_only()"

_DM_PARTY = "rls_current_user_id() IN ({sender}, {recipient})"
DIRECT_MESSAGE_EXPR = "rls_is_system_mode() OR " + _DM_PARTY.format(sender="sender_id", recipient="recipient_id")
COMMUNITY_POST_WRITE = "author_id = rls_current_user_id() OR rls_is_panel_mode() OR rls_is_system_mode()"

KNOWLEDGE_DOCUMENT_EXPR = "rls_knowledge_document_visible(id)"
KNOWLEDGE_SPACE_CHILD_TABLES = [
    ("knowledge_documents", "rls_knowledge_space_visible(space_id)"),
    ("document_chunks", "rls_knowledge_document_visible(document_id)"),
    (
        "chunk_attachments",
        (
            "EXISTS (SELECT 1 FROM document_chunks dc "
            "WHERE dc.id = chunk_id AND rls_knowledge_document_visible(dc.document_id))"
        ),
    ),
    (
        "child_chunks",
        (
            "EXISTS (SELECT 1 FROM document_chunks dc "
            "WHERE dc.id = parent_chunk_id AND rls_knowledge_document_visible(dc.document_id))"
        ),
    ),
    ("document_batches", "rls_diagram_visible(user_id)"),
    ("document_versions", "rls_knowledge_document_visible(document_id)"),
]

# Leftover DebateVerse table. Kept out of USER_OWNED_TABLES because there is
# no ORM model; historical migrations still apply the same user-owned policy.
DEBATE_SESSION_TABLES = [
    "debate_sessions",
]

DEBATE_CHILD_TABLES = [
    (
        "debate_participants",
        ("EXISTS (SELECT 1 FROM debate_sessions ds WHERE ds.id = session_id AND rls_diagram_visible(ds.user_id))"),
    ),
    (
        "debate_messages",
        ("EXISTS (SELECT 1 FROM debate_sessions ds WHERE ds.id = session_id AND rls_diagram_visible(ds.user_id))"),
    ),
    (
        "debate_judgments",
        ("EXISTS (SELECT 1 FROM debate_sessions ds WHERE ds.id = session_id AND rls_diagram_visible(ds.user_id))"),
    ),
]

_MAITE_SESSION_VISIBLE = (
    "EXISTS (SELECT 1 FROM maite_inquiry_sessions s WHERE s.id = session_id AND rls_diagram_visible(s.user_id))"
)
_MAITE_PROBLEM_VISIBLE = (
    "EXISTS (SELECT 1 FROM maite_problems p WHERE p.id = problem_id AND rls_diagram_visible(p.user_id))"
)

MAITE_CHILD_TABLES = [
    ("maite_decompose_submissions", _MAITE_SESSION_VISIBLE),
    ("maite_diagnosis_results", _MAITE_SESSION_VISIBLE),
    ("maite_remedy_tasks", _MAITE_SESSION_VISIBLE),
    ("maite_variant_tasks", _MAITE_SESSION_VISIBLE),
    ("maite_self_assessments", _MAITE_SESSION_VISIBLE),
    ("maite_problem_analyses", _MAITE_PROBLEM_VISIBLE),
    ("maite_session_reports", _MAITE_SESSION_VISIBLE),
]

MAITE_TASK_REFERENCE_EXPR = (
    "("
    "EXISTS ("
    "SELECT 1 FROM maite_variant_tasks vt "
    "JOIN maite_inquiry_sessions s ON s.id = vt.session_id "
    "WHERE maite_task_references.task_kind = 'variant' "
    "AND maite_task_references.task_id = vt.id "
    "AND rls_diagram_visible(s.user_id)"
    ") OR EXISTS ("
    "SELECT 1 FROM maite_remedy_tasks rt "
    "JOIN maite_inquiry_sessions s ON s.id = rt.session_id "
    "WHERE maite_task_references.task_kind = 'remedy' "
    "AND maite_task_references.task_id = rt.id "
    "AND rls_diagram_visible(s.user_id)"
    ") OR rls_is_system_mode()"
    ")"
)

# Group B — organization_id
ORG_TABLES = [
    "token_usage",
    "mindbot_usage_events",
    "organization_mindbot_configs",
    "shared_diagrams",
    "feature_access_org_grants",
]

SHARED_DIAGRAM_CHILD = [
    (
        "shared_diagram_likes",
        "EXISTS (SELECT 1 FROM shared_diagrams sd WHERE sd.id = diagram_id AND rls_org_visible(sd.organization_id))",
    ),
    (
        "shared_diagram_comments",
        "EXISTS (SELECT 1 FROM shared_diagrams sd WHERE sd.id = diagram_id AND rls_org_visible(sd.organization_id))",
    ),
]

ORG_EXPR = "rls_org_visible(organization_id)"
# Teachers see their own usage rows; school totals are for panel and the data center.
TOKEN_USAGE_EXPR = (
    "rls_is_system_mode() OR rls_is_dashboard_mode() "
    "OR ((rls_is_panel_mode() OR rls_is_mindbot_service_mode()) AND rls_org_visible(organization_id)) "
    "OR (NOT rls_is_deny_mode() AND user_id IS NOT NULL AND user_id = rls_current_user_id())"
)
# Rows hold the school's DingTalk and Dify secrets. Teachers never read them.
MINDBOT_CONFIG_EXPR = (
    "rls_platform_admin_only() "
    "OR (rls_is_mindbot_service_mode() AND rls_org_visible(organization_id)) "
    "OR rls_mindbot_callback_token_visible(public_callback_token)"
)
MINDBOT_USAGE_EXPR = "rls_org_visible(organization_id)"

WORKSHOP_ROOT = "chat_channels"
WORKSHOP_CHANNEL_EXPR = "rls_chat_channel_visible(organization_id)"
WORKSHOP_VIA_CHANNEL = (
    "EXISTS (SELECT 1 FROM chat_channels c WHERE c.id = channel_id AND rls_chat_channel_visible(c.organization_id))"
)
WORKSHOP_MESSAGE_EXPR = WORKSHOP_VIA_CHANNEL
WORKSHOP_REACTION_EXPR = (
    "EXISTS (SELECT 1 FROM chat_messages m "
    "JOIN chat_channels c ON c.id = m.channel_id "
    "WHERE m.id = message_id AND rls_chat_channel_visible(c.organization_id))"
)
_OWN_ROW = "(user_id = rls_current_user_id() OR rls_is_system_mode())"
WORKSHOP_STAR_EXPR = f"{_OWN_ROW} AND {WORKSHOP_REACTION_EXPR}"
WORKSHOP_TOPIC_PREF_EXPR = (
    f"{_OWN_ROW} AND EXISTS ("
    "SELECT 1 FROM chat_topics t "
    "JOIN chat_channels c ON c.id = t.channel_id "
    "WHERE t.id = topic_id AND rls_chat_channel_visible(c.organization_id)"
    ")"
)
WORKSHOP_ATTACHMENT_EXPR = (
    "rls_is_system_mode() OR ("
    "message_id IS NOT NULL AND EXISTS ("
    "SELECT 1 FROM chat_messages m "
    "JOIN chat_channels c ON c.id = m.channel_id "
    "WHERE m.id = message_id AND rls_chat_channel_visible(c.organization_id)"
    ")"
    ") OR ("
    "dm_id IS NOT NULL AND EXISTS ("
    "SELECT 1 FROM direct_messages d "
    "WHERE d.id = dm_id AND " + _DM_PARTY.format(sender="d.sender_id", recipient="d.recipient_id") + ")"
    ") OR ("
    "message_id IS NULL AND dm_id IS NULL AND uploader_id = rls_current_user_id()"
    ")"
)
WORKSHOP_CHILD = [
    ("channel_members", WORKSHOP_VIA_CHANNEL),
    ("chat_topics", WORKSHOP_VIA_CHANNEL),
    ("chat_messages", WORKSHOP_MESSAGE_EXPR),
    ("direct_messages", DIRECT_MESSAGE_EXPR),
    ("message_reactions", WORKSHOP_REACTION_EXPR),
    ("starred_messages", WORKSHOP_STAR_EXPR),
    ("file_attachments", WORKSHOP_ATTACHMENT_EXPR),
    ("user_topic_preferences", WORKSHOP_TOPIC_PREF_EXPR),
]

# Installed by rev_0159, before rls_seminar_session_visible. Fresh upgrades still
# run 0159 against these strings. rev_0161 replaces them.
_SESSION_EXPR_0159 = (
    "owner_user_id = rls_current_user_id() "
    "OR (visibility = 'network' AND rls_community_read_allowed()) "
    "OR (organization_id IS NOT NULL AND rls_org_visible(organization_id)) "
    "OR rls_user_bound_to_org(owner_user_id, rls_current_org_id()) "
    "OR rls_platform_admin_only() "
    "OR rls_is_system_mode()"
)
_SESSION_CHECK_0159 = "owner_user_id = rls_current_user_id() OR rls_is_system_mode() OR rls_platform_admin_only()"
_MESSAGE_EXPR_0159 = (
    "EXISTS (SELECT 1 FROM mindmate_seminar_sessions s WHERE s.id = session_id AND ("
    "s.owner_user_id = rls_current_user_id() "
    "OR (s.visibility = 'network' AND rls_community_read_allowed()) "
    "OR (s.organization_id IS NOT NULL AND rls_org_visible(s.organization_id)) "
    "OR rls_user_bound_to_org(s.owner_user_id, rls_current_org_id()) "
    "OR rls_platform_admin_only() "
    "OR rls_is_system_mode()"
    ")) AND (sender_user_id = rls_current_user_id() OR role = 'assistant' OR rls_is_system_mode())"
)
_READ_EXPR_0159 = (
    "EXISTS (SELECT 1 FROM mindmate_seminar_sessions s WHERE s.id = session_id AND ("
    "s.owner_user_id = rls_current_user_id() "
    "OR (s.visibility = 'network' AND rls_community_read_allowed()) "
    "OR (s.organization_id IS NOT NULL AND rls_org_visible(s.organization_id)) "
    "OR rls_user_bound_to_org(s.owner_user_id, rls_current_org_id()) "
    "OR rls_platform_admin_only() "
    "OR rls_is_system_mode()"
    "))"
)
_READ_CHECK_0159 = _READ_EXPR_0159 + " AND (user_id = rls_current_user_id() OR rls_is_system_mode())"
MINDMATE_COLLAB_SESSION_EXPR = "rls_seminar_session_visible(id)"
MINDMATE_COLLAB_SESSION_CHECK = _SESSION_CHECK_0159
MINDMATE_COLLAB_MESSAGE_EXPR = "rls_is_system_mode() OR rls_seminar_session_visible(session_id)"
MINDMATE_COLLAB_MESSAGE_CHECK = (
    "rls_is_system_mode() OR rls_platform_admin_only() "
    "OR (sender_user_id = rls_current_user_id() AND rls_seminar_session_visible(session_id))"
)
MINDMATE_COLLAB_READ_EXPR = "rls_is_system_mode() OR rls_seminar_session_visible(session_id)"
MINDMATE_COLLAB_READ_CHECK = (
    MINDMATE_COLLAB_READ_EXPR + " AND (user_id = rls_current_user_id() OR rls_is_system_mode())"
)
# Applied by rev_0146 only. Do not add this table to MINDMATE_COLLAB_TABLES:
# rev_0077 alters every table in that list, and this table does not exist yet then.
MINDMATE_COLLAB_MEMBER_EXPR = "user_id = rls_current_user_id() OR rls_is_system_mode() OR rls_platform_admin_only()"
MINDMATE_COLLAB_MEMBER_CHECK = MINDMATE_COLLAB_MEMBER_EXPR
# Shelf files are created after rev_0077. rev_0156 installs the frozen copy.
# rev_0161 replaces it with rls_seminar_session_visible, which can see every
# invited seat. A member-table NOT EXISTS cannot: member RLS hides other rows.
_FILE_EXPR_0159 = (
    "rls_is_system_mode() OR rls_platform_admin_only() OR ("
    "EXISTS (SELECT 1 FROM mindmate_seminar_sessions s WHERE s.id = session_id AND ("
    "s.owner_user_id = rls_current_user_id() "
    "OR (s.visibility = 'network' AND rls_community_read_allowed()) "
    "OR (s.organization_id IS NOT NULL AND rls_org_visible(s.organization_id)) "
    "OR rls_user_bound_to_org(s.owner_user_id, rls_current_org_id()) "
    "OR rls_platform_admin_only() "
    "OR rls_is_system_mode()"
    ")) AND ("
    "EXISTS (SELECT 1 FROM mindmate_seminar_members m "
    "WHERE m.session_id = session_id AND m.user_id = rls_current_user_id()) "
    "OR EXISTS (SELECT 1 FROM mindmate_seminar_sessions s "
    "WHERE s.id = session_id AND s.owner_user_id = rls_current_user_id())"
    "))"
)
_FILE_CHECK_0159 = (
    "("
    + _FILE_EXPR_0159
    + ") AND (uploader_user_id = rls_current_user_id() OR rls_is_system_mode() OR rls_platform_admin_only())"
)
MINDMATE_COLLAB_FILE_EXPR = (
    "rls_is_system_mode() OR rls_platform_admin_only() OR rls_seminar_session_visible(session_id)"
)
MINDMATE_COLLAB_FILE_CHECK = (
    "("
    + MINDMATE_COLLAB_FILE_EXPR
    + ") AND (uploader_user_id = rls_current_user_id() OR rls_is_system_mode() OR rls_platform_admin_only())"
)
MINDMATE_COLLAB_HIGHLIGHT_EXPR = MINDMATE_COLLAB_FILE_EXPR
MINDMATE_COLLAB_HIGHLIGHT_CHECK = (
    "("
    + MINDMATE_COLLAB_HIGHLIGHT_EXPR
    + ") AND (created_by_user_id = rls_current_user_id() OR rls_is_system_mode() OR rls_platform_admin_only())"
)
# A kept minutes card is private. Other people in the room do not read it.
MINDMATE_COLLAB_MINUTES_DRAFT_EXPR = (
    "rls_is_system_mode() OR (user_id = rls_current_user_id() AND rls_seminar_session_visible(session_id))"
)
MINDMATE_COLLAB_TABLES = [
    ("mindmate_seminar_sessions", MINDMATE_COLLAB_SESSION_EXPR, MINDMATE_COLLAB_SESSION_CHECK),
    ("mindmate_seminar_messages", MINDMATE_COLLAB_MESSAGE_EXPR, MINDMATE_COLLAB_MESSAGE_CHECK),
    ("mindmate_seminar_read_cursors", MINDMATE_COLLAB_READ_EXPR, MINDMATE_COLLAB_READ_CHECK),
]
MINDMATE_SEMINAR_TABLES_BEFORE_VISIBILITY = [
    ("mindmate_seminar_sessions", _SESSION_EXPR_0159, _SESSION_CHECK_0159),
    ("mindmate_seminar_messages", _MESSAGE_EXPR_0159, _MESSAGE_EXPR_0159),
    ("mindmate_seminar_read_cursors", _READ_EXPR_0159, _READ_CHECK_0159),
]
MINDMATE_SEMINAR_FILE_EXPR_BEFORE_VISIBILITY = _FILE_EXPR_0159
MINDMATE_SEMINAR_FILE_CHECK_BEFORE_VISIBILITY = _FILE_CHECK_0159


def _legacy_collab_name(value: str) -> str:
    """Table names revisions 0077–0158 created. rev_0159 renames them."""
    return value.replace("mindmate_seminar_", "mindmate_collab_")


MINDMATE_COLLAB_LEGACY_SESSION_EXPR = _legacy_collab_name(_SESSION_EXPR_0159)
MINDMATE_COLLAB_LEGACY_SESSION_CHECK = _legacy_collab_name(_SESSION_CHECK_0159)
MINDMATE_COLLAB_LEGACY_MESSAGE_EXPR = _legacy_collab_name(_MESSAGE_EXPR_0159)
MINDMATE_COLLAB_LEGACY_READ_EXPR = _legacy_collab_name(_READ_EXPR_0159)
MINDMATE_COLLAB_LEGACY_READ_CHECK = _legacy_collab_name(_READ_CHECK_0159)
MINDMATE_COLLAB_LEGACY_FILE_EXPR = _legacy_collab_name(_FILE_EXPR_0159)
MINDMATE_COLLAB_LEGACY_FILE_CHECK = _legacy_collab_name(_FILE_CHECK_0159)
MINDMATE_COLLAB_LEGACY_TABLES = [
    ("mindmate_collab_sessions", MINDMATE_COLLAB_LEGACY_SESSION_EXPR, MINDMATE_COLLAB_LEGACY_SESSION_CHECK),
    ("mindmate_collab_messages", MINDMATE_COLLAB_LEGACY_MESSAGE_EXPR, MINDMATE_COLLAB_LEGACY_MESSAGE_EXPR),
    ("mindmate_collab_read_cursors", MINDMATE_COLLAB_LEGACY_READ_EXPR, MINDMATE_COLLAB_LEGACY_READ_CHECK),
]

# Group C — users: id is NULL on INSERT; panel school managers set organization_id on the new row.
# Bound experts are readable as people (roster, message sender). This stays off
# rls_user_visible, which other policies use as "same school".
USERS_EXPR = (
    "rls_user_visible(id) "
    "OR (rls_is_panel_mode() AND organization_id IS NOT NULL AND rls_org_visible(organization_id)) "
    "OR (NOT rls_is_deny_mode() AND ("
    "rls_user_bound_to_org(id, rls_current_org_id()) "
    "OR rls_user_bound_to_org(rls_current_user_id(), organization_id) "
    "OR rls_users_share_bound_org(rls_current_user_id(), id)"
    "))"
)
ORGS_EXPR = (
    "(rls_mode() = 'public' AND rls_allow_public_org_list()) "
    "OR rls_org_visible(id) "
    "OR rls_panel_org_invited_by_actor(invited_by_user_id)"
)

# Group D
COMMUNITY_READ = "rls_community_read_allowed()"
COMMUNITY_WRITE = "user_id = rls_current_user_id() OR rls_is_panel_mode() OR rls_is_system_mode()"
LIBRARY_DOC_READ = "rls_community_read_allowed()"
LIBRARY_DOC_WRITE = "rls_platform_admin_only()"
DANMAKU_WRITE = "user_id = rls_current_user_id() OR rls_platform_admin_only()"
NOTIFICATION_DISMISSED_EXPR = "user_id = rls_current_user_id() OR rls_platform_admin_only()"

# Group E
PLATFORM_ADMIN = "rls_platform_admin_only()"

# Learning Space — school isolation (organization_id) plus participant fallbacks
# so imported learners/assistants whose account org differs still work.
# Do not use rls_org_visible() here: its panel legacy branch shows every
# uninvited org to non-expert panel users and would leak across schools.
_LS_SELF = "(SELECT rls_current_user_id())"
LEARNING_ORG_VISIBLE = (
    "rls_is_system_mode() "
    "OR (rls_is_panel_mode() AND ("
    "rls_panel_global_read() "
    "OR rls_org_id_in_readable_list(organization_id) "
    "OR organization_id = rls_current_org_id()"
    ")) "
    "OR (NOT rls_is_panel_mode() AND rls_org_visible(organization_id))"
)
LEARNING_PILOT_EXPR = f"{LEARNING_ORG_VISIBLE} OR teacher_user_id = rls_current_user_id()"
LEARNING_CLASS_EXPR = (
    f"{LEARNING_ORG_VISIBLE} "
    "OR teacher_user_id = rls_current_user_id() "
    f"OR EXISTS (SELECT 1 FROM users u WHERE u.id = {_LS_SELF} "
    "AND u.learning_class_id = learning_classes.id) "
    f"OR EXISTS (SELECT 1 FROM learning_class_memberships m "
    f"WHERE m.class_id = learning_classes.id AND m.user_id = {_LS_SELF})"
)
LEARNING_MEMBERSHIP_EXPR = f"{LEARNING_ORG_VISIBLE} OR user_id = rls_current_user_id()"
LEARNING_ASSIGNMENT_EXPR = (
    f"{LEARNING_ORG_VISIBLE} "
    "OR created_by = rls_current_user_id() "
    f"OR EXISTS (SELECT 1 FROM users u WHERE u.id = {_LS_SELF} "
    "AND u.learning_class_id = learning_assignments.class_id) "
    f"OR EXISTS (SELECT 1 FROM learning_class_memberships m "
    f"WHERE m.class_id = learning_assignments.class_id AND m.user_id = {_LS_SELF})"
)
LEARNING_SUBMISSION_EXPR = (
    f"{LEARNING_ORG_VISIBLE} "
    "OR student_user_id = rls_current_user_id() "
    f"OR EXISTS (SELECT 1 FROM learning_assignments a "
    f"WHERE a.id = assignment_id AND a.created_by = {_LS_SELF}) "
    f"OR EXISTS (SELECT 1 FROM learning_assignments a "
    f"JOIN learning_class_memberships m ON m.class_id = a.class_id "
    f"WHERE a.id = assignment_id AND m.user_id = {_LS_SELF})"
)
GLASSES_SHEET_EXPR = f"{LEARNING_ORG_VISIBLE} OR owner_user_id = rls_current_user_id()"
LEARNING_SPACE_POLICIES = (
    ("learning_pilot_teachers", LEARNING_PILOT_EXPR),
    ("learning_classes", LEARNING_CLASS_EXPR),
    ("learning_class_memberships", LEARNING_MEMBERSHIP_EXPR),
    ("learning_assignments", LEARNING_ASSIGNMENT_EXPR),
    ("learning_submissions", LEARNING_SUBMISSION_EXPR),
    ("learning_sheet_tokens", GLASSES_SHEET_EXPR),
    ("learning_sheet_captures", GLASSES_SHEET_EXPR),
    ("learning_sheet_copies", GLASSES_SHEET_EXPR),
    ("glasses_wearer_binds", GLASSES_SHEET_EXPR),
)


def upgrade_learning_space_policies() -> None:
    """Replace the 0121/0124 any-authenticated policies with school isolation."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    for table, expr in LEARNING_SPACE_POLICIES:
        if not inspector.has_table(table):
            continue
        _enable_force(table)
        for suffix in ("select", "write", "update", "delete", "tenant"):
            _drop_policy(table, f"{table}_{suffix}")
        _create_all_policy(table, f"{table}_tenant", expr)


def upgrade_devices_policy() -> None:
    """devices use student_id, not user_id."""
    _enable_force("devices")
    _create_all_policy("devices", "devices_tenant", DEVICE_EXPR)


def upgrade_gewe_policies() -> None:
    """Gewe tables are keyed by app_id; admin/system paths only (no user_id column)."""
    for table in GEWE_TABLES:
        _enable_force(table)
        _create_all_policy(table, f"{table}_tenant", GEWE_EXPR)


def upgrade_group_a() -> None:
    """Enable RLS on user-owned, device, Gewe, and child-resource tables.

    Revision 0044 calls this against the live catalog. Tables added later
    (``user_usage_activities``, kitty sessions and turns) are absent on
    upgraded databases and are skipped; revisions 0061, 0079, and 0081
    install their policies after CREATE TABLE.
    """
    for table in USER_OWNED_TABLES + DEBATE_SESSION_TABLES:
        _enable_force(table)
        _create_all_policy(table, f"{table}_tenant", USER_OWNED_EXPR)
    _enable_force(USER_ACTIVITY_LOG_TABLE)
    _create_all_policy(USER_ACTIVITY_LOG_TABLE, f"{USER_ACTIVITY_LOG_TABLE}_tenant", USER_ACTIVITY_LOG_EXPR)
    upgrade_devices_policy()
    upgrade_gewe_policies()
    for table, expr in KNOWLEDGE_SPACE_CHILD_TABLES:
        _enable_force(table)
        _create_all_policy(table, f"{table}_tenant", expr)
    for table, expr in DEBATE_CHILD_TABLES:
        _enable_force(table)
        _create_all_policy(table, f"{table}_tenant", expr)
    for table, expr in MARKET_CHILD_TABLES:
        _enable_force(table)
        _create_all_policy(table, f"{table}_tenant", expr)


def upgrade_mindmate_seminar_policies() -> None:
    """MindMate seminar sessions, messages, and read cursors."""
    for table, using_expr, check_expr in MINDMATE_COLLAB_TABLES:
        _enable_force(table)
        _create_all_policy(table, f"{table}_tenant", using_expr, check_expr)


def upgrade_group_b() -> None:
    """Enable RLS on organization, shared-diagram, and workshop tables.

    Revision 0045 calls this against the live catalog and skips relations
    that do not exist yet.
    """
    for table in ORG_TABLES:
        _enable_force(table)
        _create_all_policy(table, f"{table}_tenant", _org_table_expr(table))
    for table, expr in SHARED_DIAGRAM_CHILD:
        _enable_force(table)
        _create_all_policy(table, f"{table}_tenant", expr)
    _enable_force(WORKSHOP_ROOT)
    _create_all_policy(WORKSHOP_ROOT, "chat_channels_tenant", WORKSHOP_CHANNEL_EXPR)
    for table, expr in WORKSHOP_CHILD:
        _enable_force(table)
        _create_all_policy(table, f"{table}_tenant", expr)


def upgrade_group_cde() -> None:
    """Enable RLS on users, organizations, community, library, and admin tables.

    Revision 0046 calls this against the live catalog and skips relations
    that do not exist yet.
    """
    _enable_force("users")
    _create_all_policy("users", "users_tenant", USERS_EXPR)
    _enable_force("organizations")
    _create_all_policy("organizations", "organizations_tenant", ORGS_EXPR)

    community_tables = [
        ("community_posts", COMMUNITY_READ, COMMUNITY_POST_WRITE),
        ("community_post_likes", COMMUNITY_READ, COMMUNITY_WRITE),
        ("community_post_comments", COMMUNITY_READ, COMMUNITY_WRITE),
    ]
    for table, read_expr, write_expr in community_tables:
        if not _public_table_exists(table):
            continue
        _enable_force(table)
        op.execute(sa.text(f'CREATE POLICY "{table}_select" ON "{table}" FOR SELECT USING ({read_expr})'))
        op.execute(sa.text(f'CREATE POLICY "{table}_write" ON "{table}" FOR INSERT WITH CHECK ({write_expr})'))
        op.execute(
            sa.text(
                f'CREATE POLICY "{table}_update" ON "{table}" FOR UPDATE USING ({write_expr}) WITH CHECK ({write_expr})'
            )
        )
        op.execute(sa.text(f'CREATE POLICY "{table}_delete" ON "{table}" FOR DELETE USING ({write_expr})'))

    library_tables = [
        ("library_documents", LIBRARY_DOC_READ, LIBRARY_DOC_WRITE),
        ("library_danmaku", LIBRARY_DOC_READ, DANMAKU_WRITE),
        ("library_danmaku_likes", LIBRARY_DOC_READ, DANMAKU_WRITE),
        ("library_danmaku_replies", LIBRARY_DOC_READ, DANMAKU_WRITE),
    ]
    for table, read_expr, write_expr in library_tables:
        if not _public_table_exists(table):
            continue
        _enable_force(table)
        op.execute(sa.text(f'CREATE POLICY "{table}_select" ON "{table}" FOR SELECT USING ({read_expr})'))
        op.execute(
            sa.text(
                f'CREATE POLICY "{table}_mutate" ON "{table}" FOR ALL USING ({write_expr}) WITH CHECK ({write_expr})'
            )
        )

    platform_tables = [
        "api_keys",
        "update_notifications",
        "feature_access_rules",
        "feature_access_user_grants",
        "dashboard_activities",
        "market_listings",
    ]
    for table in platform_tables:
        _enable_force(table)
        _create_all_policy(table, f"{table}_admin", PLATFORM_ADMIN)

    _enable_force("update_notification_dismissed")
    _create_all_policy(
        "update_notification_dismissed",
        "update_notification_dismissed_tenant",
        NOTIFICATION_DISMISSED_EXPR,
    )


def downgrade_policies_for_tables(tables: list[str]) -> None:
    """Drop every public-schema policy on ``tables`` (RLS downgrade helper)."""
    for table in tables:
        if not _public_table_exists(table):
            continue
        op.execute(
            sa.text(
                f"""
                DO $$
                DECLARE pol record;
                BEGIN
                    FOR pol IN
                        SELECT policyname FROM pg_policies
                        WHERE schemaname = 'public' AND tablename = '{table}'
                    LOOP
                        EXECUTE format(
                            'DROP POLICY IF EXISTS %I ON %I',
                            pol.policyname,
                            '{table}'
                        );
                    END LOOP;
                END $$;
                """
            )
        )
        op.execute(sa.text(f'ALTER TABLE "{table}" DISABLE ROW LEVEL SECURITY'))


def _org_table_expr(table: str) -> str:
    if table == "organization_mindbot_configs":
        return MINDBOT_CONFIG_EXPR
    if table == "mindbot_usage_events":
        return MINDBOT_USAGE_EXPR
    if table == "feature_access_org_grants":
        return PLATFORM_ADMIN
    if table == "token_usage":
        return TOKEN_USAGE_EXPR
    return ORG_EXPR


def iter_all_table_policies() -> list[tuple[str, str]]:
    """Every (table, policy expression) pair for schema validation tests."""
    rows: list[tuple[str, str]] = []
    rows.extend((table, USER_OWNED_EXPR) for table in USER_OWNED_TABLES)
    rows.append((USER_ACTIVITY_LOG_TABLE, USER_ACTIVITY_LOG_EXPR))
    rows.extend((table, USER_OWNED_EXPR) for table in DEBATE_SESSION_TABLES)
    rows.append(("devices", DEVICE_EXPR))
    rows.append(("canvas_input_devices", CANVAS_INPUT_DEVICE_EXPR))
    rows.append(("client_shell_devices", CLIENT_SHELL_DEVICE_EXPR))
    rows.extend((table, GEWE_EXPR) for table in GEWE_TABLES)
    rows.extend(KNOWLEDGE_SPACE_CHILD_TABLES)
    rows.extend(DEBATE_CHILD_TABLES)
    rows.extend(MARKET_CHILD_TABLES)
    for table in ORG_TABLES:
        rows.append((table, _org_table_expr(table)))
    rows.extend(SHARED_DIAGRAM_CHILD)
    rows.append((WORKSHOP_ROOT, WORKSHOP_CHANNEL_EXPR))
    rows.extend(WORKSHOP_CHILD)
    for table, using_expr, check_expr in MINDMATE_COLLAB_TABLES:
        rows.append((table, using_expr))
        if check_expr != using_expr:
            rows.append((table, check_expr))
    rows.append(("mindmate_seminar_highlights", MINDMATE_COLLAB_HIGHLIGHT_EXPR))
    rows.append(("mindmate_seminar_highlights", MINDMATE_COLLAB_HIGHLIGHT_CHECK))
    rows.append(("mindmate_seminar_minutes_drafts", MINDMATE_COLLAB_MINUTES_DRAFT_EXPR))
    rows.append(("users", USERS_EXPR))
    rows.append(("organizations", ORGS_EXPR))
    rows.append(("community_posts", COMMUNITY_READ))
    rows.append(("community_posts", COMMUNITY_POST_WRITE))
    rows.append(("community_post_likes", COMMUNITY_READ))
    rows.append(("community_post_likes", COMMUNITY_WRITE))
    rows.append(("community_post_comments", COMMUNITY_READ))
    rows.append(("community_post_comments", COMMUNITY_WRITE))
    for table, read_expr, write_expr in (
        ("library_documents", LIBRARY_DOC_READ, LIBRARY_DOC_WRITE),
        ("library_danmaku", LIBRARY_DOC_READ, DANMAKU_WRITE),
        ("library_danmaku_likes", LIBRARY_DOC_READ, DANMAKU_WRITE),
        ("library_danmaku_replies", LIBRARY_DOC_READ, DANMAKU_WRITE),
    ):
        rows.append((table, read_expr))
        rows.append((table, write_expr))
    for table in (
        "api_keys",
        "update_notifications",
        "feature_access_rules",
        "feature_access_user_grants",
        "dashboard_activities",
        "market_listings",
    ):
        rows.append((table, PLATFORM_ADMIN))
    rows.append(("update_notification_dismissed", NOTIFICATION_DISMISSED_EXPR))
    rows.append(
        (
            "mindmate_export_jobs",
            "created_by_user_id = rls_current_user_id() OR rls_platform_admin_only()",
        )
    )
    rows.extend(LEARNING_SPACE_POLICIES)
    rows.extend(iter_gap_table_policies())
    rows.extend(iter_split_policies())
    return rows


def all_rls_tables() -> list[str]:
    """Return every table name that greenfield RLS policies cover."""
    tables = list(USER_OWNED_TABLES)
    tables.append(USER_ACTIVITY_LOG_TABLE)
    tables.extend(DEBATE_SESSION_TABLES)
    tables.extend(GEWE_TABLES)
    tables.append("devices")
    tables.extend(t for t, _ in KNOWLEDGE_SPACE_CHILD_TABLES)
    tables.extend(t for t, _ in DEBATE_CHILD_TABLES)
    tables.extend(t for t, _ in MARKET_CHILD_TABLES)
    tables.extend(ORG_TABLES)
    tables.extend(t for t, _ in SHARED_DIAGRAM_CHILD)
    tables.append(WORKSHOP_ROOT)
    tables.extend(t for t, _ in WORKSHOP_CHILD)
    tables.extend(t for t, _, _ in MINDMATE_COLLAB_TABLES)
    tables.extend(["users", "organizations"])
    tables.extend(
        [
            "community_posts",
            "community_post_likes",
            "community_post_comments",
            "library_documents",
            "library_danmaku",
            "library_danmaku_likes",
            "library_danmaku_replies",
            "api_keys",
            "update_notifications",
            "update_notification_dismissed",
            "feature_access_rules",
            "feature_access_user_grants",
            "feature_access_org_grants",
            "dashboard_activities",
            "market_listings",
            "mindmate_export_jobs",
        ]
    )
    tables.extend(name for name, _expr in LEARNING_SPACE_POLICIES)
    tables.extend(split_policy_tables())
    return tables
