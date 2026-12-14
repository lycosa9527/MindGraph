"""Align thinking-coin earn tasks with the ten user rewards.

Revision ID: 0188
Revises: 0187
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision: str = "0188"
down_revision: Union[str, None] = "0187"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_UPDATES = (
    ("daily_mindmate", "每日使用 MindMate", "今日首次对话", "Daily MindMate", "First chat today", 10, True),
    ("daily_diagram_ai", "每日使用 MindGraph", "今日首次生成图示", "Daily MindGraph", "First diagram today", 20, True),
    ("daily_checkin", "每日签到", "登录即领取", "Daily check-in", "Claim on login", 30, True),
    (
        "daily_workshop_join",
        "加入/开启协同教研",
        "发起或加入一次协作",
        "Join or start collab",
        "Start or join a session today",
        40,
        True,
    ),
    (
        "daily_mindmate_share",
        "分享 MindMate 对话",
        "导出分享图一次",
        "Share a MindMate chat",
        "Export a share image once today",
        50,
        True,
    ),
    (
        "daily_diagram_export",
        "导出图示",
        "PNG / PDF / SVG 等任一格式",
        "Export a diagram",
        "Any export format once today",
        60,
        True,
    ),
    (
        "daily_learning_sheet",
        "生成学习单",
        "开启学习单一次",
        "Create a learning sheet",
        "Turn on a learning sheet once today",
        70,
        True,
    ),
    (
        "referral_register",
        "邀请好友注册",
        "好友完成注册后发放",
        "Invite a friend",
        "Rewarded when they register",
        90,
        True,
    ),
    ("publish_case", "发布案例", "审核通过后发放", "Publish a case", "Reward after approval", 100, True),
)


def upgrade() -> None:
    """Rename the live earn tasks and add drag practice."""
    op.execute(sa.text("SELECT set_config('app.rls_mode', 'system', true)"))
    conn = op.get_bind()
    statement = sa.text(
        """
        UPDATE thinking_coin_earn_tasks
        SET title = :title,
            subtitle = :subtitle,
            title_en = :title_en,
            subtitle_en = :subtitle_en,
            sort_order = :sort_order,
            is_active = :is_active
        WHERE slug = :slug
        """
    )
    for slug, title, subtitle, title_en, subtitle_en, sort_order, is_active in _UPDATES:
        conn.execute(
            statement,
            {
                "slug": slug,
                "title": title,
                "subtitle": subtitle,
                "title_en": title_en,
                "subtitle_en": subtitle_en,
                "sort_order": sort_order,
                "is_active": is_active,
            },
        )
    conn.execute(
        sa.text(
            "UPDATE thinking_coin_earn_tasks SET is_active = false "
            "WHERE slug IN ('daily_diagram_save', 'daily_diagram_translate', "
            "'daily_diagram_snapshot', 'daily_learning_sheet_ai')"
        )
    )
    exists = conn.execute(sa.text("SELECT 1 FROM thinking_coin_earn_tasks WHERE slug = 'daily_drag_practice'")).scalar()
    if exists is not None:
        return
    tasks_table = sa.table(
        "thinking_coin_earn_tasks",
        sa.column("slug", sa.String),
        sa.column("title", sa.String),
        sa.column("subtitle", sa.String),
        sa.column("title_en", sa.String),
        sa.column("subtitle_en", sa.String),
        sa.column("reward_amount", sa.Integer),
        sa.column("monthly_cap", sa.Integer),
        sa.column("handler_key", sa.String),
        sa.column("action_config", pg.JSONB),
        sa.column("sort_order", sa.Integer),
        sa.column("is_active", sa.Boolean),
        sa.column("is_system", sa.Boolean),
    )
    op.bulk_insert(
        tasks_table,
        [
            {
                "slug": "daily_drag_practice",
                "title": "使用拖拽练习",
                "subtitle": "开始一次拖拽练习",
                "title_en": "Use drag practice",
                "subtitle_en": "Start a drag practice once today",
                "reward_amount": 10,
                "monthly_cap": None,
                "handler_key": "client_event",
                "action_config": {"event_key": "drag_practice"},
                "sort_order": 80,
                "is_active": True,
                "is_system": True,
            }
        ],
    )


def downgrade() -> None:
    """Remove the drag-practice task and turn referral back off."""
    op.execute(sa.text("DELETE FROM thinking_coin_earn_tasks WHERE slug = 'daily_drag_practice'"))
    op.execute(sa.text("UPDATE thinking_coin_earn_tasks SET is_active = false WHERE slug = 'referral_register'"))
    op.execute(
        sa.text(
            "UPDATE thinking_coin_earn_tasks SET is_active = true WHERE slug IN ("
            "'daily_diagram_save', 'daily_diagram_translate', "
            "'daily_diagram_snapshot', 'daily_learning_sheet_ai')"
        )
    )
