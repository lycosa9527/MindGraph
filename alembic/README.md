# Alembic Database Migrations

This directory contains Alembic migration scripts for MindGraph's PostgreSQL
schema.

## How It Works

On every application startup, `init_db()` automatically:

1. Compares the database's current Alembic revision against the latest
   migration on disk.
2. If they match — logs "Schema is up to date" and skips (fast no-op).
3. If migrations are pending, runs `alembic upgrade head` and verifies the
   runtime database reached that revision. CLI and worker upgrades take the
   same PostgreSQL advisory lock before reading the starting revision. The
   lock survives per-revision commits and ends when the DDL connection closes.
   The lock wait is capped at one hour; Redis is not involved.
4. Checks connection capacity and serializes first-time organization seeding
   with a separate transaction lock.

Use a direct PostgreSQL or session-pooled `DATABASE_MIGRATION_URL` to the
same database as `DATABASE_URL`. Transaction pooling cannot preserve a
session lock. Run one migration job before rolling out workers when upgrading
from the old Redis lock protocol; older workers do not take the new lock.

Test a clean install with `python -m pytest -q tests/db/test_fresh_migrations.py`
on Linux with `pg_virtualenv` and `redis-server`. It creates disposable services
and checks concurrent migration, ORM column coverage, and cache writeback.

**You do not need to run `alembic upgrade head` manually** — the app handles
it.  However, you can still run it from the CLI for debugging or CI pipelines.

## Quick Reference

```bash
# Preferred: operator CLI (starts PG, resolves migrate URL, verifies RLS)
PYTHONPATH=. python scripts/db/run_migrations.py

# Manual Alembic (same env as the app — not ~/.local/bin/alembic on another Python)
export PYTHONPATH="${PWD}:${PYTHONPATH}"
# load .env first; set DATABASE_MIGRATION_URL or mindgraph_user URL
python -m alembic upgrade head

# Check current revision
python -m alembic current
```

## PostgreSQL RLS (revisions 0042–0053)

Row-level security uses two database roles:

- **`mindgraph_migrate`** — `DATABASE_MIGRATION_URL`; runs Alembic with `BYPASSRLS`.
- **`mindgraph_app`** — production `DATABASE_URL` after cutover; policies enforce tenant isolation.

**AdminScope ↔ RLS:** see [`docs/db-rls-admin-scope.md`](../docs/db-rls-admin-scope.md).

**Operator entry point:** `python scripts/db/run_migrations.py` auto-resolves the migrate URL,
verifies RLS through 0053, can patch `.env`, and optionally flush Redis (option 3 or after migrate).
Shortcut: `PYTHONPATH=. python scripts/db/check_migration_status.py`. `main.py` also auto-resolves
`DATABASE_MIGRATION_URL` on startup when only `mindgraph_app` is configured.

RLS SQL helpers live in [`utils/db_rls/`](../utils/db_rls/) (`functions_sql.py`, `policy_builder.py`, `roles_sql.py`).
Migrations import them directly — no PyPI ``alembic`` namespace shim.

Never enable RLS without policies in the same migration. See [`docs/db-rls-rollout.md`](../docs/db-rls-rollout.md).

`pg_dump` backups include policies. Restore as migrate, then `alembic upgrade head`. Revision `0167` installs the current catalog when the restored version is `0166`.

## Fresh Install

Set `DATABASE_URL` in `.env` and start the app — migrations run automatically:

```bash
python main.py
```

The baseline migration (`0001`) creates all tables from the ORM models.
Migration `0002` adds FTS and JSONB GIN indexes.

## Existing Production Database

If the database already has the correct schema (tables, columns, indexes),
stamp it at the latest revision without executing any DDL:

```bash
alembic stamp head
```

This writes the current revision to the `alembic_version` table so future
migrations apply correctly.  After stamping, the app will see "Schema is up
to date" on every startup.

## Creating New Migrations

1. Modify models in `models/domain/`.
2. If adding a new model file, register it in `models/domain/registry.py`.
3. Generate a migration:

```bash
alembic revision --autogenerate -m "add foo column to bar table"
```

4. **Review** the generated file under `alembic/versions/` — autogenerate
   can miss renames (sees drop + add) and cannot generate data migrations.
5. Commit the migration file to git.
6. On next app startup the migration applies automatically.

## Multi-Worker Safety

When multiple Gunicorn/Uvicorn workers start simultaneously, a Redis
distributed lock (`lock:mindgraph:alembic_migration`) ensures only one
worker executes DDL.  Others poll the `alembic_version` table until the
migration completes (up to 60 seconds).

If Redis is unavailable (dev/single-worker setup), the lock is skipped and
migration runs directly — safe because there is only one process.

## Directory Layout

```
alembic/
├── env.py              # Runtime environment (engine, metadata)
├── script.py.mako      # Template for new migration files
├── versions/           # Migration scripts (ordered by revision chain)
│   ├── rev_0001_baseline_schema.py
│   └── rev_0002_post_baseline_indexes.py
└── README.md           # This file
```
