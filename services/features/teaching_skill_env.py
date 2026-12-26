"""Read required skill environment variables and keep only safe account values."""

from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import PurePosixPath

from services.features.teaching_skill_package import SkillPackageError, inspect_skill_package

_ENV_NAME = re.compile(r"^[A-Z][A-Z0-9_]{1,63}$")
_FRONTMATTER = re.compile(r"\A---[ \t]*\n(.*?)\n---[ \t]*(?:\n|$)", re.DOTALL)
_LIST_ITEM = re.compile(r"^[ \t]*-[ \t]*['\"]?([A-Z][A-Z0-9_]{1,63})['\"]?[ \t]*$", re.MULTILINE)
_ENV_LIST = re.compile(r"^[ \t]*env[ \t]*:[ \t]*\n((?:[ \t]*-[^\n]*(?:\n|$))+)", re.MULTILINE)
_PRIMARY = re.compile(r"primaryEnv['\"]?[ \t]*:[ \t]*['\"]?([A-Z][A-Z0-9_]{1,63})")
_SCALAR_ENV = re.compile(r"(?:^|\n)[ \t]*env['\"]?[ \t]*:[ \t]*['\"]?([A-Z][A-Z0-9_]{1,63})")
_ENV_VAR_NAME = re.compile(r"name['\"]?[ \t]*:[ \t]*['\"]?([A-Z][A-Z0-9_]{1,63})")
_TOKEN_NAME = re.compile(r"\b([A-Z][A-Z0-9_]{2,}(?:_API_KEY|_TOKEN|_SECRET|_ACCESS_KEY|_API_TOKEN))\b")
_BLOCKED = frozenset(
    {
        "PATH",
        "HOME",
        "LANG",
        "PWD",
        "USER",
        "SHELL",
        "TMPDIR",
        "PYTHONPATH",
        "PYTHONHOME",
        "NODE_OPTIONS",
        "NODE_PATH",
        "LD_PRELOAD",
        "LD_LIBRARY_PATH",
        "DYLD_INSERT_LIBRARIES",
        "DYLD_LIBRARY_PATH",
    }
)
_MAX_VALUE = 4096
_MAX_SAVED = 64


def skill_env_name_allowed(name: str) -> bool:
    """True when a skill may receive this environment variable name."""
    return bool(_ENV_NAME.fullmatch(name)) and name not in _BLOCKED and not name.startswith("LD_")


def skill_env_value_allowed(value: str) -> bool:
    """True when a stored secret is a bounded single-line string."""
    return bool(value) and len(value) <= _MAX_VALUE and "\0" not in value and "\n" not in value


def _frontmatter(text: str) -> str:
    matched = _FRONTMATTER.match(text.replace("\r\n", "\n").replace("\r", "\n"))
    return matched.group(1) if matched else ""


def required_skill_env(skill_md: str) -> list[str]:
    """Return declared and clearly named credentials a skill needs before it can run."""
    found: list[str] = []
    seen: set[str] = set()

    def add(name: str) -> None:
        if skill_env_name_allowed(name) and name not in seen:
            seen.add(name)
            found.append(name)

    header = _frontmatter(skill_md)
    for block in _ENV_LIST.findall(header):
        for name in _LIST_ITEM.findall(block):
            add(name)
    for name in _PRIMARY.findall(header):
        add(name)
    for name in _SCALAR_ENV.findall(header):
        add(name)
    if "envVars" in header:
        for name in _ENV_VAR_NAME.findall(header):
            add(name)
    for name in _TOKEN_NAME.findall(skill_md):
        add(name)
    return found


def required_package_env(files: dict[str, bytes]) -> list[str]:
    """Read SKILL.md from an inspected package and collect required names."""
    for path, body in files.items():
        if PurePosixPath(path).name.lower() == "skill.md":
            return required_skill_env(body.decode("utf-8-sig", "replace"))
    return []


def required_skills_env(packages: Iterable[bytes | None]) -> list[str]:
    """Use the same ordered, distinct requirements for preflight and generation."""
    names: dict[str, None] = {}
    for payload in packages:
        if payload:
            try:
                names.update(dict.fromkeys(required_package_env(inspect_skill_package(payload))))
            except SkillPackageError:
                continue
    return list(names)


def public_skill_env(saved: dict[str, str]) -> list[str]:
    """Return saved names only. Secret values never leave storage."""
    return sorted(name for name in saved if skill_env_name_allowed(name))


def merge_skill_env(saved: dict[str, str], updates: dict[str, str]) -> dict[str, str]:
    """Apply teacher edits. An empty value deletes that name."""
    merged = {name: value for name, value in saved.items() if skill_env_name_allowed(name)}
    for name, value in updates.items():
        if not skill_env_name_allowed(name):
            raise ValueError("Invalid skill environment name")
        text = value.strip()
        if not text:
            merged.pop(name, None)
            continue
        if not skill_env_value_allowed(text):
            raise ValueError("Invalid skill environment value")
        merged[name] = text
    if len(merged) > _MAX_SAVED:
        raise ValueError("Too many skill environment values")
    return merged


def missing_skill_env(required: list[str], saved: dict[str, str]) -> list[str]:
    """Names the selected skills still need from this account."""
    return [name for name in required if not saved.get(name)]


def sandbox_skill_env(saved: dict[str, str], required: list[str]) -> dict[str, str]:
    """Inject only the names the selected skills declared or clearly named."""
    allowed = set(required)
    return {name: value for name, value in saved.items() if name in allowed and skill_env_value_allowed(value)}
