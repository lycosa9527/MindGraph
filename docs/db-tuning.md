# Database tuning (PostgreSQL 18.3)

## Connection pools

Defaults live in `config/db_pool_budget.py`. Four uvicorn workers and four Celery children, each with an async pool of 6+2 and a sync pool of 1+1, plus 10 admin sessions and 3 superuser slots, need 93 connections. That fits PostgreSQL's default `max_connections` of 100. `init_db` reads `SHOW max_connections` and stops startup when the configured pools do not fit. Env overrides: `DATABASE_ASYNC_POOL_SIZE`, `DATABASE_ASYNC_MAX_OVERFLOW`, `DATABASE_SYNC_POOL_SIZE`, `DATABASE_SYNC_MAX_OVERFLOW` (`DATABASE_POOL_SIZE` / `DATABASE_MAX_OVERFLOW` still set the async pool).

## RLS hot paths

After enabling RLS, use `tests/db/test_rls_explain_hot_paths.py` (as `mindgraph_app`) to ensure indexed paths on `user_id` and `organization_id`.

Compare `pg_stat_statements` p95 before/after on:

- `/api/diagrams` list
- Admin token usage stats
- Knowledge document list

## PG 18 async I/O (optional post-rollout)

In `postgresql.conf` (staging first):

- `io_method = 'io_uring'` (or `'worker'` if io_uring unavailable)
- Tune `io_combine_limit` per workload

Restart required; document changes per environment.
