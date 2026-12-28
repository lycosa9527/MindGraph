"""Shared types for school-platform SSO adapters."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from models.domain.auth import Organization, User


@dataclass(frozen=True)
class SchoolSsoProfile:
    """Normalized identity returned by one school adapter."""

    school: str
    subject: str
    display_name: str
    org_code: str
    org_name: str
    org_id: int | None = None


LegacyUserFinder = Callable[[AsyncSession, str], Awaitable[User | None]]
LegacyPhoneCheck = Callable[[str], bool]
SchoolReadyCheck = Callable[[], bool]
SchoolProfileResolver = Callable[[str, str], Awaitable[SchoolSsoProfile | None]]


@dataclass(frozen=True)
class SchoolSsoAdapter:
    """One school's jump contract and account policy."""

    slug: str
    ready: SchoolReadyCheck
    resolve: SchoolProfileResolver
    matches_org: Callable[[Organization], bool]
    jump_aliases: tuple[str, ...] = ()
    find_legacy_user: LegacyUserFinder | None = None
    is_legacy_phone: LegacyPhoneCheck | None = None
    prompt_missing_name: bool = False
    placeholder_display_name: str = ""
