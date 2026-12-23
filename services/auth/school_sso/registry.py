"""School SSO adapter registry for the 校外登录 portal.

To add a school:
1. Copy an OAuth adapter module and register that school's OAuth settings.
2. Export a ``SchoolSsoAdapter`` with portal copy keys and account policy.
3. Append the adapter to ``_ADAPTERS``.
4. Add the school name i18n key.
"""

from __future__ import annotations

from services.auth.school_sso.bayi_adapter import BAYI_ADAPTER
from services.auth.school_sso.types import SchoolSsoAdapter, SchoolSsoProfile, SchoolSsoSchool
from services.auth.school_sso.yannan_adapter import YANNAN_ADAPTER

_ADAPTERS: tuple[SchoolSsoAdapter, ...] = (
    BAYI_ADAPTER,
    YANNAN_ADAPTER,
)
_ADAPTER_BY_SLUG = {adapter.slug: adapter for adapter in _ADAPTERS}
_ADAPTER_BY_ALIAS = {alias: adapter for adapter in _ADAPTERS for alias in adapter.jump_aliases}


def list_school_sso_adapters() -> tuple[SchoolSsoAdapter, ...]:
    """Registered adapters in portal order."""
    return _ADAPTERS


def school_sso_slugs() -> frozenset[str]:
    """Registered school slugs."""
    return frozenset(_ADAPTER_BY_SLUG)


def get_school_sso_adapter(slug: str) -> SchoolSsoAdapter | None:
    """Return the adapter for a school slug or jump alias."""
    key = (slug or "").strip()
    if not key:
        return None
    found = _ADAPTER_BY_SLUG.get(key.lower())
    if found is not None:
        return found
    return _ADAPTER_BY_ALIAS.get(key) or _ADAPTER_BY_ALIAS.get(key.lower())


def school_adapter_ready(slug: str) -> bool:
    """True when this school's adapter has the secrets it needs."""
    adapter = get_school_sso_adapter(slug)
    if adapter is None:
        return False
    return adapter.ready()


def list_school_sso_schools() -> list[SchoolSsoSchool]:
    """Portal rows for every school that has an adapter."""
    rows: list[SchoolSsoSchool] = []
    for adapter in _ADAPTERS:
        rows.append(
            SchoolSsoSchool(
                slug=adapter.slug,
                name_key=adapter.name_key,
                ready=adapter.ready(),
                jump_path=f"/sso/{adapter.slug}",
                pick_toast_key=adapter.pick_toast_key,
                pick_hint_key=adapter.pick_hint_key,
                oauth_start=adapter.oauth_start,
            )
        )
    return rows


async def resolve_school_profile(slug: str, token: str, client_ip: str) -> SchoolSsoProfile | None:
    """Dispatch a jump token to the matching school adapter."""
    adapter = get_school_sso_adapter(slug)
    if adapter is None or adapter.resolve is None:
        return None
    return await adapter.resolve(token, client_ip)
