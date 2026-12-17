#!/usr/bin/env python3
"""Transcribe the ZGQ course cuts and store markdown next to each video.

Local files keep the source video name (``第1讲01.md`` beside ``第1讲01.mp4``).
COS objects keep the published video key (``chapter-01.md`` beside
``chapter-01.mp4``, ``zgq-02-01.md`` beside ``zgq-02-01.mp4``). Only the
syllabus cuts are transcribed; the superseded originals are not uploaded.

Audio is staged on COS only long enough for DashScope to fetch it.

Usage (repo root, WSL + conda)::

  python scripts/db/transcribe_zgq_lessons.py --dry-run
  python scripts/db/transcribe_zgq_lessons.py \\
    --dir "/mnt/c/Users/roywa/Videos/ZGQ成片"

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
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import httpx2

try:
    from _path_setup import project_root
except ModuleNotFoundError:
    from scripts.db._path_setup import project_root

from config.dashscope_urls import build_dashscope_headers
from config.settings import config
from services.features.training_center.course_storage import course_prefix
from services.features.training_center.zgq_outline import COURSE_ID, SECTIONS, Section
from services.utils.tencent_cos_client import (
    cos_credentials_configured,
    delete_object,
    generate_presigned_get_url,
    head_object,
    upload_bytes,
)

_ASR_MODEL = "qwen-audio-3.1-asr-flash-filetrans"
_SUBMIT_PATH = "services/audio/asr/transcription"
_TASK_PATH = "tasks/{task_id}"
_AUDIO_PREFIX = f"{course_prefix(COURSE_ID)}asr-audio/"
_WORK = Path("/tmp/zgq-asr")
_COMPLETE = "<!-- zgq-transcript-complete -->"
_TERMINAL = frozenset({"SUCCEEDED", "FAILED", "CANCELED", "UNKNOWN"})
_MAX_WAIT_SEC = 2700.0
_PRESIGN_SEC = 43200
_NET_ERRORS = (
    httpx2.HTTPError,
    ConnectionError,
    TimeoutError,
    OSError,
    ValueError,
    TypeError,
    KeyError,
    json.JSONDecodeError,
)
_Outcome = Literal["pending", "done", "fail"]
_Upload = Literal["skip", "uploaded", "pending", "fail"]


@dataclass
class _Job:
    section: Section
    audio_key: str
    mp3: Path
    task_id: str
    started: float


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dir",
        type=Path,
        default=Path("/mnt/c/Users/roywa/Videos/ZGQ成片"),
        help="Folder of source MP4 files",
    )
    parser.add_argument("--only", action="append", default=[], help="Transcribe this source filename")
    parser.add_argument("--jobs", type=int, default=2, help="How many DashScope tasks may run at once")
    parser.add_argument("--dry-run", action="store_true", help="Print the video-to-markdown mapping and exit")
    return parser.parse_args()


def _ffmpeg_bin() -> Path | None:
    sibling = Path(sys.executable).resolve().parent / "ffmpeg"
    if sibling.is_file():
        return sibling
    found = shutil.which("ffmpeg")
    if found is None:
        return None
    return Path(found)


def _content_length(head: dict[str, Any] | None) -> int:
    if head is None:
        return 0
    raw = head.get("Content-Length", head.get("ContentLength", 0))
    if isinstance(raw, bool) or not isinstance(raw, (int, str)):
        return 0
    try:
        return int(raw)
    except ValueError:
        return 0


def _local_md(directory: Path, section: Section) -> Path:
    return directory / f"{Path(section.source).stem}.md"


def _cos_md_key(section: Section) -> str:
    if not section.object_key.endswith(".mp4"):
        raise ValueError(f"Video key does not end in .mp4: {section.object_key}")
    return f"{section.object_key[:-4]}.md"


def _local_ready(path: Path, section: Section) -> bool:
    if not path.is_file():
        return False
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return False
    linked = f"视频：{section.source}" in text and f"对象：{section.object_key}" in text
    return linked and text.rstrip().endswith(_COMPLETE)


def _put_markdown(path: Path, key: str) -> bool:
    try:
        data = path.read_bytes()
    except OSError as exc:
        print(f"Read failed {path}: {exc}", file=sys.stderr)
        return False
    if not upload_bytes(data, key, content_type="text/markdown", log_prefix="[ZGQTranscript]"):
        print(f"COS markdown upload failed key={key}", file=sys.stderr)
        return False
    remote = _content_length(head_object(key))
    if remote != len(data):
        print(f"COS markdown size mismatch key={key} local={len(data)} remote={remote}", file=sys.stderr)
        return False
    print(f"Uploaded key={key} bytes={len(data)}", flush=True)
    return True


def _ensure_uploaded(directory: Path, section: Section) -> _Upload:
    """Upload a finished local markdown file, or report that transcription is still required."""
    path = _local_md(directory, section)
    if not _local_ready(path, section):
        return "pending"
    key = _cos_md_key(section)
    if _content_length(head_object(key)) == path.stat().st_size:
        return "skip"
    if _put_markdown(path, key):
        return "uploaded"
    return "fail"


def _clock(milliseconds: int) -> str:
    total = max(milliseconds, 0) // 1000
    hours, rem = divmod(total, 3600)
    minutes, seconds = divmod(rem, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


def _milliseconds(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0
    return int(value)


def _sentence_rows(payload: dict[str, Any]) -> list[tuple[int, str]]:
    """Pull timestamped sentences, or the whole transcript when sentences are absent."""
    transcripts = payload.get("transcripts")
    if not isinstance(transcripts, list):
        text = payload.get("text")
        if isinstance(text, str) and text.strip():
            return [(0, " ".join(text.split()))]
        return []
    rows: list[tuple[int, str]] = []
    for item in transcripts:
        if not isinstance(item, dict):
            continue
        sentences = item.get("sentences")
        if isinstance(sentences, list) and sentences:
            for sentence in sentences:
                if not isinstance(sentence, dict):
                    continue
                spoken = sentence.get("text")
                if isinstance(spoken, str) and spoken.strip():
                    rows.append((_milliseconds(sentence.get("begin_time")), " ".join(spoken.split())))
            continue
        spoken = item.get("text")
        if isinstance(spoken, str) and spoken.strip():
            rows.append((_milliseconds(item.get("begin_time")), " ".join(spoken.split())))
    return rows


def _markdown(section: Section, rows: list[tuple[int, str]]) -> str:
    lines = [
        f"# {section.title}",
        "",
        f"- 视频：{section.source}",
        f"- 对象：{section.object_key}",
        f"- 讲次：{section.heading}",
        f"- 时长：{section.duration_ms}",
        f"- 模型：{_ASR_MODEL}",
        "",
        "## 转写",
        "",
    ]
    for begin, text in rows:
        lines.append(f"[{_clock(begin)}] {text}")
        lines.append("")
    lines.append(_COMPLETE)
    lines.append("")
    return "\n".join(lines)


def _write_local(path: Path, text: str) -> None:
    temporary = path.with_suffix(".md.part")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


def _extract_command(ffmpeg: Path, source: Path, dest: Path) -> list[str]:
    command = [str(ffmpeg)]
    if shutil.which("ionice"):
        command = ["ionice", "-c", "2", "-n", "7", *command]
    if shutil.which("nice"):
        command = ["nice", "-n", "10", *command]
    command.extend(
        [
            "-nostdin",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(source),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-c:a",
            "libmp3lame",
            "-b:a",
            "64k",
            "-threads",
            "1",
            str(dest),
        ]
    )
    return command


def _extract(source: Path, dest: Path, ffmpeg: Path) -> bool:
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run(_extract_command(ffmpeg, source, dest), check=True, timeout=1800, capture_output=True)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as exc:
        stderr = getattr(exc, "stderr", b"")
        detail = stderr.decode("utf-8", errors="replace")[-400:] if isinstance(stderr, bytes) else ""
        print(f"Audio extract failed {source.name}: {exc} {detail}", file=sys.stderr)
        return False
    if not dest.is_file() or dest.stat().st_size < 1000:
        print(f"Audio extract was empty {source.name}", file=sys.stderr)
        return False
    print(f"Audio {source.name} bytes={dest.stat().st_size}", flush=True)
    return True


def _resolve_api_key() -> str:
    for candidate in (config.DASHSCOPE_API_KEY, config.QWEN_API_KEY):
        if candidate and str(candidate).strip():
            return str(candidate).strip()
    raise ValueError("DashScope API key is not configured")


def _raise_for_status(response: Any) -> None:
    try:
        response.raise_for_status()
    except httpx2.HTTPError as exc:
        status = getattr(response, "status_code", 0)
        try:
            detail = str(response.text)[:300]
        except (UnicodeError, httpx2.HTTPError, OSError, AttributeError):
            detail = ""
        raise ValueError(f"DashScope HTTP {status}: {detail}") from exc


def _submit(client: httpx2.Client, file_url: str) -> str:
    payload = {
        "model": _ASR_MODEL,
        "input": {"file_urls": [file_url]},
        "parameters": {"channel_id": [0], "language_hints": ["zh", "en"]},
    }
    headers = build_dashscope_headers(
        _resolve_api_key(),
        workspace_id=config.DASHSCOPE_WORKSPACE_ID,
        extra={"X-DashScope-Async": "enable"},
    )
    response = client.post(f"{config.DASHSCOPE_API_URL}{_SUBMIT_PATH}", headers=headers, json=payload)
    _raise_for_status(response)
    body = response.json()
    output = body.get("output") if isinstance(body, dict) else None
    task_id = output.get("task_id") if isinstance(output, dict) else None
    if not isinstance(task_id, str) or not task_id:
        raise ValueError("DashScope ASR submit returned no task_id")
    return task_id


def _fetch_output(client: httpx2.Client, task_id: str) -> dict[str, Any]:
    headers = build_dashscope_headers(
        _resolve_api_key(),
        workspace_id=config.DASHSCOPE_WORKSPACE_ID,
        content_type=None,
    )
    response = client.get(f"{config.DASHSCOPE_API_URL}{_TASK_PATH.format(task_id=task_id)}", headers=headers)
    _raise_for_status(response)
    body = response.json()
    if not isinstance(body, dict):
        raise ValueError("DashScope task response was not an object")
    output = body.get("output")
    if not isinstance(output, dict):
        raise ValueError("DashScope task response had no output")
    return output


def _transcription_urls(output: dict[str, Any]) -> list[str]:
    urls: list[str] = []
    results = output.get("results")
    if isinstance(results, list):
        for item in results:
            if not isinstance(item, dict):
                continue
            status = str(item.get("subtask_status", "SUCCEEDED")).upper()
            link = item.get("transcription_url")
            if status == "SUCCEEDED" and isinstance(link, str) and link and link not in urls:
                urls.append(link)
    single = output.get("result")
    if isinstance(single, dict):
        link = single.get("transcription_url")
        if isinstance(link, str) and link and link not in urls:
            urls.append(link)
    return urls


def _download_part(client: httpx2.Client, url: str) -> dict[str, Any]:
    response = client.get(url)
    _raise_for_status(response)
    body = response.json()
    if not isinstance(body, dict):
        raise ValueError("Transcription result was not an object")
    return body


def _save_raw(section: Section, parts: list[dict[str, Any]]) -> None:
    directory = _WORK / "raw"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{section.lesson_id}.json"
    path.write_text(json.dumps({"parts": parts}, ensure_ascii=False), encoding="utf-8")


def _stage_audio(mp3: Path, key: str) -> str | None:
    try:
        data = mp3.read_bytes()
    except OSError as exc:
        print(f"Read failed {mp3}: {exc}", file=sys.stderr)
        return None
    if len(data) < 1000:
        print(f"Audio too small key={key}", file=sys.stderr)
        return None
    if not upload_bytes(data, key, content_type="audio/mpeg", log_prefix="[ZGQTranscript]"):
        print(f"COS audio upload failed key={key}", file=sys.stderr)
        return None
    signed = generate_presigned_get_url(key, expired=_PRESIGN_SEC)
    if not signed:
        print(f"Presign failed key={key}", file=sys.stderr)
        return None
    return signed


def _cleanup(job: _Job) -> None:
    delete_object(job.audio_key)
    try:
        job.mp3.unlink(missing_ok=True)
    except OSError as exc:
        print(f"Could not remove {job.mp3}: {exc}", file=sys.stderr)


def _start(client: httpx2.Client, directory: Path, section: Section, ffmpeg: Path) -> _Job | None:
    source = directory / section.source
    if not source.is_file():
        print(f"Missing {source}", file=sys.stderr)
        return None
    mp3 = _WORK / "audio" / f"{section.lesson_id}.mp3"
    print(f"Extract {section.source}", flush=True)
    if not _extract(source, mp3, ffmpeg):
        return None
    audio_key = f"{_AUDIO_PREFIX}{section.lesson_id}.mp3"
    signed = _stage_audio(mp3, audio_key)
    if signed is None:
        mp3.unlink(missing_ok=True)
        return None
    try:
        task_id = _submit(client, signed)
    except _NET_ERRORS as exc:
        print(f"Submit failed {section.source}: {exc}", file=sys.stderr)
        delete_object(audio_key)
        mp3.unlink(missing_ok=True)
        return None
    print(f"Submitted {section.source} task={task_id}", flush=True)
    return _Job(section=section, audio_key=audio_key, mp3=mp3, task_id=task_id, started=time.monotonic())


def _store_transcript(client: httpx2.Client, directory: Path, job: _Job, output: dict[str, Any]) -> _Outcome:
    urls = _transcription_urls(output)
    if not urls:
        print(f"No transcription URL {job.section.source}", file=sys.stderr)
        return "fail"
    parts: list[dict[str, Any]] = []
    rows: list[tuple[int, str]] = []
    try:
        for link in urls:
            part = _download_part(client, link)
            parts.append(part)
            rows.extend(_sentence_rows(part))
    except _NET_ERRORS as exc:
        print(f"Result download failed {job.section.source}: {exc}", file=sys.stderr)
        return "pending"
    if parts:
        _save_raw(job.section, parts)
    if not rows:
        print(f"Empty transcript {job.section.source}", file=sys.stderr)
        return "fail"
    local = _local_md(directory, job.section)
    try:
        _write_local(local, _markdown(job.section, rows))
    except OSError as exc:
        print(f"Write failed {local}: {exc}", file=sys.stderr)
        return "fail"
    print(f"Wrote {local.name} sentences={len(rows)}", flush=True)
    _put_markdown(local, _cos_md_key(job.section))
    if _local_ready(local, job.section):
        return "done"
    return "fail"


def _advance(client: httpx2.Client, directory: Path, job: _Job) -> _Outcome:
    if time.monotonic() - job.started > _MAX_WAIT_SEC:
        print(f"Timed out {job.section.source}", file=sys.stderr)
        return "fail"
    try:
        output = _fetch_output(client, job.task_id)
    except _NET_ERRORS as exc:
        print(f"Poll {job.section.source}: {exc}", file=sys.stderr)
        return "pending"
    status = str(output.get("task_status") or "").upper()
    if status not in _TERMINAL:
        return "pending"
    if status != "SUCCEEDED":
        message = output.get("message") or output.get("code") or status
        print(f"Task {status} {job.section.source}: {message}", file=sys.stderr)
        return "fail"
    return _store_transcript(client, directory, job, output)


def _poll_active(
    client: httpx2.Client,
    directory: Path,
    active: list[_Job],
    failed: set[str],
) -> tuple[list[_Job], set[str]]:
    still: list[_Job] = []
    for job in active:
        outcome = _advance(client, directory, job)
        if outcome == "pending":
            still.append(job)
            continue
        _cleanup(job)
        if outcome == "fail":
            failed.add(job.section.source)
    return still, failed


def _acquire_lock() -> bool:
    _WORK.mkdir(parents=True, exist_ok=True)
    lock = _WORK / "run.lock"
    if lock.is_file():
        raw = lock.read_text(encoding="utf-8").strip()
        if raw.isdigit() and Path(f"/proc/{raw}").exists():
            print(f"Transcription already running pid={raw}", file=sys.stderr)
            return False
    lock.write_text(str(os.getpid()), encoding="utf-8")
    return True


def _release_lock() -> None:
    lock = _WORK / "run.lock"
    try:
        current = lock.read_text(encoding="utf-8").strip()
    except OSError:
        return
    if current == str(os.getpid()):
        lock.unlink(missing_ok=True)


def _selected(only: list[str]) -> list[Section] | None:
    wanted = set(only)
    unknown = sorted(wanted - {section.source for section in SECTIONS})
    if unknown:
        print(f"Unknown videos: {', '.join(unknown)}", file=sys.stderr)
        return None
    return [section for section in SECTIONS if not wanted or section.source in wanted]


def _print_mapping(directory: Path, selected: list[Section]) -> None:
    for section in selected:
        print(f"{section.source}\t{_local_md(directory, section).name}\t{_cos_md_key(section)}")


def _queue(directory: Path, selected: list[Section], failed: set[str]) -> list[Section]:
    queue: list[Section] = []
    for section in selected:
        state = _ensure_uploaded(directory, section)
        if state == "pending":
            queue.append(section)
        elif state == "fail":
            failed.add(section.source)
            print(f"Upload pending {section.source}", flush=True)
        else:
            print(f"Skip {section.source}", flush=True)
    return queue


def _transcribe(directory: Path, selected: list[Section], jobs: int, ffmpeg: Path) -> set[str]:
    failed: set[str] = set()
    queue = _queue(directory, selected, failed)
    active: list[_Job] = []
    beat = time.monotonic()
    client = httpx2.Client(timeout=60.0)
    try:
        while queue or active:
            active, failed = _poll_active(client, directory, active, failed)
            started = False
            if queue and len(active) < jobs:
                section = queue.pop(0)
                job = _start(client, directory, section, ffmpeg)
                if job is None:
                    failed.add(section.source)
                else:
                    active.append(job)
                started = True
            if started or not active:
                continue
            time.sleep(5)
            if time.monotonic() - beat >= 60:
                print(f"Working {', '.join(job.section.source for job in active)}", flush=True)
                beat = time.monotonic()
    finally:
        client.close()
        for job in active:
            _cleanup(job)
    return failed


def _still_missing(directory: Path, selected: list[Section]) -> set[str]:
    missing: set[str] = set()
    for section in selected:
        state = _ensure_uploaded(directory, section)
        if state in {"pending", "fail"}:
            missing.add(section.source)
    return missing


def main() -> int:
    """Transcribe the listed cuts, then upload each markdown beside its video object."""
    _ = project_root
    args = _parse_args()
    selected = _selected(args.only)
    if selected is None:
        return 1
    if args.dry_run:
        _print_mapping(args.dir, selected)
        return 0
    if not args.dir.is_dir():
        print(f"Folder not found: {args.dir}", file=sys.stderr)
        return 1
    if not cos_credentials_configured():
        print("COS credentials are not configured", file=sys.stderr)
        return 1
    ffmpeg = _ffmpeg_bin()
    if ffmpeg is None:
        print("ffmpeg is not installed", file=sys.stderr)
        return 1
    if not _acquire_lock():
        return 1
    jobs = min(3, max(1, args.jobs))
    print(f"Lessons {len(selected)} jobs={jobs}", flush=True)
    try:
        failed = _transcribe(args.dir, selected, jobs, ffmpeg)
        failed.update(_still_missing(args.dir, selected))
    finally:
        _release_lock()
    done = [section.source for section in selected if section.source not in failed]
    print(f"Done {len(done)}/{len(selected)}", flush=True)
    if failed:
        print(f"Failed: {', '.join(sorted(failed))}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
