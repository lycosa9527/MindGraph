# Connection capacity

**English** · [中文](zh/connection_capacity_analysis.md)

An HTTP concurrency ceiling is not a measured request rate. Idle SSE or
WebSocket connections consume sockets and memory, but should not retain a
PostgreSQL transaction. A short request can use several pools in sequence.

## PostgreSQL

For each group of processes, multiply its peak process count by the sum of
the sync and async pool sizes **and** both overflow limits. Sum across hosts,
including old and new workers during deploys. Add maintenance headroom,
other database clients, `superuser_reserved_connections` and
`reserved_connections` once per server. Compare the result to `max_connections`.

With the [default pool settings](db-tuning.md), eight processes can check out
80 connections. Ten maintenance connections and three reserved slots bring
the budget to 93. A second identical deployment sharing that server would
need 173 slots during overlap, not 93. The startup check cannot discover
other deployments.

Before increasing pools, inspect checkout wait, `pg_stat_activity` transaction
age and wait events, query plans, and database CPU and I/O. Return connections
before streaming, waiting on external services, or warming Redis. Raising pool
limits can increase contention and exhaust the server faster.

## Redis

The sync pool defaults to `REDIS_MAX_CONNECTIONS=50` per process. The async
pool defaults to `REDIS_ASYNC_MAX_CONNECTIONS=256` per event loop. These are
ceilings, not preallocated connections. Include separate Celery broker/result
clients, listeners, blocking consumers, and monitoring when budgeting against
`maxclients` and OS file descriptor limits. Check connected and rejected
clients, pool wait, command latency, eviction rate, and the oldest pending
stream entry under representative traffic.

## Release check

Replay the expected HTTP, SSE, WebSocket and job mix on staging. Include a
cold cache, concurrent writes, a worker restart, and recovery after a Redis
or PostgreSQL outage. Record throughput, p95/p99 latency, timeouts, pool
occupancy, memory, open files, and backlog drain time. Verify committed data
and usage totals after recovery. Set the deployment limit from those results,
including headroom for rolling restarts.
