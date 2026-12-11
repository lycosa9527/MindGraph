"""
Database Configuration for MindGraph Authentication
Author: lycosa9527
Made by: MindSpring Team

SQLAlchemy database setup and session management.

Schema management is handled by Alembic (see ``alembic/`` and ``alembic.ini``).
On startup ``init_db()`` automatically applies any pending Alembic migrations
and then seeds initial data.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import logging
import os
import re
import time
import warnings
from datetime import UTC, datetime
from pathlib import Path

from fastapi import Request
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import sessionmaker

from config import db_sessions
from config.database_alembic import run_alembic_upgrade as _run_alembic_upgrade_impl
from config.db_pool_budget import (
    ADMIN_RESERVE_CONNECTIONS,
    DEFAULT_ASYNC_MAX_OVERFLOW,
    DEFAULT_ASYNC_POOL_SIZE,
    DEFAULT_SYNC_MAX_OVERFLOW,
    DEFAULT_SYNC_POOL_SIZE,
    SUPERUSER_RESERVED_CONNECTIONS,
    celery_process_slots,
    connection_demand,
    per_process_connections,
    uvicorn_worker_slots,
)
from models.domain.registry import Base, Organization
from services.diagram.postgres_text import pg_json_dumps
from services.redis.redis_client import RedisOps, get_redis, is_redis_available
from services.utils.error_types import DATABASE_ERRORS
from utils.auth.auth_resolution import AUTH_CONTEXT_USER_ATTR
from utils.db.rls_context import (
    RlsContext,
    bind_session_rls_context,
    register_rls_listeners,
    reset_rls_context,
    resolve_rls_context_for_transaction,
    rls_sync_session,
    set_rls_context,
)

logger = logging.getLogger(__name__)

try:
    from utils.auth.invitations import load_invitation_codes
except ImportError:
    load_invitation_codes = None

# Ensure data directory exists for database files
DATA_DIR = Path("data")
DATA_DIR.mkdir(exist_ok=True)


# Database URL from environment variable.
# psycopg3 requires the scheme "postgresql+psycopg://".
# Transparently normalise legacy "postgresql://" and "postgresql+psycopg2://" values
# from existing .env files so no external config change is needed.
def _normalise_db_url(url: str) -> str:
    """Rewrite legacy psycopg2 URL schemes to the psycopg3 scheme."""
    for legacy in ("postgresql+psycopg2://", "postgresql://", "postgres://"):
        if url.startswith(legacy):
            return "postgresql+psycopg://" + url[len(legacy) :]
    return url


_LIBPQ_SCHEME = re.compile(r"^postgresql\+[^/]+://", re.IGNORECASE)


def libpq_database_url(db_url: str) -> str:
    """
    Convert a SQLAlchemy PostgreSQL URL to a libpq-compatible connection URI.

    Strips the +driver suffix (e.g. +psycopg) so pg_dump, pg_restore, and
    psycopg2 accept the string.
    """
    if not db_url:
        return db_url
    return _LIBPQ_SCHEME.sub("postgresql://", db_url, count=1)


_DEFAULT_DB_URL = "postgresql://mindgraph_user:mindgraph_password@localhost:5432/mindgraph"
_RAW_DB_URL = os.getenv("DATABASE_URL")
if _RAW_DB_URL is None:
    warnings.warn(
        "DATABASE_URL environment variable is not set. "
        "Falling back to the insecure default credentials. "
        "This MUST be explicitly configured before deploying to production.",
        stacklevel=2,
    )
    _RAW_DB_URL = _DEFAULT_DB_URL
DATABASE_URL = _normalise_db_url(_RAW_DB_URL)

_RAW_MIGRATION_URL = os.getenv("DATABASE_MIGRATION_URL")
if _RAW_MIGRATION_URL is None:
    DATABASE_MIGRATION_URL = DATABASE_URL
else:
    DATABASE_MIGRATION_URL = _normalise_db_url(_RAW_MIGRATION_URL)

# Create SQLAlchemy engine with proper pool configuration
# PostgreSQL/MySQL pool configuration for production workloads
# - pool_size: Base number of connections to maintain
# - max_overflow: Additional connections allowed beyond pool_size
# - pool_timeout: Seconds to wait for a connection before timeout
# - pool_pre_ping: Check connection validity before using (handles stale connections)
# - pool_recycle: Recycle connections after N seconds (prevents stale connections)

# Per-process pool sizing (each uvicorn worker and each Celery child has its
# own pool). Defaults in ``config.db_pool_budget`` fit four API workers and
# four Celery children inside a 100-connection Postgres, including admin
# sessions and the three slots reserved for superuser. A single worker must
# not be able to check out 150 connections the way the previous 50+100 pool did.
DEFAULT_POOL_TIMEOUT = 60  # Wait time for a connection (seconds)

# Allow environment variable overrides. ``DATABASE_POOL_SIZE`` /
# ``DATABASE_MAX_OVERFLOW`` are kept as legacy aliases that govern the async
# pool (the dominant FastAPI workload).
async_pool_size = int(
    os.getenv("DATABASE_ASYNC_POOL_SIZE") or os.getenv("DATABASE_POOL_SIZE") or str(DEFAULT_ASYNC_POOL_SIZE)
)
async_max_overflow = int(
    os.getenv("DATABASE_ASYNC_MAX_OVERFLOW") or os.getenv("DATABASE_MAX_OVERFLOW") or str(DEFAULT_ASYNC_MAX_OVERFLOW)
)
sync_pool_size = int(os.getenv("DATABASE_SYNC_POOL_SIZE", str(DEFAULT_SYNC_POOL_SIZE)))
sync_max_overflow = int(os.getenv("DATABASE_SYNC_MAX_OVERFLOW", str(DEFAULT_SYNC_MAX_OVERFLOW)))
pool_timeout = int(os.getenv("DATABASE_POOL_TIMEOUT", str(DEFAULT_POOL_TIMEOUT)))

# ---------------------------------------------------------------------------
# Per-connection PostgreSQL safety settings (G1 from db-tuning audit).
#
# These guard the application against runaway queries and idle transactions
# that can pin connections forever and starve the pool.  Each value is an
# env override so operators can tune for different workloads (e.g. raise the
# statement timeout for analytics jobs).
#
# Setting any of these to ``0`` reproduces legacy unbounded behaviour.
# ---------------------------------------------------------------------------
DEFAULT_STATEMENT_TIMEOUT_MS = 60_000
DEFAULT_IDLE_IN_TXN_TIMEOUT_MS = 30_000
DEFAULT_CONNECT_TIMEOUT_S = 10

statement_timeout_ms = int(os.getenv("DATABASE_STATEMENT_TIMEOUT_MS", str(DEFAULT_STATEMENT_TIMEOUT_MS)))
idle_in_txn_timeout_ms = int(os.getenv("DATABASE_IDLE_IN_TXN_TIMEOUT_MS", str(DEFAULT_IDLE_IN_TXN_TIMEOUT_MS)))
connect_timeout_s = int(os.getenv("DATABASE_CONNECT_TIMEOUT_S", str(DEFAULT_CONNECT_TIMEOUT_S)))
application_name = os.getenv(
    "DATABASE_APPLICATION_NAME",
    f"mindgraph-w{os.getpid()}",
)


def _build_connect_args() -> dict:
    """Assemble psycopg3 connect_args from current environment settings.

    ``options`` is forwarded verbatim to libpq, which applies each ``-c key=val``
    pair on every new physical connection.  Zero-valued timeouts are omitted so
    operators can opt back into PostgreSQL's default unlimited behaviour.
    """
    # TIMESTAMP WITHOUT TIME ZONE keeps the session zone's wall clock when the
    # driver sends an aware datetime. The app treats those digits as UTC, so the
    # session must be UTC even when the server default is Asia/Shanghai.
    options_parts: list[str] = ["-c timezone=UTC"]
    if statement_timeout_ms > 0:
        options_parts.append(f"-c statement_timeout={statement_timeout_ms}")
    if idle_in_txn_timeout_ms > 0:
        options_parts.append(f"-c idle_in_transaction_session_timeout={idle_in_txn_timeout_ms}")

    return {
        "application_name": application_name,
        "connect_timeout": connect_timeout_s,
        "options": " ".join(options_parts),
    }


_CONNECT_ARGS = _build_connect_args()


def postgres_libpq_options() -> str:
    """libpq ``options`` string applied to every PostgreSQL connection."""
    return str(_CONNECT_ARGS.get("options") or "")


# ``pool_use_lifo=True`` keeps the most recently used connection at the top
# of the pool (G5).  Under bursty traffic this lets idle connections close
# naturally via ``pool_recycle`` instead of getting refreshed in round-robin
# fashion, which is also friendlier to PgBouncer transaction pooling.
_POOL_USE_LIFO = os.getenv("DATABASE_POOL_USE_LIFO", "true").lower() == "true"

engine = create_engine(
    DATABASE_URL,
    pool_size=sync_pool_size,
    max_overflow=sync_max_overflow,
    pool_timeout=pool_timeout,
    pool_pre_ping=True,
    pool_recycle=1800,
    pool_use_lifo=_POOL_USE_LIFO,
    connect_args=_CONNECT_ARGS,
    json_serializer=pg_json_dumps,
    echo=False,
)
db_sessions.engine = engine

# Sync session factory — ONLY for Celery tasks, migration scripts, and thread
# targets that cannot use async.  All FastAPI routes must use AsyncSessionLocal.
SyncSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
db_sessions.SyncSessionLocal = SyncSessionLocal
SessionLocal = SyncSessionLocal  # backward-compat alias (will be removed)

# ---------------------------------------------------------------------------
# Async engine & session factory  (native async via psycopg3)
# ---------------------------------------------------------------------------
_QUERY_CACHE_SIZE = int(os.getenv("DATABASE_QUERY_CACHE_SIZE", "1200"))

async_engine = create_async_engine(
    DATABASE_URL,
    pool_size=async_pool_size,
    max_overflow=async_max_overflow,
    pool_timeout=pool_timeout,
    pool_pre_ping=True,
    pool_recycle=1800,
    pool_use_lifo=_POOL_USE_LIFO,
    connect_args=_CONNECT_ARGS,
    json_serializer=pg_json_dumps,
    echo=False,
    query_cache_size=_QUERY_CACHE_SIZE,
)
db_sessions.async_engine = async_engine

AsyncSessionLocal = async_sessionmaker(
    async_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)
db_sessions.AsyncSessionLocal = AsyncSessionLocal

register_rls_listeners(async_engine, engine)


def _seed_organizations_if_empty() -> None:
    """Insert organizations when the table is empty (INVITATION_CODES or built-in defaults)."""
    with rls_sync_session(RlsContext.system_bootstrap()) as db:
        _seed_organizations_if_empty_with_session(db)


def _seed_organizations_if_empty_with_session(db) -> None:
    """Seed logic using an open sync session (migrate/system RLS context)."""
    try:
        org_count = db.execute(select(func.count()).select_from(Organization)).scalar_one()
        if org_count != 0:
            logger.info("Organizations already exist, skipping seed")
            return

        env_codes = None
        if load_invitation_codes is not None:
            env_codes = load_invitation_codes()
        seeded_orgs = []
        if env_codes:
            for org_code, (invite, _expiry) in env_codes.items():
                seeded_orgs.append(
                    Organization(
                        code=org_code,
                        name=org_code,
                        invitation_code=invite,
                        created_at=datetime.now(UTC),
                    )
                )
            logger.info("Seeding organizations from .env: %d entries", len(seeded_orgs))
        else:
            seeded_orgs = [
                Organization(
                    code="DEMO-001",
                    name="Demo School for Testing",
                    invitation_code="DEM-9K2",
                    created_at=datetime.now(UTC),
                ),
                Organization(
                    code="SPRING-EDU",
                    name="Springfield Elementary School",
                    invitation_code="SPRN-9K2L1",
                    created_at=datetime.now(UTC),
                ),
                Organization(
                    code="BJ-001",
                    name="Beijing First High School",
                    invitation_code="BJX-4N5",
                    created_at=datetime.now(UTC),
                ),
                Organization(
                    code="SH-042",
                    name="Shanghai International School",
                    invitation_code="SHX-6Q7",
                    created_at=datetime.now(UTC),
                ),
            ]
            logger.info("Seeding default organizations (no INVITATION_CODES in .env)")

        if seeded_orgs:
            db.add_all(seeded_orgs)
            db.commit()
            logger.info("Seeded %d organizations", len(seeded_orgs))

    except DATABASE_ERRORS as e:
        logger.error("Error seeding database: %s", e)
        db.rollback()


_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_ALEMBIC_INI = str(_PROJECT_ROOT / "alembic.ini")
_ALEMBIC_SCRIPT_DIR = str(_PROJECT_ROOT / "alembic")
_MIGRATION_LOCK_KEY = "lock:mindgraph:alembic_migration"
# Baseline create_all can run far longer than two minutes; lock must outlive the migration.
_MIGRATION_LOCK_TTL = 3600
_MIGRATION_WAIT_INTERVAL_SEC = 2.0
_MIGRATION_WAIT_MAX_ATTEMPTS = 1800


class _MigrationLockState:
    """Alembic migration Redis lock holder (no global keyword)."""

    lock_id: str | None = None


def _get_alembic_version_num() -> str | None:
    """Return ``alembic_version.version_num`` or None if missing or unreadable.

    Uses plain SQL instead of Alembic's MigrationContext so workers that are
    waiting on a Redis migration lock do not emit Alembic INFO logs every poll
    (``Context impl PostgresqlImpl`` / ``Will assume transactional DDL``).
    """
    try:
        with engine.connect() as conn:
            result = conn.execute(text("SELECT version_num FROM alembic_version LIMIT 1"))
            row = result.fetchone()
            return str(row[0]) if row else None
    except DATABASE_ERRORS:
        return None


def _acquire_migration_lock() -> bool:
    """Try to acquire a Redis SETNX lock for migration exclusivity.

    Returns True if this process should run the migration, False if another
    worker already holds the lock.  Falls back to True (run anyway) when
    Redis is unavailable (single-worker or dev setup).
    """
    if not is_redis_available():
        return True

    redis = get_redis()
    if redis is None:
        return True

    lock_id = f"{os.getpid()}:{os.urandom(4).hex()}"
    acquired = redis.set(
        _MIGRATION_LOCK_KEY,
        lock_id,
        nx=True,
        ex=_MIGRATION_LOCK_TTL,
    )
    if acquired:
        _MigrationLockState.lock_id = lock_id
        logger.info("[Database] Migration lock acquired (id %s)", lock_id)
        return True

    logger.info("[Database] Migration lock held by another worker — waiting for completion")
    return False


def _release_migration_lock() -> None:
    """Release the Redis migration lock using compare-and-delete.

    Only deletes the key when its value matches the lock_id stored at
    acquisition time, so a worker that outlasts its own TTL cannot
    accidentally evict a lock legitimately held by a different worker.
    """
    if not _MigrationLockState.lock_id:
        return

    if not is_redis_available():
        _MigrationLockState.lock_id = None
        return

    lock_id = _MigrationLockState.lock_id
    _MigrationLockState.lock_id = None

    try:
        RedisOps.compare_and_delete(_MIGRATION_LOCK_KEY, lock_id)
    except DATABASE_ERRORS as exc:
        logger.debug("[Database] Migration lock release (non-critical): %s", exc)


def _pool_demand_for_this_process() -> tuple[int, int, int, int]:
    """Demand, uvicorn slots, celery slots, and per-process checkout ceiling."""
    workers = uvicorn_worker_slots()
    celery_slots = celery_process_slots()
    per_process = per_process_connections(
        async_pool_size=async_pool_size,
        async_max_overflow=async_max_overflow,
        sync_pool_size=sync_pool_size,
        sync_max_overflow=sync_max_overflow,
    )
    demand = connection_demand(
        uvicorn_workers=workers,
        celery_processes=celery_slots,
        async_pool_size=async_pool_size,
        async_max_overflow=async_max_overflow,
        sync_pool_size=sync_pool_size,
        sync_max_overflow=sync_max_overflow,
    )
    return demand, workers, celery_slots, per_process


def _check_pool_vs_max_connections() -> None:
    """Refuse startup when every process's full pool cannot fit in Postgres.

    Counts uvicorn workers the launcher will actually start (not a default of
    one), Celery children, both engines, admin sessions, and the superuser
    reserve. A warning here used to assume one worker, so production booted
    four workers that could each open 150 connections against ``max_connections``
    175.
    """
    demand, workers, celery_slots, per_process = _pool_demand_for_this_process()
    try:
        with engine.connect() as conn:
            row = conn.execute(text("SHOW max_connections")).fetchone()
            if row is None:
                return
            pg_max = int(row[0])
    except DATABASE_ERRORS as exc:
        logger.debug("[Database] Could not query max_connections: %s", exc)
        return
    if demand > pg_max:
        raise RuntimeError(
            f"Connection pool overflow: {workers} uvicorn + {celery_slots} celery "
            f"× {per_process} connections + {ADMIN_RESERVE_CONNECTIONS} admin "
            f"+ {SUPERUSER_RESERVED_CONNECTIONS} superuser = {demand}, "
            f"but max_connections = {pg_max}. Lower DATABASE_*_POOL_SIZE / "
            f"DATABASE_*_MAX_OVERFLOW or raise POSTGRESQL_MAX_CONNECTIONS."
        )
    logger.info(
        "[Database] Pool check OK: %d uvicorn + %d celery × %d + reserves = %d ≤ max_connections %d",
        workers,
        celery_slots,
        per_process,
        demand,
        pg_max,
    )


def _ensure_pg_extensions() -> None:
    """Best-effort optional PostgreSQL extensions (same set as Alembic revision 0031).

    Runs after migrations so the schema is current; ``IF NOT EXISTS`` keeps this
    cheap when Alembic already created the extensions. Privilege errors are logged
    and ignored so application roles without ``CREATE EXTENSION`` can still start.
    """
    extension_sql = (
        "CREATE EXTENSION IF NOT EXISTS pg_stat_statements",
        "CREATE EXTENSION IF NOT EXISTS pg_trgm",
    )
    try:
        with engine.connect() as conn:
            for sql in extension_sql:
                try:
                    with conn.begin_nested():
                        conn.execute(text(sql))
                except ProgrammingError as exc:
                    logger.warning("[Database] Could not run %r (continuing): %s", sql, exc)
    except DATABASE_ERRORS as exc:
        logger.debug("[Database] Could not ensure PostgreSQL extensions: %s", exc)


def init_db(seed_organizations: bool = True):
    """
    Initialize the database: apply pending Alembic migrations, then seed data.

    On every startup this checks whether the PostgreSQL schema matches the
    latest Alembic revision.  If migrations are pending they are applied
    automatically.  If the schema is already current this is a fast no-op.

    Args:
        seed_organizations: When True (default), seed org rows if the table
            is empty.  Set False to skip seeding.
    """
    logger.debug(
        "[Database] %d table(s) registered on Base.metadata",
        len(Base.metadata.tables),
    )

    try:
        _run_alembic_upgrade()
    except DATABASE_ERRORS as exc:
        logger.error("[Database] Alembic migration failed: %s", exc, exc_info=True)
        raise

    _ensure_pg_extensions()
    _check_pool_vs_max_connections()

    if not seed_organizations:
        logger.info("Skipping organization seed (seed_organizations=False)")
        return

    _seed_organizations_if_empty()


def get_db_sync():
    """Sync dependency — Celery / scripts; uses context var set by caller or deny default."""
    ctx = resolve_rls_context_for_transaction()
    with rls_sync_session(ctx) as db:
        yield db


get_db = get_db_sync  # backward-compat alias (will be removed)


async def get_async_db(request: Request):
    """Async dependency for FastAPI route handlers.

    Applies Postgres RLS session vars from ``request.state.rls_context`` when set,
    otherwise from ``auth_context_user`` or deny-by-default for anonymous callers.

    Always declare it with ``scope="function"`` so the session closes when the
    handler returns, not after the body has streamed to the client. FastAPI keys
    the dependency cache on scope, so a site without it gets a second session.

    Usage::

        @router.get("/users")
        async def get_users(db: AsyncSession = Depends(get_async_db, scope="function")):
            result = await db.execute(select(User))
            ...
    """
    ctx = getattr(request.state, "rls_context", None)
    if ctx is None:
        user = getattr(request.state, AUTH_CONTEXT_USER_ATTR, None)
        if user is not None:
            ctx = RlsContext.from_user(user)
        else:
            ctx = RlsContext.deny_default()
    token = set_rls_context(ctx)
    try:
        async with AsyncSessionLocal() as session:
            bind_session_rls_context(session, ctx)
            try:
                yield session
            except DATABASE_ERRORS:
                await session.rollback()
                raise
    finally:
        reset_rls_context(token)


def check_disk_space(required_mb: int = 100) -> bool:
    """
    Check if there's enough disk space for database operations.

    Args:
        required_mb: Minimum required disk space in MB

    Returns:
        bool: True if enough space available, False otherwise
    """
    try:
        # Try to get disk space (Unix/Linux)
        try:
            # Use current working directory for disk space check
            stat = os.statvfs(Path.cwd())
            free_mb = (stat.f_bavail * stat.f_frsize) / (1024 * 1024)
            if free_mb < required_mb:
                logger.warning(
                    "[Database] Low disk space: %.1f MB available, %d MB required",
                    free_mb,
                    required_mb,
                )
                return False
            return True
        except AttributeError:
            # Windows doesn't have statvfs, skip check
            return True
    except DATABASE_ERRORS as e:
        logger.warning("[Database] Disk space check failed: %s", e)
        return True  # Assume OK if check fails


def check_integrity() -> bool:
    """
    Check database integrity using connection test.

    Returns:
        bool: True if database is healthy, False otherwise
    """
    try:
        with engine.connect() as conn:
            # Simple connection test
            result = conn.execute(text("SELECT 1"))
            result.fetchone()
        return True
    except DATABASE_ERRORS as e:
        logger.error("[Database] Integrity check error: %s", e)
        return False


async def check_integrity_async() -> bool:
    """Async variant of ``check_integrity`` using the async engine.

    Performs a lightweight ``SELECT 1`` against the async engine so health
    probes invoked from FastAPI endpoints never block the event loop.
    """
    try:
        async with async_engine.connect() as conn:
            result = await conn.execute(text("SELECT 1"))
            result.fetchone()
        return True
    except DATABASE_ERRORS as e:
        logger.error("[Database] Async integrity check error: %s", e)
        return False


def recover_from_kill_9():
    """
    Recover from kill -9 scenarios by cleaning up stale connections.

    This function should be called on startup to handle cases where the process
    was killed with kill -9 (SIGKILL), which bypasses graceful shutdown.

    Handles:
    - Stale database connections in connection pool

    Returns:
        bool: True if recovery succeeded, False otherwise
    """
    try:
        logger.debug("[Database] Recovering from potential kill -9 scenario...")

        # Dispose of any existing connections in the pool
        # This clears stale connections from previous process
        try:
            engine.dispose()
            logger.debug("[Database] Disposed existing connection pool")
        except DATABASE_ERRORS as e:
            logger.warning("[Database] Error disposing connection pool: %s", e)

        # Try to open a new connection to verify database is accessible
        try:
            with engine.connect() as conn:
                # Execute a simple query to verify database is accessible
                result = conn.execute(text("SELECT 1"))
                result.fetchone()
                logger.debug("[Database] Database connection verified after recovery")
        except DATABASE_ERRORS as e:
            logger.error("[Database] Database connection failed after recovery attempt: %s", e)
            # Try one more time with a short delay
            time.sleep(0.1)
            try:
                with engine.connect() as conn:
                    result = conn.execute(text("SELECT 1"))
                    result.fetchone()
                    logger.debug("[Database] Database connection verified after retry")
            except DATABASE_ERRORS as retry_error:
                logger.error("[Database] Database recovery failed: %s", retry_error)
                return False

        logger.debug("[Database] Recovery from kill -9 scenario completed successfully")
        return True

    except DATABASE_ERRORS as e:
        logger.error("[Database] Error during kill -9 recovery: %s", e, exc_info=True)
        return False


async def close_db():
    """Close both sync and async database connections (call on shutdown)."""
    engine.dispose()
    await async_engine.dispose()


def _run_alembic_upgrade() -> None:
    """Apply pending Alembic migrations if the DB is behind head."""
    _run_alembic_upgrade_impl(
        database_url=DATABASE_URL,
        alembic_ini=_ALEMBIC_INI,
        alembic_script_dir=_ALEMBIC_SCRIPT_DIR,
        project_root=_PROJECT_ROOT,
        engine=engine,
        migration_lock_key=_MIGRATION_LOCK_KEY,
        migration_lock_ttl=_MIGRATION_LOCK_TTL,
        migration_wait_interval_sec=_MIGRATION_WAIT_INTERVAL_SEC,
        migration_wait_max_attempts=_MIGRATION_WAIT_MAX_ATTEMPTS,
        get_alembic_version_num=_get_alembic_version_num,
        acquire_migration_lock=_acquire_migration_lock,
        release_migration_lock=_release_migration_lock,
    )
