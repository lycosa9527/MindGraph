"""Alembic migration runner (leaf module — keeps ``config.database`` import graph acyclic).

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import logging
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

from alembic.command import upgrade as alembic_upgrade
from alembic.config import Config as AlembicConfig
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory

from scripts.db.migration_urls import configure_rls_migration_environment
from scripts.db.rls_roles_bootstrap import ensure_rls_roles_exist

logger = logging.getLogger(__name__)


def lock_migration_session(connection: Connection) -> None:
    """Serialize online Alembic runs on the dedicated, unpooled DDL connection.

    Session locks survive per-revision commits and are released by the physical
    disconnect, including after a failed migration. End the lock transaction
    before Alembic inspects the connection and takes over transaction control.
    """
    with connection.begin():
        connection.execute(text("SET LOCAL lock_timeout = '1h'"))
        connection.execute(text("SELECT pg_advisory_lock(hashtextextended('mindgraph:alembic', 0))"))


def _current_revision(engine: Engine) -> str | None:
    """Distinguish a missing version table from a failed read or divergent heads."""
    with engine.connect() as connection:
        return MigrationContext.configure(connection).get_current_revision()


def run_alembic_upgrade(
    *,
    alembic_ini: str,
    alembic_script_dir: str,
    project_root: Path,
    engine: Engine,
) -> None:
    """Apply pending Alembic migrations when the DB revision is behind head."""
    roles_ok, roles_msg = ensure_rls_roles_exist()
    if not roles_ok:
        raise RuntimeError(f"RLS PostgreSQL bootstrap failed before Alembic: {roles_msg}")
    if roles_msg != "RLS roles already exist":
        logger.info("[Database] %s", roles_msg)
    configure_rls_migration_environment()

    alembic_cfg = AlembicConfig(alembic_ini)
    alembic_cfg.set_main_option("script_location", alembic_script_dir)
    alembic_cfg.set_main_option("prepend_sys_path", str(project_root))
    script_dir = ScriptDirectory.from_config(alembic_cfg)
    head_rev = script_dir.get_current_head()

    if head_rev is None:
        raise RuntimeError("Alembic script directory has no head revision; cannot verify schema.")

    current_rev = _current_revision(engine)
    if current_rev == head_rev:
        logger.info("[Database] Schema is up to date (revision %s)", current_rev)
        return

    if current_rev is None:
        logger.info("[Database] No alembic_version found — running initial migration")
    else:
        logger.info(
            "[Database] Pending migration: %s → %s",
            current_rev,
            head_rev,
        )

    # env.py acquires the lock before Alembic reads its starting revision.
    alembic_upgrade(alembic_cfg, "head")
    actual = _current_revision(engine)
    if actual != head_rev:
        raise RuntimeError(f"Runtime database is at {actual}, expected {head_rev} after Alembic upgrade")
    logger.info("[Database] Alembic upgrade to head completed")
