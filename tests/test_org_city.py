"""Organization city inference and list payload."""

from __future__ import annotations

from types import SimpleNamespace
from typing import cast

from models.domain.auth import Organization
from utils.auth.org_city import (
    infer_city_from_text,
    org_city_list_fields,
    resolve_org_city,
)


def _org(**fields: object) -> Organization:
    """Detached organization stand-in."""
    defaults: dict[str, object] = {
        "name": "示范学校",
        "display_name": None,
        "city": None,
    }
    defaults.update(fields)
    return cast(Organization, SimpleNamespace(**defaults))


def test_infer_city_from_school_name() -> None:
    """Existing schools without a saved city are placed by name."""
    assert infer_city_from_text("杭州市学军中学") == "杭州"
    assert infer_city_from_text("深圳实验学校") == "深圳"
    assert infer_city_from_text("呼和浩特第二中学") == "呼和浩特"


def test_jilin_province_name_is_not_jilin_city() -> None:
    """吉林省 in a school name should not count as 吉林市."""
    assert infer_city_from_text("吉林省实验中学") == ""
    assert infer_city_from_text("吉林市第一中学") == "吉林"


def test_saved_city_wins_over_name() -> None:
    """An admin-picked city is kept even when the name mentions another city."""
    org = _org(name="杭州某某中学", city="宁波")
    city, inferred = resolve_org_city(org)
    assert city == "宁波"
    assert inferred is False


def test_list_fields_infer_when_city_empty() -> None:
    """List payload exposes inferred city and coordinates."""
    payload = org_city_list_fields(_org(name="北京市第一中学"))
    assert payload["city"] == "北京"
    assert payload["city_inferred"] is True
    assert payload["city_saved"] is None
    assert payload["city_lat"] is not None
    assert payload["city_lng"] is not None
