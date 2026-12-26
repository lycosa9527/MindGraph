# Database tuning (PostgreSQL 18.3)

**English** · [中文](zh/db-tuning.md)

## Connection pools

Defaults live in `config/db_pool_budget.py`. Four uvicorn workers and four Celery children, each with an async pool of 6+2 and a sync pool of 1+1, plus 10 admin sessions and 3 superuser slots, need 93 connections. That fits PostgreSQL's default `max_connections` of 100. `init_db` reads the live connection ceiling and both PostgreSQL reserves, and stops startup if the check fails or the pools do not fit. Env overrides: `DATABASE_ASYNC_POOL_SIZE`, `DATABASE_ASYNC_MAX_OVERFLOW`, `DATABASE_SYNC_POOL_SIZE`, `DATABASE_SYNC_MAX_OVERFLOW` (`DATABASE_POOL_SIZE` / `DATABASE_MAX_OVERFLOW` still set the async pool). Pool sizes and `DATABASE_POOL_TIMEOUT` must be positive. Zero overflow is valid; negative overflow is not.

The startup calculation covers one launcher topology. Add replicas, rolling-update overlap, other applications and maintenance connections separately. See [connection capacity](connection_capacity_analysis.md).

## Cutover from Redis API-key counters

1. Pause API-key traffic, leave the old flush worker running and wait for
   its last batch to commit. Verify no `apikey:usage:*` deltas remain using
   a complete cursor scan, and reconcile PostgreSQL counts with request logs.
   Stop the old workers gracefully. Do not flush Redis: sessions and pending
   token-usage events share it. If the old worker failed or keys expired,
   reconcile the affected counts before resuming traffic.
2. Run one [migration job](../alembic/README.md) using a direct or session-pooled
   connection to the runtime database, then deploy the new workers together.
   Do not mix counter protocols. Old API-key cache entries expire on their own.
3. Each accepted API-key request now uses a single guarded PostgreSQL
   `UPDATE ... RETURNING` and commit. A database outage prevents admission.
   Load-test both one heavily used key and many keys; monitor row-lock waits,
   commit latency and connection checkout time. Before reverting to the old
   release, quiesce traffic again and let any old cached key records expire.

## Shared cache and usage streams

User, organization and diagram records are PostgreSQL data. Redis fills are
best effort. A Redis outage during invalidation can leave old cache entries
until expiry; reconcile affected IDs after recovery. Never treat a cache
write as proof that a SQL transaction committed. The multi-key scripts
target a single Redis primary, not arbitrarily sharded Redis Cluster keys.
See Redis guidance on [lease lifetime](https://redis.io/docs/latest/develop/clients/patterns/distributed-locks/#correct-implementation-with-a-single-instance)
and [atomic scripts versus pipelines](https://redis.io/docs/latest/develop/using-commands/pipelining/#pipelining-vs-scripting).

Usage events are different from disposable caches. Monitor the oldest
pending event, consumer lag, rejected rows and memory fallback drops.
An in-process fallback cannot survive a process crash. Validate Redis
persistence, eviction policy and recovery time against the tolerated loss
window, and test replay after a PostgreSQL commit but before acknowledgment.

## Workshop and job worker cutover

Pause workshop writes and let old workers finish their final saves. Check for
failed saves and reconcile outstanding edits before shutting them down. Wait
at least 120 seconds after the last old operation reservation before accepting
edits on the new workers. Deploy the workshop workers together: they share a
Redis Function library, and the old mutation protocol does not check the
closing lease. Keep the same `COLLAB_REDIS_HASH_TAGS` setting across workers.

Live workshop edits require RedisJSON. Keep persistence keys out of eviction
and budget for 13 hours of retention beyond the access deadline, covering
two six-hour cleanup intervals. Alert on failed saves, missing bindings and
missed cleanup cycles. A Redis edit ACK is not a PostgreSQL commit. Test
failover with unsaved edits before rollout. `tests/test_workshop_persistence_order.py`
and `tests/db/test_fresh_migrations.py` exercise RedisJSON when the local
Redis package includes `/usr/lib/redis/modules/rejson.so`.

Pause publishers and drain `knowledge_space.update_document`,
`knowledge_space.batch_process_documents` and two-argument
`knowledge_space.process_document` messages, including scheduled retries,
with the previous Celery workers. Do not mix worker versions. Reconcile queued document, classroom and
export rows with broker and worker state after a crash. A database commit
and a broker publish are separate operations; do not blindly replay jobs
that a worker may already own.

## Personal knowledge publication

The old `POST /api/knowledge-space/documents/upload` and `batch-upload`
routes return 410. Send each source to
`POST /api/knowledge-space/packages/{package_id}/documents/upload`, then
`POST /api/knowledge-space/packages/{package_id}/documents/start-processing`.
Legacy folderless files remain listable and deletable. Inventory them before
cutover; retain the original bytes and re-import into an explicit folder
if needed. No folder assignment or data deletion is automatic.

The third document task argument is the PostgreSQL queue claim. Workers
rotate `processing_task_id` on start and retry. Running attempts renew
`updated_at` every minute. The five-minute sweep fails claims idle for
15 minutes, including unconsumed submissions. Alert on queue age before
that threshold. Retry failed files via the folder endpoint; an older
delivery cannot claim the replacement. A previous published revision
remains searchable. A handoff's `done` means ingest committed, not that
background indexing finished.

Drain old publishers and deploy API readers and Celery workers together.
New readers support legacy TOCs, but old readers cannot resolve revisioned
manifests. Verify the VibeFlow watch includes nested `_revisions/` objects
under `vibeflow/source/` and that OSS allows access to `knowledge/revisions/`
under the deployment prefix. Test a replacement and vector retrieval in
staging before enabling writes. PostgreSQL `doc_metadata.vibeflow_revision`
selects the live manifest; do not roll back to legacy readers after publishing
new revisions. No schema change is required.

On a lost commit response, the worker retains both revisions and local
files. Check PostgreSQL pointers and active jobs before garbage collection.
An incomplete upload is not a valid replacement for a published document.

## Document Summary cutover

Drain active extracts and replace all API workers together. Old workers can
still serve package-only text or mistake a storage outage for a missing
extract. New workers read text by package and immutable object ID; let the
old keys expire. No Redis flush or PostgreSQL backfill is required.

Running file extracts renew `updated_at` every minute. After 15 minutes
without activity a new ingest can reclaim the reservation; a five-minute
sweep also marks abandoned extracts failed. Users must retry interrupted
uploads. The last successful extract remains available until replacement.

Storage read failures return 503. Check bucket configuration and storage
availability before retrying. A confirmed missing extract returns 409 only
after the matching database reference is removed. File and object cleanup
after commit is best effort: after a worker crash or cleanup warning,
compare the affected object IDs against live references and pending jobs
before removing orphans. A shared COS bucket can contain other deployments.

## RLS hot paths

After enabling RLS, use `tests/db/test_rls_explain_hot_paths.py` (as `mindgraph_app`) to ensure indexed paths on `user_id` and `organization_id`.

Compare application p95 latency and `pg_stat_statements` call counts and mean execution times before/after on:

- `/api/diagrams` list
- Admin token usage stats
- Knowledge document list

## PG 18 async I/O (optional post-rollout)

In `postgresql.conf` (staging first):

- `io_method = 'io_uring'` (or `'worker'` if io_uring unavailable)
- Tune `io_combine_limit` per workload

Restart required; document changes per environment.
