#!/usr/bin/env python3
"""Check ZGQ source cuts, or explicitly publish adaptive HLS without replacing the original stream."""

import argparse
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

try:
    from _path_setup import project_root
except ModuleNotFoundError:
    from scripts.db._path_setup import project_root

from scripts.db.publish_training_center_lesson import pack_hls, upload_hls, video_duration_ms
from services.features.training_center.hls_access import RENDITIONS, hls_prefix, master_playlist, parse_hls_playlist
from services.features.training_center.shared_catalog import load_shared_catalog
from services.features.training_center.zgq_outline import COURSE_ID, SECTIONS, Section
from services.utils.tencent_cos_client import get_object_bytes, head_object, upload_bytes


def _key(section: Section) -> str:
    return f"{section.lecture:02d}-{section.number:02d}"


def encode_renditions(source: Path, directory: Path, ffmpeg: Path | None) -> None:
    """Build a complete aligned ladder locally before writing a single object."""
    starts = None
    for quality in RENDITIONS:
        folder = directory / quality
        if not pack_hls(source, folder, quality=quality, ffmpeg=ffmpeg):
            raise RuntimeError(f"Could not encode {quality}")
        playlist = parse_hls_playlist((folder / "index.m3u8").read_text(encoding="utf-8"))
        if not playlist or (starts is not None and starts != playlist.starts):
            raise RuntimeError(f"Unaligned or invalid {quality} playlist")
        starts = playlist.starts


def _publish(section: Section, source: Path, ffmpeg: Path | None) -> None:
    prefix = hls_prefix(section.object_key)
    marker = f"{prefix}master.m3u8"
    if get_object_bytes(marker, max_bytes=4096, raise_on_error=True) is not None:
        print(f"Already published {_key(section)}")
        return
    with TemporaryDirectory(prefix="mg-course-ladder-") as scratch:
        directory = Path(scratch)
        encode_renditions(source, directory, ffmpeg)
        for quality in RENDITIONS:
            if not upload_hls(directory / quality, section.object_key, quality=quality):
                raise RuntimeError(f"Upload failed: {quality}")
            key = f"{prefix}{quality}/index.m3u8"
            if get_object_bytes(key, raise_on_error=True) != (directory / quality / "index.m3u8").read_bytes():
                raise RuntimeError(f"Could not verify {quality}")
    master = master_playlist().encode()
    if not upload_bytes(master, marker, content_type="application/vnd.apple.mpegurl", forbid_overwrite=True):
        raise RuntimeError("Master upload failed")
    if get_object_bytes(marker, raise_on_error=True) != master:
        raise RuntimeError("Master verification failed")


def main() -> int:
    """Dry-run by default. Only the 30 known lessons can be processed."""
    _ = project_root
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zgq-dir", required=True, type=Path)
    parser.add_argument("--only", choices=[_key(section) for section in SECTIONS])
    parser.add_argument("--ffmpeg", type=Path, help="Optional explicit path to an FFmpeg binary with libx264")
    parser.add_argument("--publish", action="store_true", help="Encode and upload new renditions to shared COS")
    args = parser.parse_args()
    course = next((item for item in load_shared_catalog()["courses"] if item["id"] == COURSE_ID), None)
    if not course:
        parser.error("Shared course unavailable")
    media = {lesson["id"]: lesson["object_key"] for lesson in course["lessons"]}
    selected = [section for section in SECTIONS if not args.only or args.only == _key(section)]
    try:
        for section in selected:
            source = args.zgq_dir / section.source
            if media.get(section.lesson_id) != section.object_key:
                raise RuntimeError(f"Lesson mismatch: {section.source}")
            meta = head_object(section.object_key) or {}
            size = int(meta.get("Content-Length") or meta.get("ContentLength") or 0)
            if size != source.stat().st_size or abs(video_duration_ms(source) - section.duration_ms) > 1500:
                raise RuntimeError(f"Source mismatch: {section.source}")
        print(f"Checked {len(selected)} source(s)", flush=True)
        if args.publish:
            for section in selected:
                _publish(section, args.zgq_dir / section.source, args.ffmpeg)
    except (OSError, ValueError, RuntimeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
