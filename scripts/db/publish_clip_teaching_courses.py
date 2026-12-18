#!/usr/bin/env python3
"""
Upload clip-teaching recordings into the shared COS catalog.

Objects live at ``shared/clip-teaching/clip-lessons/<id>/video.mp4``.
The catalog is ``shared/clip-teaching/catalog.json``. Neither key uses the
per-server COS prefix, so dev, test, and production play the same file.

Usage (repo root, WSL + conda)::

  python scripts/db/publish_clip_teaching_courses.py \\
    --dir "/mnt/c/Users/roywa/Downloads/数学分会场"

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from uuid import NAMESPACE_URL, UUID, uuid5

try:
    from _path_setup import project_root
except ModuleNotFoundError:
    from scripts.db._path_setup import project_root

from services.features.clip_lessons.catalog import CATALOG_OBJECT_KEY, parse_shared_clips, shared_video_key
from services.features.clip_lessons.storage import SHARED_PREFIX, full_clip_cos_key
from services.utils.tencent_cos_client import (
    cos_credentials_configured,
    get_object_bytes,
    head_object,
    upload_bytes,
    upload_file,
)

_SOURCE = "mindgraph:clip-teaching"


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", type=Path, required=True, help="Folder of MP4 courses, sorted by filename")
    parser.add_argument("--title-prefix", default="", help="Optional label in front of each numbered title")
    return parser.parse_args()


def course_id(folder_name: str, filename: str) -> str:
    """Stable id for one file in one source folder."""
    return str(uuid5(NAMESPACE_URL, f"{_SOURCE}:{folder_name}:{filename}"))


def video_duration_ms(path: Path) -> int | None:
    """Read the movie header when it sits at either end of the file."""
    size = path.stat().st_size
    with path.open("rb") as handle:
        chunks = [handle.read(8_000_000)]
        handle.seek(max(0, size - 8_000_000))
        chunks.append(handle.read())
    for blob in chunks:
        start = 0
        while True:
            idx = blob.find(b"mvhd", start)
            if idx < 0:
                break
            duration = _mvhd_ms(blob, idx)
            if duration is not None:
                return duration
            start = idx + 4
    return None


def _mvhd_ms(blob: bytes, idx: int) -> int | None:
    version = blob[idx + 4] if idx + 4 < len(blob) else 255
    if version == 0 and idx + 24 <= len(blob):
        timescale = int.from_bytes(blob[idx + 16 : idx + 20], "big")
        duration = int.from_bytes(blob[idx + 20 : idx + 24], "big")
    elif version == 1 and idx + 40 <= len(blob):
        timescale = int.from_bytes(blob[idx + 28 : idx + 32], "big")
        duration = int.from_bytes(blob[idx + 32 : idx + 40], "big")
    else:
        return None
    if timescale <= 0 or duration <= 0:
        return None
    return round(duration * 1000 / timescale)


def _remote_size(key: str) -> int:
    meta = head_object(key) or {}
    raw = meta.get("Content-Length")
    if raw is None:
        raw = meta.get("ContentLength")
    if isinstance(raw, bool) or not isinstance(raw, (int, str)):
        return 0
    try:
        return int(raw)
    except ValueError:
        return 0


def _title(prefix: str, filename: str, index: int) -> str:
    digits = "".join(char for char in Path(filename).stem if char.isdigit())
    number = digits or str(index + 1)
    label = prefix.strip() or "数学分会场"
    return f"{label} {number}"


def _load_catalog() -> list[dict[str, object]]:
    raw = get_object_bytes(CATALOG_OBJECT_KEY, log_prefix="[ClipLesson]")
    if not raw:
        return []
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeError) as exc:
        raise ValueError("Refusing to replace a catalog this publisher cannot read") from exc
    rows = payload.get("lessons") if isinstance(payload, dict) else None
    parsed = parse_shared_clips(raw)
    if not isinstance(rows, list) or len(parsed) != len(rows):
        raise ValueError("Refusing to replace a catalog this publisher cannot read")
    return [dict(item) for item in parsed]


def _sort_order(item: dict[str, object]) -> int:
    order = item.get("sort_order")
    if isinstance(order, bool) or not isinstance(order, int):
        return 0
    return order


def _write_catalog(lessons: list[dict[str, object]]) -> None:
    payload = {
        "updated_at": datetime.now(UTC).isoformat(),
        "lessons": sorted(lessons, key=_sort_order),
    }
    encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    if not upload_bytes(encoded, CATALOG_OBJECT_KEY, content_type="application/json", log_prefix="[ClipLesson]"):
        raise OSError("Failed to upload clip-teaching catalog")


def _publish_one(
    path: Path,
    *,
    folder_name: str,
    index: int,
    title_prefix: str,
    lessons: list[dict[str, object]],
) -> None:
    catalog_id = course_id(folder_name, path.name)
    logical = shared_video_key(catalog_id)
    remote_key = full_clip_cos_key(logical)
    size = path.stat().st_size
    duration = video_duration_ms(path)
    print(f"[clip] {path.name} id={catalog_id} bytes={size} duration_ms={duration}", flush=True)
    if _remote_size(remote_key) == size:
        print(f"[clip] already on COS {remote_key}", flush=True)
    else:
        print(f"[clip] uploading {remote_key}", flush=True)
        if not upload_file(path, remote_key, content_type="video/mp4", log_prefix="[ClipLesson]"):
            raise OSError(f"Upload failed for {path.name}")
        if _remote_size(remote_key) != size:
            raise OSError(f"COS size mismatch for {path.name}")
        print(f"[clip] uploaded {remote_key}", flush=True)
    row = {
        "id": catalog_id,
        "title": _title(title_prefix, path.name, index),
        "object_key": logical,
        "sort_order": index,
    }
    UUID(catalog_id)
    lessons[:] = [item for item in lessons if item.get("id") != catalog_id]
    lessons.append(row)
    _write_catalog(lessons)


def main() -> int:
    """Upload every MP4 in the folder and publish the shared catalog."""
    args = _parse_args()
    folder = args.dir.expanduser().resolve()
    if not folder.is_dir():
        print(f"Not a directory: {folder}", file=sys.stderr)
        return 2
    if not cos_credentials_configured():
        print("COS credentials are not configured", file=sys.stderr)
        return 2
    files = sorted(path for path in folder.iterdir() if path.is_file() and path.suffix.lower() == ".mp4")
    if not files:
        print(f"No MP4 files in {folder}", file=sys.stderr)
        return 2
    print(f"[clip] prefix={SHARED_PREFIX} files={len(files)} root={project_root}", flush=True)
    lessons = _load_catalog()
    for index, path in enumerate(files):
        _publish_one(path, folder_name=folder.name, index=index, title_prefix=args.title_prefix, lessons=lessons)
    print(f"[clip] catalog={CATALOG_OBJECT_KEY} lessons={len(lessons)}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
