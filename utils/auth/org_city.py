"""
Organization city for privatized-school maps and settings.

Stored ``organizations.city`` wins. Empty values are inferred from the
organization name and display name against the national city catalog.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from typing import Any, Optional

from models.domain.auth import Organization
from services.auth.china_geo import (
    CITY_TO_PROVINCE,
    lookup_coordinates,
    normalize_city_name,
)

_CITY_NAMES_LONGEST: tuple[str, ...] = tuple(sorted(CITY_TO_PROVINCE.keys(), key=len, reverse=True))
_PROVINCE_CITY_AMBIGUOUS = frozenset({"吉林"})


def normalize_org_city(raw: object) -> str:
    """Return a catalog city name, or empty when the value is unknown."""
    if raw is None:
        return ""
    city = normalize_city_name(str(raw))
    if city in CITY_TO_PROVINCE:
        return city
    return ""


def infer_city_from_text(text: str) -> str:
    """Pick the longest catalog city that appears in an organization name."""
    haystack = (text or "").strip()
    if not haystack:
        return ""
    for city in _CITY_NAMES_LONGEST:
        if city in _PROVINCE_CITY_AMBIGUOUS:
            province_label = f"{city}省"
            city_label = f"{city}市"
            if province_label in haystack and city_label not in haystack:
                continue
        if city in haystack or f"{city}市" in haystack:
            return city
    return ""


def infer_org_city(org: object) -> str:
    """Infer a city from organization name fields."""
    name = str(getattr(org, "name", None) or "")
    display_name = str(getattr(org, "display_name", None) or "")
    return infer_city_from_text(name) or infer_city_from_text(display_name)


def resolve_org_city(org: object) -> tuple[str, bool]:
    """
    Return ``(city, inferred)``.

    A saved catalog city is used as-is. Otherwise the name is scanned.
    """
    saved = normalize_org_city(getattr(org, "city", None))
    if saved:
        return saved, False
    inferred = infer_org_city(org)
    return inferred, bool(inferred)


def org_city_list_fields(org: Organization) -> dict[str, Any]:
    """City payload for admin organization lists and updates."""
    saved = normalize_org_city(getattr(org, "city", None))
    city, inferred = resolve_org_city(org)
    province = CITY_TO_PROVINCE.get(city, "") if city else ""
    coords = lookup_coordinates(province, city) if city else None
    lat: Optional[float] = None
    lng: Optional[float] = None
    if coords is not None:
        lat = float(coords["lat"])
        lng = float(coords["lng"])
    return {
        "city": city or None,
        "city_saved": saved or None,
        "city_inferred": inferred,
        "city_province": province or None,
        "city_lat": lat,
        "city_lng": lng,
    }


def organization_city_catalog() -> list[dict[str, str]]:
    """City options for the organization settings picker."""
    rows = [{"name": name, "province": province} for name, province in CITY_TO_PROVINCE.items()]
    rows.sort(key=lambda item: (item["province"], item["name"]))
    return rows
