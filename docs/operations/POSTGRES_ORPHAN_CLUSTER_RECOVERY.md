# PostgreSQL orphan data directory recovery (Ubuntu)

**English** · [中文](../zh/operations/POSTGRES_ORPHAN_CLUSTER_RECOVERY.md)

MindGraph production on Ubuntu typically keeps data under:

```text
/var/lib/postgresql/mindgraph
```

Debian/Ubuntu normally also register a cluster under `/etc/postgresql/<version>/<name>/` so `pg_lsclusters`, `pg_ctlcluster`, and `systemctl` know about it.

After an accidental package upgrade, a botched cluster switch, or masking `postgresql.service`, you can end up with:

- data directory still present
- empty `pg_lsclusters`
- empty `/etc/postgresql/`
- `Connection refused` on `127.0.0.1:5432`
- `postgresql.service` **masked**

This runbook recovers the **existing** MindGraph data directory with the least risk. It does **not** create a second database or delete data.

Related: [`POSTGRES_SETUP.md`](../POSTGRES_SETUP.md).

## Do not

- Do **not** delete `/var/lib/postgresql/mindgraph`
- Do **not** run `pg_dropcluster` unless `pg_lsclusters` shows a **second** cluster you have already verified is empty/unused
- Do **not** `initdb` into the existing data directory
- Do **not** assume “two clusters” just because an apt upgrade ran — often there is only one data dir left and the **config registration** is missing

## Symptoms

```text
alembic upgrade head
→ psycopg.OperationalError: connection to server at "127.0.0.1", port 5432 failed: Connection refused

sudo systemctl status postgresql
→ Loaded: masked
→ Active: inactive (dead)

sudo systemctl start postgresql
→ Failed to start postgresql.service: Unit postgresql.service is masked.

pg_lsclusters
→ (empty header only)

ls /etc/postgresql/
→ empty (no version/cluster configs)

ls /var/lib/postgresql/
→ mindgraph/   ← data still here
```

## Safest recovery (start existing data only)

### 1. Confirm version match (read-only)

```bash
sudo cat /var/lib/postgresql/mindgraph/PG_VERSION
ls /usr/lib/postgresql/
```

Both should show the same major version (MindGraph expects **18**). If `PG_VERSION` is `18` but only `/usr/lib/postgresql/16/` exists, stop and fix packages before starting.

### 2. Start with `pg_ctl` (no cluster re-create)

```bash
sudo mkdir -p /var/log/postgresql
sudo chown postgres:postgres /var/log/postgresql

sudo -u postgres /usr/lib/postgresql/18/bin/pg_ctl \
  -D /var/lib/postgresql/mindgraph \
  -l /var/log/postgresql/postgresql-18-mindgraph.log \
  start
```

Replace `18` if `PG_VERSION` / `/usr/lib/postgresql/` differ.

Expected: `server started`.

### 3. Verify TCP (Unix socket may be missing)

A bare `pg_ctl` start often listens on TCP only. Default `psql` uses a Unix socket and can fail even when Postgres is up:

```bash
ss -ltnp | grep 5432
# expect LISTEN on 127.0.0.1:5432

# use -h 127.0.0.1
sudo -u postgres psql -h 127.0.0.1 -d mindgraph -c 'SELECT version();'
sudo -u postgres psql -h 127.0.0.1 -d mindgraph -c '\dt'
```

Quit interactive `psql` with `\q` (commands that use `-c` already exit).

### 4. Run migrations / app checks

```bash
cd ~/MindGraph   # or your deploy path
alembic current
alembic upgrade head
alembic current
```

`DATABASE_URL` / `DATABASE_MIGRATION_URL` that use `localhost` or `127.0.0.1` talk over TCP, so they work without the Unix socket.

## Is there a “useless cluster” to delete?

Usually **no**.

If `pg_lsclusters` is empty and `/var/lib/postgresql/` only contains `mindgraph`, you are already on the only data directory. There is nothing to drop.

Only consider deleting another cluster when **all** of these are true:

1. `pg_lsclusters` lists **two** (or more) clusters
2. You inspected both with `psql --cluster <ver>/<name> -c '\l'` (or TCP on each port)
3. The one to drop has **no** `mindgraph` database / no needed data
4. The keeper is running and app + Alembic work against it

Then, and only then:

```bash
sudo pg_ctlcluster <ver> <useless_name> stop
sudo pg_dropcluster <ver> <useless_name> --stop
pg_lsclusters
```

## After recovery: reboot will not auto-start Postgres

`pg_ctl` start does **not** register the cluster with systemd. After a reboot, Postgres may be down again until you start it the same way, or until you re-register the cluster (next section).

Quick post-reboot bring-up (same as Step 2):

```bash
sudo -u postgres /usr/lib/postgresql/18/bin/pg_ctl \
  -D /var/lib/postgresql/mindgraph \
  -l /var/log/postgresql/postgresql-18-mindgraph.log \
  start
```

## Optional later: re-register for `pg_lsclusters` / systemd

Do this only when production is stable and you can afford a short Postgres restart window. Prefer a maintained change window; take a backup first if possible (`pg_dump` / existing MindGraph dump tooling).

Goal: point Debian cluster config at the **same** data directory — do not create a second copy of the data.

High-level approach:

1. Stop the running instance cleanly:

   ```bash
   sudo -u postgres /usr/lib/postgresql/18/bin/pg_ctl -D /var/lib/postgresql/mindgraph stop
   ```

2. Create cluster config that uses `/var/lib/postgresql/mindgraph` as `data_directory` (via `pg_createcluster` if the tool accepts the existing dir, or by creating `/etc/postgresql/18/mindgraph/` configs that set `data_directory` and `port = 5432`).

3. Start with:

   ```bash
   sudo pg_ctlcluster 18 mindgraph start
   pg_lsclusters
   ```

4. Unmask/enable only after `pg_lsclusters` shows the cluster healthy:

   ```bash
   sudo systemctl unmask postgresql
   sudo systemctl enable postgresql@18-mindgraph
   ```

If anything is unclear during re-registration, **stop** and fall back to the `pg_ctl -D ... start` path above. Do not delete the data directory while troubleshooting config.

## Prevention (package upgrades)

- Prefer **minor** upgrades within the same major (`18.x` → `18.y`) via apt **without** creating a new cluster or changing `data_directory`.
- Before upgrading on production:

  ```bash
  pg_lsclusters
  sudo ls -la /var/lib/postgresql/
  sudo systemctl status postgresql
  # or: sudo systemctl status 'postgresql@*'
  ss -ltnp | grep 5432
  ```

- After upgrading:

  ```bash
  pg_lsclusters
  ss -ltnp | grep 5432
  sudo -u postgres psql -h 127.0.0.1 -d mindgraph -c 'SELECT version();'
  ```

- Avoid `systemctl mask postgresql` unless you intentionally run Postgres only via a named unit / container and have documented how to start it.
- Keep `DATABASE_URL` and `DATABASE_MIGRATION_URL` pointing at the host/port that actually serves `/var/lib/postgresql/mindgraph` (usually `127.0.0.1:5432`).

## Redis note

Alembic / SQLAlchemy errors about `127.0.0.1:5432` are **PostgreSQL only**. Redis is unrelated; check Redis separately (`redis-cli ping` / `systemctl status redis-server`) if the app fails on sessions/cache after Postgres is healthy.
