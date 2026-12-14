"""Store personal-knowledge markdown where VibeFlow already watches.

The pipeline watches ``vibeflow/source/``. The server name is the next folder,
so local objects are ``vibeflow/source/dev_roy/{user}/{package}/{document}/``.
The table-of-contents manifest lives under ``{owner}/knowledge/toc/`` so it is not embedded.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Dict, List
from urllib.parse import quote

from services.knowledge.package_rag_scope import PackageRagScope
from services.knowledge.personal_knowledge_log import log_personal_knowledge
from services.knowledge.vibeflow_cut import VibeflowPiece
from services.utils.aliyun_oss_client import (
    delete_object,
    get_oss_bucket,
    list_prefix,
    oss_credentials_configured,
)

logger = logging.getLogger(__name__)

try:
    from oss2.exceptions import OssError as _OssError
except ImportError:
    _OssError = None

VIBE_SOURCE_ROOT = "vibeflow/source"
TOC_ROOT = "knowledge/toc"


def vibe_owner_prefix() -> str:
    """First segment of ``OSS_KEY_PREFIX`` (``dev_roy`` when the backup prefix is ``dev_roy/backups``)."""
    prefix = os.getenv("OSS_KEY_PREFIX", "").strip().strip("/")
    head = prefix.split("/", 1)[0] if prefix else ""
    return head or "local"


def document_prefix(user_id: int, package_id: int, document_id: int) -> str:
    """Object prefix for one personal-knowledge document, inside the watched pipeline root."""
    return f"{VIBE_SOURCE_ROOT}/{vibe_owner_prefix()}/{user_id}/{package_id}/{document_id}"


def legacy_document_prefix(user_id: int, package_id: int, document_id: int) -> str:
    """Earlier prefix that sat outside the pipeline watch root."""
    return f"{vibe_owner_prefix()}/{VIBE_SOURCE_ROOT}/{user_id}/{package_id}/{document_id}"


def toc_object_key(user_id: int, package_id: int, document_id: int, revision: str | None = None) -> str:
    """Keep staged manifests outside both the watched prefix and the legacy TOC listing."""
    if revision:
        return f"{vibe_owner_prefix()}/knowledge/revisions/{user_id}/{package_id}/{document_id}/{revision}.json"
    return f"{vibe_owner_prefix()}/{TOC_ROOT}/{user_id}/{package_id}/{document_id}.json"


def _revision_prefix(user_id: int, package_id: int, document_id: int, revision: str) -> str:
    return f"{document_prefix(user_id, package_id, document_id)}/_revisions/{revision}"


def _tag_header(tags: Dict[str, str]) -> str:
    return "&".join(f"{quote(key, safe='')}={quote(value, safe='')}" for key, value in tags.items())


def _oss_errors() -> tuple:
    errors: List[type] = [OSError, TimeoutError, RuntimeError, ValueError]
    if _OssError is not None:
        errors.insert(0, _OssError)
    return tuple(errors)


def _put_bytes(key: str, payload: bytes, content_type: str, tags: Dict[str, str] | None = None) -> bool:
    bucket = get_oss_bucket()
    if bucket is None:
        return False
    headers = {"Content-Type": content_type}
    if tags:
        headers["x-oss-tagging"] = _tag_header(tags)
    try:
        bucket.put_object(key, payload, headers=headers)
    except _oss_errors() as exc:
        logger.error("[VibeFlow] put failed key=%s: %s", key, exc)
        return False
    return True


def upload_pieces(
    user_id: int,
    package_id: int,
    document_id: int,
    pieces: List[VibeflowPiece],
    revision: str,
) -> bool:
    """Stage immutable pieces and a manifest. Only the SQL pointer publishes them."""
    if not oss_credentials_configured():
        log_personal_knowledge(
            "oss_refused",
            reason="oss_not_configured",
            user=user_id,
            package=package_id,
            document=document_id,
        )
        return False
    if not pieces or len({(piece.section_number, piece.index) for piece in pieces}) != len(pieces):
        log_personal_knowledge(
            "oss_refused",
            reason="duplicate_piece_key" if pieces else "no_pieces",
            user=user_id,
            package=package_id,
            document=document_id,
        )
        return False
    prefix = _revision_prefix(user_id, package_id, document_id, revision)
    server = vibe_owner_prefix()
    log_personal_knowledge(
        "sending_oss",
        user=user_id,
        package=package_id,
        document=document_id,
        pieces=len(pieces),
        server=server,
        prefix=prefix,
    )
    manifest: List[Dict[str, Any]] = []
    for piece in pieces:
        name = f"{piece.index:04d}.md"
        key = f"{prefix}/{piece.section_number}/{name}"
        body = piece.text
        if piece.title:
            body = f"# {piece.title}\n\n{piece.text}"
        tags = {
            "user_id": str(user_id),
            "package_id": str(package_id),
            "document_id": str(document_id),
            "server": server,
            "section_number": piece.section_number,
        }
        if not _put_bytes(key, body.encode("utf-8"), "text/markdown; charset=utf-8", tags):
            log_personal_knowledge(
                "oss_failed",
                user=user_id,
                package=package_id,
                document=document_id,
                section=piece.section_number,
                index=piece.index,
                written=len(manifest),
            )
            return False
        manifest.append(
            {
                "section_number": piece.section_number,
                "title": piece.title,
                "index": piece.index,
                "key": key,
            }
        )
    manifest_key = toc_object_key(user_id, package_id, document_id, revision)
    payload = json.dumps(manifest, ensure_ascii=False).encode("utf-8")
    if not _put_bytes(manifest_key, payload, "application/json"):
        log_personal_knowledge(
            "oss_failed",
            reason="manifest",
            user=user_id,
            package=package_id,
            document=document_id,
            objects=len(manifest),
        )
        return False
    log_personal_knowledge(
        "oss_stored",
        user=user_id,
        package=package_id,
        document=document_id,
        objects=len(manifest),
        server=server,
    )
    return True


def delete_revision(user_id: int, package_id: int, document_id: int, revision: str | None) -> None:
    """Remove one retired publication, never a concurrently staged or newer revision."""
    log_personal_knowledge(
        "clearing_oss",
        user=user_id,
        package=package_id,
        document=document_id,
    )
    root = document_prefix(user_id, package_id, document_id)
    if revision:
        prefixes = (_revision_prefix(user_id, package_id, document_id, revision),)
    else:
        prefixes = (root, legacy_document_prefix(user_id, package_id, document_id))
    for prefix in prefixes:
        for item in list_prefix(prefix):
            key = str(item["key"])
            if not revision and key.startswith(f"{root}/_revisions/"):
                continue
            delete_object(key)
    delete_object(toc_object_key(user_id, package_id, document_id, revision))


def delete_document_objects(user_id: int, package_id: int, document_id: int) -> None:
    """After a document deletion, also sweep abandoned revisions from interrupted uploads."""
    delete_revision(user_id, package_id, document_id, None)
    for prefix in (
        f"{document_prefix(user_id, package_id, document_id)}/_revisions",
        f"{vibe_owner_prefix()}/knowledge/revisions/{user_id}/{package_id}/{document_id}",
    ):
        for item in list_prefix(prefix):
            delete_object(str(item["key"]))


def read_object_text(key: str) -> str:
    """Read one object as UTF-8 text."""
    bucket = get_oss_bucket()
    if bucket is None:
        return ""
    try:
        result = bucket.get_object(key)
        return result.read().decode("utf-8")
    except _oss_errors() as exc:
        logger.warning("[VibeFlow] read failed key=%s: %s", key, exc)
        return ""


def load_package_manifest(user_id: int, scope: PackageRagScope) -> List[Dict[str, Any]]:
    """Read only the revisions selected by PostgreSQL, including legacy documents."""
    entries: List[Dict[str, Any]] = []
    for document_id in scope.document_ids:
        revision = scope.revisions.get(document_id)
        raw = read_object_text(toc_object_key(user_id, scope.package_id, document_id, revision))
        if not raw:
            continue
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, list):
            entries.extend(entry for entry in parsed if isinstance(entry, dict))
    return entries
