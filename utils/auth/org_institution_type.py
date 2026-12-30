"""
Organization institution type for the national cooperation dashboard.

A saved type wins. Empty values are inferred from the organization name
when the name contains one of the catalog labels.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from typing import Any

INSTITUTION_TYPE_PRIMARY = "primary"
INSTITUTION_TYPE_JUNIOR = "junior"
INSTITUTION_TYPE_SENIOR = "senior"
INSTITUTION_TYPE_NINE_YEAR = "nine_year"
INSTITUTION_TYPE_COMPLETE_SECONDARY = "complete_secondary"
INSTITUTION_TYPE_TWELVE_YEAR = "twelve_year"
INSTITUTION_TYPE_REGIONAL = "regional"
INSTITUTION_TYPE_RESEARCH = "research"

INSTITUTION_TYPES: tuple[str, ...] = (
    INSTITUTION_TYPE_PRIMARY,
    INSTITUTION_TYPE_JUNIOR,
    INSTITUTION_TYPE_SENIOR,
    INSTITUTION_TYPE_NINE_YEAR,
    INSTITUTION_TYPE_COMPLETE_SECONDARY,
    INSTITUTION_TYPE_TWELVE_YEAR,
    INSTITUTION_TYPE_REGIONAL,
    INSTITUTION_TYPE_RESEARCH,
)

_INFER_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (INSTITUTION_TYPE_TWELVE_YEAR, ("十二年一贯", "十二年制", "12年一贯")),
    (INSTITUTION_TYPE_NINE_YEAR, ("九年一贯", "九年制")),
    (INSTITUTION_TYPE_COMPLETE_SECONDARY, ("完全中学",)),
    (
        INSTITUTION_TYPE_RESEARCH,
        ("教科院", "教育科学研究院", "教育科学研究所", "研究所", "研究院", "科研"),
    ),
    (INSTITUTION_TYPE_REGIONAL, ("教育局", "教体局", "教育委员会", "区域")),
    (INSTITUTION_TYPE_PRIMARY, ("小学",)),
    (INSTITUTION_TYPE_JUNIOR, ("初级中学", "初中")),
    (INSTITUTION_TYPE_SENIOR, ("高级中学", "高中")),
)


def normalize_institution_type(raw: object) -> str:
    """Return a catalog type, or empty when the value is unknown."""
    if raw is None:
        return ""
    value = str(raw).strip()
    if value in INSTITUTION_TYPES:
        return value
    return ""


def infer_institution_type_from_text(text: str) -> str:
    """Pick the first catalog type whose label appears in an organization name."""
    haystack = (text or "").strip()
    if not haystack:
        return ""
    for type_id, markers in _INFER_RULES:
        if any(marker in haystack for marker in markers):
            return type_id
    return ""


def infer_org_institution_type(org: object) -> str:
    """Infer an institution type from organization name fields."""
    name = str(getattr(org, "name", None) or "")
    display_name = str(getattr(org, "display_name", None) or "")
    return infer_institution_type_from_text(name) or infer_institution_type_from_text(display_name)


def resolve_org_institution_type(org: object) -> tuple[str, bool]:
    """
    Return ``(institution_type, inferred)``.

    A saved catalog type is used as-is. Otherwise the name is scanned.
    """
    saved = normalize_institution_type(getattr(org, "institution_type", None))
    if saved:
        return saved, False
    inferred = infer_org_institution_type(org)
    return inferred, bool(inferred)


def org_institution_type_list_fields(org: object) -> dict[str, Any]:
    """Institution-type payload for admin organization lists and updates."""
    saved = normalize_institution_type(getattr(org, "institution_type", None))
    resolved, inferred = resolve_org_institution_type(org)
    return {
        "institution_type": resolved or None,
        "institution_type_saved": saved or None,
        "institution_type_inferred": inferred,
    }
