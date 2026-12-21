"""Merge config covers every current ORM table except documented skip tables."""

from __future__ import annotations

from models.domain.registry import Base
from services.admin.pg_merge_config import (
    FILE_POINTER_TABLES,
    SKIP_TABLES,
    TABLE_MERGE_CONFIG,
    table_has_merge_identity,
)


def test_every_orm_table_is_merged_or_skipped() -> None:
    """Later product tables must not disappear from a dump merge."""
    orm_tables = set(Base.metadata.tables)
    missing = sorted(orm_tables - set(TABLE_MERGE_CONFIG) - set(SKIP_TABLES))
    assert missing == []


def test_skip_tables_are_not_also_merged() -> None:
    """A table cannot be both copied and skipped."""
    overlap = sorted(set(TABLE_MERGE_CONFIG) & set(SKIP_TABLES))
    assert overlap == []


def test_file_pointer_tables_are_merged() -> None:
    """File warnings only fire for tables the merge actually copies."""
    missing = sorted(FILE_POINTER_TABLES - set(TABLE_MERGE_CONFIG))
    assert missing == []


def test_new_product_tables_have_merge_identity() -> None:
    """Share links, SSO, certificates, coupons, and training-center rows skip on re-merge."""
    for table_name in (
        "diagram_share_links",
        "school_sso_identities",
        "thinking_coin_coupons",
        "cert_questions",
        "cert_exams",
        "cert_attempts",
        "cert_certificates",
        "training_center_settings",
        "training_center_courses",
        "training_center_lessons",
        "training_center_chapters",
        "training_center_watches",
        "training_center_activities",
        "clip_lesson_analyses",
    ):
        assert table_has_merge_identity(TABLE_MERGE_CONFIG[table_name])
