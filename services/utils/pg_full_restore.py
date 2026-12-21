"""
Shared replace-all pg_restore used by CLI import and admin restore.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import Engine

from config.database import libpq_database_url
from scripts.db.rls_roles_bootstrap import ensure_postgresql_extensions
from services.utils.error_types import DATABASE_ERRORS
from services.utils.pg_client_binaries import find_pg_client_binary
from services.utils.pg_restore_prep import (
    build_pg_restore_toc_for_migrate_role,
    wipe_public_schema_before_restore,
)
from utils.db_rls.roles_sql import build_grants_sql

logger = logging.getLogger(__name__)


def restore_dump_replacing_database(
    db_url: str,
    backup_path: Path,
    db_engine: Engine | None = None,
    *,
    allow_password_prompt: bool = False,
) -> tuple[bool, str]:
    """
    Wipe ``public`` and load a custom-format dump as the migrate role.

    Returns ``(success, error_message)``. ``error_message`` is empty on success.
    """
    pg_restore = find_pg_client_binary("pg_restore")
    if not pg_restore:
        return False, "pg_restore not found. Install PostgreSQL client tools."

    if not wipe_public_schema_before_restore(db_url, db_engine):
        return False, "Failed to prepare database (drop public schema)"

    ext_ok, ext_msg = ensure_postgresql_extensions(db_url, allow_password_prompt=False)
    if not ext_ok and allow_password_prompt:
        ext_ok, ext_msg = ensure_postgresql_extensions(db_url, allow_password_prompt=True)
    if not ext_ok:
        logger.warning(
            "Could not pre-install PostgreSQL extensions before restore: %s. "
            "If restore fails on CREATE EXTENSION, run: "
            'sudo -u postgres psql -d mindgraph -c "CREATE EXTENSION IF NOT EXISTS pg_stat_statements; '
            'CREATE EXTENSION IF NOT EXISTS pg_trgm;"',
            ext_msg,
        )

    toc_path = build_pg_restore_toc_for_migrate_role(
        backup_path,
        find_pg_restore=find_pg_client_binary,
    )

    cmd = [
        pg_restore,
        "--no-owner",
        "--single-transaction",
        "-d",
        libpq_database_url(db_url),
    ]
    if toc_path is not None:
        cmd.extend(["-L", str(toc_path)])
    cmd.append(str(backup_path))
    result = subprocess.run(cmd, capture_output=True, timeout=3600, check=False, text=True)

    if result.returncode != 0:
        stderr = (result.stderr or "")[:1000]
        logger.error("pg_restore failed (exit %d): %s", result.returncode, stderr)
        return False, stderr or "pg_restore failed"

    _reapply_grants_after_restore(db_engine)
    return True, ""


def _reapply_grants_after_restore(db_engine: Engine | None) -> None:
    """Restore migrate/app grants after the archive reload."""
    if db_engine is None:
        return
    try:
        with db_engine.begin() as conn:
            conn.execute(text(build_grants_sql()))
        logger.info("Re-applied RLS role grants after pg_restore")
    except DATABASE_ERRORS as exc:
        logger.warning("Could not re-apply grants after restore: %s", exc)
