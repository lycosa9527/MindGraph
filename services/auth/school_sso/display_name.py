"""Display-name policy declared by each school SSO adapter."""

from __future__ import annotations

from services.auth.school_sso.registry import get_school_sso_adapter, list_school_sso_adapters
from services.auth.school_sso.types import SchoolSsoAdapter


def adapter_for_account_phone(phone: str | None) -> SchoolSsoAdapter | None:
    """Return the school adapter that owns this account phone, if any."""
    text = (phone or "").strip()
    if not text:
        return None
    if text.startswith("sso."):
        parts = text.split(".", 2)
        if len(parts) >= 2:
            return get_school_sso_adapter(parts[1])
        return None
    for adapter in list_school_sso_adapters():
        checker = adapter.is_legacy_phone
        if checker is not None and checker(text):
            return adapter
    return None


def user_needs_display_name(name: str | None, phone: str | None = None) -> bool:
    """True when this school's adapter still wants a real display name."""
    adapter = adapter_for_account_phone(phone)
    if adapter is None or not adapter.prompt_missing_name:
        return False
    stripped = (name or "").strip()
    placeholder = (adapter.placeholder_display_name or "").strip()
    return not stripped or (bool(placeholder) and stripped == placeholder)


def is_placeholder_display_name(name: str | None, phone: str | None = None) -> bool:
    """True when a school account tries to save that school's placeholder name."""
    adapter = adapter_for_account_phone(phone)
    if adapter is None or not adapter.prompt_missing_name:
        return False
    placeholder = (adapter.placeholder_display_name or "").strip()
    return bool(placeholder) and (name or "").strip() == placeholder
