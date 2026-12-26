"""School SSO adapter registry for the 校外登录 portal.

Token-jump schools such as Bayi stay adapters. OAuth schools are saved in
组织管理 → SSO设置 and listed from that organization row.
"""

from __future__ import annotations

from services.auth.school_sso.bayi_adapter import BAYI_ADAPTER
from services.auth.school_sso.types import SchoolSsoAdapter, SchoolSsoSchool

_ADAPTERS: tuple[SchoolSsoAdapter, ...] = (BAYI_ADAPTER,)
_ADAPTER_BY_SLUG = {adapter.slug: adapter for adapter in _ADAPTERS}
_ADAPTER_BY_ALIAS = {alias.lower(): adapter for adapter in _ADAPTERS for alias in adapter.jump_aliases}


def list_school_sso_adapters() -> tuple[SchoolSsoAdapter, ...]:
    """Registered adapters in portal order."""
    return _ADAPTERS


def school_sso_slugs() -> frozenset[str]:
    """Registered school slugs."""
    return frozenset(_ADAPTER_BY_SLUG)


def get_school_sso_adapter(slug: str) -> SchoolSsoAdapter | None:
    """Return the adapter for a school slug or jump alias."""
    key = (slug or "").strip().lower()
    return _ADAPTER_BY_SLUG.get(key) or _ADAPTER_BY_ALIAS.get(key)


def list_school_sso_schools() -> list[SchoolSsoSchool]:
    """Portal rows for every school that has an adapter."""
    rows: list[SchoolSsoSchool] = []
    for adapter in _ADAPTERS:
        rows.append(
            SchoolSsoSchool(
                slug=adapter.slug,
                name_key=adapter.name_key,
                ready=adapter.ready(),
                pick_toast_key=adapter.pick_toast_key,
                pick_hint_key=adapter.pick_hint_key,
            )
        )
    return rows
