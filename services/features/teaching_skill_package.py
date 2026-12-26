"""Validate and store original skill archives for isolated runtime use."""

from __future__ import annotations

import io
import re
import zipfile
import zlib
from pathlib import PurePosixPath

MAX_SKILL_PACKAGE_BYTES = 8 * 1024 * 1024
MAX_SKILL_PACKAGE_FILES = 256
MAX_SKILL_PACKAGE_FILE_BYTES = 1024 * 1024
_SAFE_PATH = re.compile(r"^[A-Za-z0-9._\- ()+\u4e00-\u9fff/]+$")
_ALLOWED_NAMES = frozenset({"license", "notice", "makefile"})
_ALLOWED_SUFFIXES = frozenset(
    {
        ".md",
        ".txt",
        ".json",
        ".py",
        ".js",
        ".mjs",
        ".cjs",
        ".sh",
        ".css",
        ".html",
        ".svg",
        ".csv",
        ".xml",
        ".toml",
        ".yml",
        ".yaml",
        ".lock",
    }
)
_MANIFESTS = frozenset({"package.json", "requirements.txt", "pyproject.toml"})
_SCRIPT_SUFFIXES = frozenset({".py", ".js", ".mjs", ".cjs", ".sh"})
_NON_SCRIPT_DIRS = frozenset({"assets", "examples", "references", "templates", "test", "tests"})
_SKIP_PARTS = frozenset({"__macosx"})
_SKIP_NAMES = frozenset({".ds_store"})


class SkillPackageError(ValueError):
    """The uploaded archive is not a usable skill package."""


def _member_path(raw: str) -> str | None:
    """Return a relative posix path, or None when the member is unsafe."""
    text = (raw or "").replace("\\", "/").strip()
    if not text or text.endswith("/") or text.startswith("/") or ".." in text.split("/"):
        return None
    if not _SAFE_PATH.fullmatch(text):
        return None
    path = PurePosixPath(text)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        return None
    if any(part.lower() in _SKIP_PARTS or part.startswith(".") for part in path.parts):
        return None
    if path.name.lower() in _SKIP_NAMES:
        return None
    return path.as_posix()


def inspect_skill_package(payload: bytes) -> dict[str, bytes]:
    """Unpack a skill archive into safe relative files. Reject zip-slip and binaries."""
    if not payload or len(payload) > MAX_SKILL_PACKAGE_BYTES or not payload.startswith(b"PK"):
        raise SkillPackageError("Skill package is invalid")
    try:
        archive = zipfile.ZipFile(io.BytesIO(payload))
    except zipfile.BadZipFile as exc:
        raise SkillPackageError("Skill package is invalid") from exc
    files: dict[str, bytes] = {}
    total = 0
    with archive:
        for info in archive.infolist():
            if info.is_dir() or info.filename.endswith("/"):
                continue
            relative = _member_path(info.filename)
            if relative is None:
                lowered = info.filename.replace("\\", "/")
                if lowered.startswith("__MACOSX/") or lowered.rsplit("/", 1)[-1].startswith("."):
                    continue
                raise SkillPackageError("Skill package contains an unsafe path")
            if not skill_file_suffix_allowed(relative):
                continue
            if relative in files:
                raise SkillPackageError("Skill package has duplicate paths")
            if info.file_size > MAX_SKILL_PACKAGE_FILE_BYTES or info.file_size < 0:
                raise SkillPackageError("Skill package file is too large")
            try:
                data = archive.read(info)
            except (zipfile.BadZipFile, RuntimeError, EOFError, OSError, zlib.error) as exc:
                raise SkillPackageError("Skill package file is unreadable") from exc
            if len(data) != info.file_size or b"\0" in data:
                raise SkillPackageError("Skill package file is invalid")
            total += len(data)
            if total > MAX_SKILL_PACKAGE_BYTES or len(files) >= MAX_SKILL_PACKAGE_FILES:
                raise SkillPackageError("Skill package is too large")
            files[relative] = data
    if not files or not any(PurePosixPath(path).name.lower() == "skill.md" for path in files):
        raise SkillPackageError("Skill package is empty")
    return files


def package_manifests(files: dict[str, bytes]) -> list[str]:
    """Return install manifests found at the archive root or one folder down."""
    found: list[str] = []
    for path in files:
        name = PurePosixPath(path).name.lower()
        if name in _MANIFESTS and path.count("/") <= 1:
            found.append(path)
    return sorted(found)


def package_scripts(files: dict[str, bytes]) -> list[str]:
    """Return runnable script paths. Templates, tests, and reference files stay unread as code."""
    found: list[str] = []
    for path in files:
        relative = PurePosixPath(path)
        if relative.suffix.lower() not in _SCRIPT_SUFFIXES:
            continue
        if any(part.lower() in _NON_SCRIPT_DIRS for part in relative.parts[:-1]):
            continue
        found.append(path)
    return sorted(found)


def package_skill_root(files: dict[str, bytes]) -> str:
    """Return the folder that contains SKILL.md, or '.' when it sits at the archive root."""
    for path in files:
        relative = PurePosixPath(path)
        if relative.name.lower() == "skill.md":
            parent = relative.parent.as_posix()
            return "." if parent == "." else parent
    raise SkillPackageError("Skill package is empty")


def skill_file_suffix_allowed(path: str) -> bool:
    """True when a catalog or archive path is a text skill companion file."""
    name = PurePosixPath(path).name.lower()
    suffix = PurePosixPath(path).suffix.lower()
    return suffix in _ALLOWED_SUFFIXES or name in _ALLOWED_NAMES
