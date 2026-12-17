#!/usr/bin/env python3
"""
Stage training-center media in the shared COS catalog, then release verified lessons.

The object is ``shared/training-center/lessons/<course-id>/<name>.mp4``. The catalog is
``shared/training-center/catalog.json``. Neither key uses the per-server
COS prefix, so dev, test, and production play the same file.

Usage (repo root, WSL + conda)::

  python scripts/db/publish_training_center_lesson.py \\
    --zgq-dir "/mnt/c/Users/roywa/Videos/ZGQ成片"

  python scripts/db/publish_training_center_lesson.py \\
    --file "/mnt/c/Users/roywa/Videos/ZGQ成片/第1讲01.mp4" \\
    --hls-dir /tmp/mg-chapter-01-hls

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

try:
    from _path_setup import project_root
except ModuleNotFoundError:
    from scripts.db._path_setup import project_root

from services.features.training_center.course_storage import lesson_key, media_course_id
from services.features.training_center.hls_access import RENDITIONS, hls_prefix, parse_hls_playlist, segment_name_ok
from services.features.training_center.quiz_bank import load_quiz
from services.features.training_center.shared_catalog import (
    CATALOG_OBJECT_KEY,
    SharedCourse,
    edit_shared_course,
    parse_shared_catalog,
)
from services.features.training_center.zgq_outline import COURSE_ID, SECTIONS
from services.utils.tencent_cos_client import (
    cos_credentials_configured,
    get_object_bytes,
    head_object,
    upload_bytes,
    upload_file,
)

_COURSE_ID = COURSE_ID
_LESSON_ID = SECTIONS[0].lesson_id
_COURSE_TITLE = "创新教学设计与思维发展"
_DURATION_TOLERANCE_MS = 1500


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--file", type=Path, help="Local MP4 to upload")
    source.add_argument("--zgq-dir", type=Path, help="Upload every listed ZGQ cut from this folder")
    source.add_argument(
        "--release-lesson",
        action="append",
        metavar="UUID",
        help="Verify and publish a staged lesson; repeat for a batch",
    )
    parser.add_argument("--course-title", default=_COURSE_TITLE)
    parser.add_argument("--lesson-title", default=SECTIONS[0].title)
    parser.add_argument("--course-id", default=_COURSE_ID)
    parser.add_argument("--lesson-id", default=_LESSON_ID)
    parser.add_argument("--object-key", help="Optional MP4 key within this course's own directory")
    parser.add_argument("--sort-order", type=int, default=None)
    parser.add_argument(
        "--hls-dir",
        type=Path,
        default=None,
        help="Pack this MP4 into encrypted HLS here, then upload it",
    )
    args = parser.parse_args()
    if args.release_lesson:
        return args
    if args.zgq_dir is not None:
        if args.course_id != _COURSE_ID or args.lesson_id != _LESSON_ID or args.object_key is not None:
            parser.error("--zgq-dir uses the fixed ZGQ course, lesson IDs and object keys")
        return args
    if args.course_id != _COURSE_ID and args.lesson_id == _LESSON_ID:
        parser.error("Provide a unique --lesson-id for the new course")
    if args.object_key is None:
        try:
            args.object_key = default_object_key(args.course_id, args.lesson_id)
        except ValueError as exc:
            parser.error(str(exc))
    return args


def default_object_key(course_id: str, lesson_id: str) -> str:
    """Reuse the published ZGQ filenames; new lessons default to their stable IDs."""
    if course_id == _COURSE_ID:
        for section in SECTIONS:
            if section.lesson_id == lesson_id:
                return section.object_key
    return lesson_key(course_id, f"{lesson_id}.mp4")


def video_duration_ms(path: Path) -> int:
    """Read the movie header. moov may sit at either end of the file."""
    size = path.stat().st_size
    with path.open("rb") as handle:
        chunks = [handle.read(4_000_000)]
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
    raise RuntimeError(f"No movie header in {path}")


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


def _load_catalog() -> tuple[dict[str, object], str | None]:
    meta = head_object(CATALOG_OBJECT_KEY) or {}
    etag = meta.get("ETag") or meta.get("Etag")
    raw = get_object_bytes(CATALOG_OBJECT_KEY, log_prefix="[TrainingCenter]", raise_on_error=True)
    if raw is None and not meta:
        return {"updated_at": "", "courses": []}, None
    if not raw or not etag:
        raise ValueError("Cannot verify catalog version")
    parsed = parse_shared_catalog(raw)
    if parsed != json.loads(raw):
        raise ValueError("Refusing to discard unknown or invalid course metadata")
    return {"updated_at": parsed["updated_at"], "courses": parsed["courses"]}, etag


def _merge(catalog: dict[str, object], args: argparse.Namespace, duration_ms: int) -> dict[str, object]:
    courses = catalog.get("courses")
    rows: list[dict[str, object]] = list(courses) if isinstance(courses, list) else []
    course = next((row for row in rows if isinstance(row, dict) and row.get("id") == args.course_id), None)
    if course is None:
        course = {
            "id": args.course_id,
            "title": args.course_title,
            "summary": "",
            "cover_key": "",
            "status": "draft",
            "sort_order": 0,
            "lessons": [],
        }
        rows.append(course)
    lessons = course.get("lessons")
    lesson_rows: list[dict[str, object]] = list(lessons) if isinstance(lessons, list) else []
    lesson = next((row for row in lesson_rows if isinstance(row, dict) and row.get("id") == args.lesson_id), None)
    order = 0
    requested = getattr(args, "sort_order", None)
    if isinstance(requested, int) and not isinstance(requested, bool) and 0 <= requested <= 1000:
        order = requested
    elif isinstance(lesson, dict):
        raw_order = lesson.get("sort_order", 0)
        if isinstance(raw_order, int) and not isinstance(raw_order, bool):
            order = raw_order
    body: dict[str, object] = {
        **(lesson or {}),
        "id": args.lesson_id,
        "title": args.lesson_title,
        "object_key": args.object_key,
        "duration_ms": duration_ms,
        "sort_order": order,
    }
    outline = course.get("outline")
    if isinstance(outline, list):
        for index, item in enumerate(outline):
            if item["id"] == args.lesson_id:
                item["duration_ms"] = duration_ms
                body.update(title=item["title"], sort_order=index)
                break
    if not lesson or lesson.get("object_key") != args.object_key or lesson.get("duration_ms") != duration_ms:
        body["status"] = "draft"
    if lesson is None:
        lesson_rows.append(body)
    else:
        lesson_rows[lesson_rows.index(lesson)] = body
    course["lessons"] = lesson_rows
    return {
        "updated_at": datetime.now(UTC).isoformat(timespec="microseconds"),
        "courses": rows,
    }


def _ffmpeg_bin() -> Path | None:
    sibling = Path(sys.executable).resolve().parent / "ffmpeg"
    if sibling.is_file():
        return sibling
    found = shutil.which("ffmpeg")
    if found is None:
        return None
    return Path(found)


def _clear_pack_dir(directory: Path) -> bool:
    directory.mkdir(parents=True, exist_ok=True)
    for child in directory.iterdir():
        allowed = child.name in {"index.m3u8", "enc.key", "keyinfo", "_plain"} or segment_name_ok(child.name)
        if not allowed:
            print(f"Refusing to clear unexpected file {child}", file=sys.stderr)
            return False
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()
    return True


def _encoding_options(quality: str) -> list[str]:
    if not quality:
        return ["-c", "copy", "-bsf:v", "h264_mp4toannexb"]
    width, height, bandwidth = RENDITIONS[quality]
    peak = bandwidth * 4 // 5
    scale = f"scale={width}:{height}:force_original_aspect_ratio=decrease:force_divisible_by=2"
    # Identical frame cadence and closed GOPs keep every ten-second boundary aligned.
    return [
        "-map",
        "0:v:0",
        "-map",
        "0:a:0?",
        "-vf",
        f"fps=25,{scale},pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-preset",
        "veryfast",
        "-g",
        "250",
        "-sc_threshold",
        "0",
        "-flags",
        "+cgop",
        "-crf",
        "21",
        "-maxrate",
        str(peak),
        "-bufsize",
        str(peak * 2),
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-ac",
        "2",
        "-ar",
        "48000",
    ]


def _run_ffmpeg_hls(ffmpeg: Path, source: Path, plain: Path, quality: str) -> bool:
    command = [
        str(ffmpeg),
        "-y",
        "-i",
        str(source),
        *_encoding_options(quality),
        "-f",
        "hls",
        "-hls_time",
        "10",
        "-hls_playlist_type",
        "vod",
        "-hls_segment_filename",
        str(plain / "seg%05d.ts"),
        str(plain / "index.m3u8"),
    ]
    try:
        result = subprocess.run(command, check=False, capture_output=True, timeout=3600)
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"ffmpeg failed: {exc}", file=sys.stderr)
        return False
    if result.returncode != 0:
        print(result.stderr.decode("utf-8", errors="replace")[-500:], file=sys.stderr)
        return False
    return (plain / "index.m3u8").is_file()


def _segment_names(playlist: Path) -> list[str]:
    names: list[str] = []
    for raw in playlist.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        name = line.rsplit("/", 1)[-1]
        if not segment_name_ok(name):
            return []
        names.append(name)
    return names


def _media_sequence(playlist: Path) -> int:
    for raw in playlist.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line.startswith("#EXT-X-MEDIA-SEQUENCE:"):
            continue
        try:
            return int(line.split(":", 1)[1])
        except ValueError:
            return -1
    return 0


def _openssl(args: list[str]) -> subprocess.CompletedProcess[bytes] | None:
    try:
        return subprocess.run(args, check=False, capture_output=True, timeout=120)
    except (OSError, subprocess.SubprocessError):
        return None


def _encrypt_segments(plain: Path, directory: Path, names: list[str], key_hex: str, sequence: int) -> bool:
    openssl = shutil.which("openssl")
    if openssl is None:
        return False
    for offset, name in enumerate(names):
        iv = f"{sequence + offset:032x}"
        result = _openssl(
            [
                openssl,
                "enc",
                "-aes-128-cbc",
                "-K",
                key_hex,
                "-iv",
                iv,
                "-nosalt",
                "-in",
                str(plain / name),
                "-out",
                str(directory / name),
            ]
        )
        if result is None or result.returncode != 0:
            print(f"Encrypt failed {name}", file=sys.stderr)
            return False
    return True


def _decrypts_as_transport(path: Path, key_hex: str, iv_index: int) -> bool:
    openssl = shutil.which("openssl")
    if openssl is None:
        return False
    result = _openssl(
        [
            openssl,
            "enc",
            "-d",
            "-aes-128-cbc",
            "-K",
            key_hex,
            "-iv",
            f"{iv_index:032x}",
            "-nosalt",
            "-in",
            str(path),
        ]
    )
    return result is not None and result.returncode == 0 and result.stdout.startswith(b"\x47")


def _playlist_with_key(source: Path, dest: Path) -> bool:
    lines: list[str] = []
    inserted = False
    for raw in source.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#EXT-X-KEY:"):
            continue
        if line.startswith("#EXTINF:") and not inserted:
            lines.append('#EXT-X-KEY:METHOD=AES-128,URI="key"')
            inserted = True
        lines.append(line)
    if not inserted:
        return False
    dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return parse_hls_playlist(dest.read_text(encoding="utf-8")) is not None


def pack_hls(source: Path, directory: Path, *, quality: str = "", ffmpeg: Path | None = None) -> bool:
    """10-second AES-128 segments. Each segment uses its media sequence as the IV."""
    ffmpeg = ffmpeg or _ffmpeg_bin()
    if ffmpeg is None or shutil.which("openssl") is None:
        print("ffmpeg and openssl are required to pack HLS", file=sys.stderr)
        return False
    if not _clear_pack_dir(directory):
        return False
    plain = directory / "_plain"
    plain.mkdir()
    try:
        if not _run_ffmpeg_hls(ffmpeg, source, plain, quality):
            return False
        names = _segment_names(plain / "index.m3u8")
        sequence = _media_sequence(plain / "index.m3u8")
        if not names or sequence < 0:
            print(f"HLS playlist was rejected: {plain / 'index.m3u8'}", file=sys.stderr)
            return False
        key = os.urandom(16)
        key_hex = key.hex()
        if not _encrypt_segments(plain, directory, names, key_hex, sequence):
            return False
        if not _playlist_with_key(plain / "index.m3u8", directory / "index.m3u8"):
            print("Encrypted playlist was rejected", file=sys.stderr)
            return False
        (directory / "enc.key").write_bytes(key)
        if not _decrypts_as_transport(directory / names[0], key_hex, sequence):
            print("Segment 0 did not decrypt", file=sys.stderr)
            return False
        if len(names) > 1 and not _decrypts_as_transport(directory / names[1], key_hex, sequence + 1):
            print("Segment 1 did not decrypt", file=sys.stderr)
            return False
    finally:
        shutil.rmtree(plain, ignore_errors=True)
    print(f"Packed HLS dir={directory}")
    return True


def upload_hls(directory: Path, object_key: str, *, quality: str = "") -> bool:
    """Publish a playlist only after the key and every referenced segment are present."""
    prefix = hls_prefix(object_key, quality)
    if not prefix:
        return False
    playlist = directory / "index.m3u8"
    key_path = directory / "enc.key"
    if not playlist.is_file() or not key_path.is_file() or key_path.stat().st_size != 16:
        print(f"HLS package is incomplete: {directory}", file=sys.stderr)
        return False
    parsed = parse_hls_playlist(playlist.read_text(encoding="utf-8"))
    if parsed is None:
        print(f"HLS playlist was rejected: {playlist}", file=sys.stderr)
        return False
    jobs: list[tuple[Path, str, str]] = [
        (key_path, f"{prefix}enc.key", "application/octet-stream"),
    ]
    for name in sorted(parsed.starts):
        path = directory / name
        if not path.is_file():
            print(f"Missing segment {path}", file=sys.stderr)
            return False
        jobs.append((path, f"{prefix}{name}", "video/mp2t"))
    jobs.append((playlist, f"{prefix}index.m3u8", "application/vnd.apple.mpegurl"))
    for path, key_name, content_type in jobs:
        if not upload_file(path, key_name, content_type=content_type, log_prefix="[TrainingCenter]"):
            print(f"Upload failed key={key_name}", file=sys.stderr)
            return False
    print(f"HLS prefix={prefix} files={len(jobs)}")
    return True


def _content_length(head: dict[str, object] | None) -> int:
    if not head:
        return 0
    raw = head.get("Content-Length", head.get("ContentLength", 0))
    if isinstance(raw, bool) or not isinstance(raw, (int, str)):
        return 0
    if isinstance(raw, int):
        return raw
    try:
        return int(raw)
    except ValueError:
        return 0


def _hls_ready(object_key: str) -> bool:
    """True when the playlist, the 16-byte key, and the last segment are online."""
    prefix = f"{object_key[:-4]}/"
    raw = get_object_bytes(f"{prefix}index.m3u8", max_bytes=512_000, log_prefix="[TrainingCenter]")
    if not raw:
        return False
    parsed = parse_hls_playlist(raw.decode("utf-8", errors="replace"))
    if parsed is None:
        return False
    if _content_length(head_object(f"{prefix}enc.key")) != 16:
        return False
    last_name = sorted(parsed.starts)[-1]
    return _content_length(head_object(f"{prefix}{last_name}")) > 0


def _release(course_id: str, lesson_ids: list[str]) -> int:
    """Publish selected lessons in one conditional write, leaving course visibility to the author."""

    def edit(course: SharedCourse) -> None:
        lessons = {row["id"]: row for row in course["lessons"]}
        requested = set(lesson_ids)
        if not requested.issubset(lessons):
            raise ValueError("Unknown lesson ID for this course")
        stems: set[str] = set()
        for key, row in lessons.items():
            if key not in requested and row.get("status", "published") != "published":
                continue
            if key in requested and not _hls_ready(row["object_key"]):
                raise ValueError(f"Missing HLS media for {key}")
            bank = load_quiz(key, row["object_key"], row["duration_ms"])
            for question in bank.questions:
                stem = "".join(question.stem.split()).casefold()
                if stem in stems:
                    raise ValueError(f"Duplicate quiz question in {key}")
                stems.add(stem)
            if key in requested:
                row["status"] = "published"

    try:
        if edit_shared_course(course_id, edit) != "updated":
            raise ValueError("Course unavailable or catalog changed")
    except (OSError, ValueError) as exc:
        print(f"Cannot release lessons: {exc}", file=sys.stderr)
        return 1
    print(f"Published {len(set(lesson_ids))} lessons; course visibility unchanged")
    return 0


def _durations_match(directory: Path) -> bool:
    """Every listed file must be the cut whose length is already on the syllabus."""
    for section in SECTIONS:
        path = directory / section.source
        try:
            duration_ms = video_duration_ms(path)
        except (OSError, RuntimeError) as exc:
            print(exc, file=sys.stderr)
            return False
        if abs(duration_ms - section.duration_ms) > _DURATION_TOLERANCE_MS:
            print(
                f"Duration mismatch {section.source} file={duration_ms} list={section.duration_ms}",
                file=sys.stderr,
            )
            return False
        print(f"Match {section.source} duration_ms={duration_ms}")
    return True


def _publish_zgq(directory: Path) -> int:
    """Upload the syllabus cuts in order. Files that are not on the list stay local."""
    if not directory.is_dir():
        print(f"Folder not found: {directory}", file=sys.stderr)
        return 1
    if not cos_credentials_configured():
        print("COS credentials are not configured", file=sys.stderr)
        return 1
    present = {path.name for path in directory.glob("*.mp4")}
    expected = {section.source for section in SECTIONS}
    missing = sorted(expected - present)
    if missing:
        print(f"Missing listed videos: {', '.join(missing)}", file=sys.stderr)
        return 1
    extras = sorted(present - expected)
    if extras:
        print(f"Unlisted, not uploaded: {', '.join(extras)}")
    if not _durations_match(directory):
        return 1
    for index, section in enumerate(SECTIONS):
        path = directory / section.source
        print(f"Lesson {index + 1}/{len(SECTIONS)} {section.source}", flush=True)
        hls_dir = Path("/tmp/mg-zgq-hls") / f"{section.lecture:02d}-{section.number:02d}"
        same_mp4 = _content_length(head_object(section.object_key)) == path.stat().st_size
        job = argparse.Namespace(
            file=path,
            course_title=_COURSE_TITLE,
            lesson_title=section.title,
            course_id=_COURSE_ID,
            lesson_id=section.lesson_id,
            object_key=section.object_key,
            hls_dir=None if same_mp4 and _hls_ready(section.object_key) else hls_dir,
            sort_order=index,
        )
        if _publish_one(job) != 0:
            return 1
        if hls_dir.exists():
            shutil.rmtree(hls_dir)
    print(f"Processed {len(SECTIONS)} lessons; new lessons remain drafts until released")
    return 0


def _publish_one(args: argparse.Namespace) -> int:
    """Verify the complete catalog before writing media, then conditionally publish it."""
    if media_course_id(args.object_key) != args.course_id:
        print(f"Refusing object key outside the course directory: {args.object_key}", file=sys.stderr)
        return 1
    if not args.file.is_file():
        print(f"File not found: {args.file}", file=sys.stderr)
        return 1
    if not cos_credentials_configured():
        print("COS credentials are not configured", file=sys.stderr)
        return 1
    duration_ms = video_duration_ms(args.file)
    try:
        current_catalog, etag = _load_catalog()
    except (OSError, ValueError) as exc:
        print(f"Cannot load catalog: {exc}", file=sys.stderr)
        return 1
    catalog = _merge(current_catalog, args, duration_ms)
    payload = json.dumps(catalog, ensure_ascii=False).encode("utf-8")
    if parse_shared_catalog(payload) != catalog:
        print("Invalid or conflicting catalog entry; no files uploaded", file=sys.stderr)
        return 1
    size = args.file.stat().st_size
    current = head_object(args.object_key)
    remote_size = 0
    if current is not None:
        remote_size = int(current.get("Content-Length", current.get("ContentLength", 0)) or 0)
    already = remote_size == size
    if already:
        print(f"Already on COS key={args.object_key} bytes={size}")
    elif not upload_file(args.file, args.object_key, content_type="video/mp4", log_prefix="[TrainingCenter]"):
        print(f"Upload failed key={args.object_key}", file=sys.stderr)
        return 1
    else:
        print(f"Uploaded key={args.object_key} bytes={size} duration_ms={duration_ms}")
    if args.hls_dir is not None and not pack_hls(args.file, args.hls_dir):
        return 1
    if args.hls_dir is not None and not upload_hls(args.hls_dir, args.object_key):
        return 1
    if not upload_bytes(
        payload,
        CATALOG_OBJECT_KEY,
        content_type="application/json",
        log_prefix="[TrainingCenter]",
        forbid_overwrite=not etag,
        if_match=etag,
    ):
        print("Catalog upload failed", file=sys.stderr)
        return 1
    print(f"Catalog {CATALOG_OBJECT_KEY} lesson={args.lesson_title} duration_ms={duration_ms}")
    return 0


def main() -> int:
    """Upload one lesson, or every listed ZGQ cut in that folder."""
    _ = project_root
    args = _parse_args()
    if args.release_lesson:
        return _release(args.course_id, args.release_lesson)
    if args.zgq_dir is not None:
        return _publish_zgq(args.zgq_dir)
    return _publish_one(args)


if __name__ == "__main__":
    raise SystemExit(main())
