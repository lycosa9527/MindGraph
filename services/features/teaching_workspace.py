"""Private, owner-scoped JSON records for the interactive teaching workspace.

JSONL records remain authoritative. A disposable index per owner/collection
contains only public-to-the-owner list fields, never editor state or guidance.
Index loads, repairs and mutations share the same cross-worker lock.
"""

import fcntl
import logging
import os
import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, TypeAdapter, ValidationError

from config.cos_env_prefix import cos_env_root, is_development_environment
from services.utils import tencent_cos_client as cos
from services.utils.error_types import COS_SDK_ERRORS

logger = logging.getLogger(__name__)
ITEM_PATTERN = r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
SKILL_ENV_BYTES = 64 * 1024
LOCAL_ROOT = Path.home() / ".mindgraph" / "teaching-workspace"
_PENDING = ".workspace-pending"


class Summary(BaseModel):
    """Common identity for indexed metadata."""

    id: str = Field(pattern=ITEM_PATTERN)


@dataclass(frozen=True)
class Collection[T: Summary]:
    """Define how to read a summary from a record and validate a cached list."""

    name: Literal["tasks", "skills", "connectors"]
    summary_bytes: int
    summarize: Callable[[bytes], T]
    schema: TypeAdapter[list[T]]

    @property
    def index_path(self) -> str:
        """Keep the cache separate from the canonical UUID records."""
        return f"{self.name}/index-v1.json"

    def record_path(self, item_id: str) -> str:
        """Only allow canonical direct children."""
        if not re.fullmatch(ITEM_PATTERN, item_id):
            raise ValueError("Invalid workspace ID")
        return f"{self.name}/{item_id}.jsonl"


