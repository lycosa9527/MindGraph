"""Shared types for school-platform SSO adapters."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import User


@dataclass(frozen=True)
class SchoolSsoProfile:
    """Normalized identity returned by one school adapter."""

    school: str
    subject: str
    display_name: str
    org_code: str
    org_name: str
    org_id: int | None = None


@dataclass(frozen=True)
class SchoolSsoSchool:
    """One school listed on the 校外登录 portal."""

    slug: str
    name_key: str
    ready: bool
    jump_path: str
    pick_toast_key: str | None
    pick_hint_key: str
    oauth_start: bool = False


LegacyUserFinder = Callable[[AsyncSession, str], Awaitable[User | None]]
LegacyPhoneCheck = Callable[[str], bool]
SchoolReadyCheck = Callable[[], bool]
SchoolProfileResolver = Callable[[str, str], Awaitable[SchoolSsoProfile | None]]


@dataclass(frozen=True)
class SchoolSsoAdapter:
    """One school's jump contract, portal copy, and account policy."""

    slug: str
    name_key: str
    pick_hint_key: str
    ready: SchoolReadyCheck
    resolve: SchoolProfileResolver | None = None
    pick_toast_key: str | None = None
    jump_aliases: tuple[str, ...] = ()
    find_legacy_user: LegacyUserFinder | None = None
    is_legacy_phone: LegacyPhoneCheck | None = None
    prompt_missing_name: bool = False
    placeholder_display_name: str = ""
    oauth_start: bool = False