def _replace(path: Path, data: bytes) -> None:
    """Stage one private file under the collection lock, then atomically publish it."""
    pending = path.with_name(_PENDING)
    descriptor = os.open(pending, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as temp:
            descriptor = -1
            temp.write(data)
            temp.flush()
            os.fsync(temp.fileno())
        os.replace(pending, path)
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        pending.unlink(missing_ok=True)


class WorkspaceFiles:
    """Select a storage backend once for this authenticated account and request."""

    def __init__(self, owner_id: int) -> None:
        self.owner_id = int(owner_id)
        self.local = is_development_environment()
        self.root = LOCAL_ROOT / str(owner_id)
        self.prefix = f"{cos_env_root()}/teaching-workspace/{owner_id}"
        if not self.local and not cos.cos_credentials_configured():
            raise OSError("Private workspace storage unavailable")

    @contextmanager
    def writing(self, collection: Collection | Literal["secrets"]) -> Iterator[None]:
        """Serialize local read/check/write across workers; COS uses a DB advisory lock."""
        if not self.local:
            yield
            return
        self.root.mkdir(parents=True, mode=0o700, exist_ok=True)
        folder = self.root / (collection.name if isinstance(collection, Collection) else collection)
        folder.mkdir(mode=0o700, exist_ok=True)
        descriptor = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX)
            # Only a terminated writer can leave this file while we own the lock.
            (folder / _PENDING).unlink(missing_ok=True)
            yield
        finally:
            os.close(descriptor)

    def record_ids(self, collection: Collection) -> Iterator[str]:
        """Only enumerate canonical direct children, never other accounts or temporary files."""
        if self.local:
            folder = self.root / collection.name
            if not folder.is_dir():
                return
            names = (entry.name for entry in folder.iterdir() if entry.is_file())
        else:
            prefix = f"{self.prefix}/{collection.name}/"
            objects = cos.list_prefix(prefix, suffix_filter=".jsonl", raise_on_error=True)
            names = (obj["key"].removeprefix(prefix) for obj in objects)
        for name in names:
            item_id = name.removesuffix(".jsonl")
            if name.endswith(".jsonl") and re.fullmatch(ITEM_PATTERN, item_id):
                yield item_id

    def _read(self, path: str, limit: int | None = None) -> bytes | None:
        """Return None only for a missing record, never for storage failures."""
        if not self.local:
            return cos.get_object_bytes(f"{self.prefix}/{path}", max_bytes=limit, max_retries=1, raise_on_error=True)
        try:
            with (self.root / path).open("rb") as source:
                return source.read(limit)
        except FileNotFoundError:
            return None

    def _write(self, path: str, data: bytes, content_type: str) -> None:
        """Commit an entire record without public links or remote-to-local fallback."""
        if self.local:
            _replace(self.root / path, data)
        elif not cos.upload_bytes(
            data, f"{self.prefix}/{path}", content_type=content_type, acl="private", max_retries=1
        ):
            raise OSError("COS write failed")

    def _delete(self, path: str) -> None:
        if self.local:
            (self.root / path).unlink(missing_ok=True)
        elif not cos.delete_object(f"{self.prefix}/{path}"):
            raise OSError("COS delete failed")

    def read(self, collection: Collection, item_id: str, limit: int) -> bytes | None:
        """Read one committed record, independently of the disposable index."""
        return self._read(collection.record_path(item_id), limit)

    def summary[T: Summary](self, collection: Collection[T], item_id: str) -> T | None:
        """Use the authoritative record, not cached metadata, for version checks."""
        raw = self.read(collection, item_id, collection.summary_bytes)
        if raw is None:
            return None
        item = collection.summarize(raw)
        if item.id != item_id:
            raise ValueError("Workspace identity mismatch")
        return item

    def _publish[T: Summary](self, collection: Collection[T], items: list[T]) -> None:
        """Failure to cache must not turn a committed save/delete into a failed request."""
        if not items:
            return
        try:
            self._write(collection.index_path, collection.schema.dump_json(items), "application/json")
        except (OSError, *COS_SDK_ERRORS):
            logger.warning("Unable to cache teaching workspace %s index", collection.name)

    def _load[T: Summary](self, collection: Collection[T]) -> tuple[list[T], bool]:
        """Return summaries and whether an index already exists, under the collection lock."""
        raw = self._read(collection.index_path)
        if raw is not None:
            try:
                return collection.schema.validate_json(raw), True
            except ValidationError:
                logger.warning("Rebuilding malformed teaching workspace %s index", collection.name)
        items: list[T] = []
        for key in self.record_ids(collection):
            try:
                item = self.summary(collection, key)
            except ValueError:
                # Isolate malformed legacy metadata. Never delete or overwrite the record.
                logger.warning("Skipping invalid teaching workspace %s record %s", collection.name, key)
                continue
            if item is not None:
                items.append(item)
        return items, False

    def summaries[T: Summary](self, collection: Collection[T]) -> list[T]:
        """One index GET on a hit; backfill legacy JSONL once on a miss."""
        with self.writing(collection):
            items, cached = self._load(collection)
            if not cached:
                self._publish(collection, items)
            return items

    def package_path(self, item_id: str) -> str:
        """Original skill archives sit beside the inert JSON record."""
        if not re.fullmatch(ITEM_PATTERN, item_id):
            raise ValueError("Invalid workspace ID")
        return f"skills/{item_id}.zip"

    def read_package(self, item_id: str, limit: int) -> bytes | None:
        """Read one stored skill archive for this account only."""
        return self._read(self.package_path(item_id), limit)

    def write_package(self, item_id: str, data: bytes) -> None:
        """Store a private skill archive. JSON listing ignores the zip suffix."""
        if self.local:
            (self.root / "skills").mkdir(mode=0o700, exist_ok=True)
        self._write(self.package_path(item_id), data, "application/zip")

    def delete_package(self, item_id: str) -> None:
        """Drop the archive when the skill is uninstalled."""
        self._delete(self.package_path(item_id))

    def read_skill_env(self) -> bytes | None:
        """Read the sealed account skill-environment map."""
        return self._read("secrets/env.sealed", SKILL_ENV_BYTES)

    def write_skill_env(self, data: bytes) -> None:
        """Store the sealed account skill-environment map."""
        self._write("secrets/env.sealed", data, "application/json")

    def replace[T: Summary](self, collection: Collection[T], item_id: str, data: bytes | None) -> None:
        """Replace or delete under the caller's lock, after checking the current revision.

        Invalidate first: if the process dies at any point after this deletion,
        the next request rebuilds from the committed JSONL instead of a stale index.
        """
        path = collection.record_path(item_id)
        items, cached = self._load(collection)
        remaining = [item for item in items if item.id != item_id]
        if cached:
            self._delete(collection.index_path)
        if data is None:
            self._delete(path)
        else:
            remaining.append(collection.summarize(data))
            self._write(path, data, "application/x-ndjson")
        self._publish(collection, remaining)
