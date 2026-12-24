# PostgreSQL 孤儿数据目录恢复（Ubuntu）

**中文** · [English](../../operations/POSTGRES_ORPHAN_CLUSTER_RECOVERY.md)

Ubuntu 上的 MindGraph 生产环境通常把数据放在：

```text
/var/lib/postgresql/mindgraph
```

Debian/Ubuntu 通常还会在 `/etc/postgresql/<version>/<name>/` 下注册集群，以便 `pg_lsclusters`、`pg_ctlcluster` 和 `systemctl` 知道它。

在意外的软件包升级、失败的集群切换，或屏蔽 `postgresql.service` 之后，你可能遇到：

- 数据目录仍然存在
- `pg_lsclusters` 为空
- `/etc/postgresql/` 为空
- `127.0.0.1:5432` 上 `Connection refused`
- `postgresql.service` 被**屏蔽**

本手册以最低风险恢复**已有的** MindGraph 数据目录。它**不会**创建第二个数据库，也不会删除数据。

相关：[POSTGRES_SETUP.md](../POSTGRES_SETUP.md)。

## 不要做

- **不要**删除 `/var/lib/postgresql/mindgraph`
- **不要**运行 `pg_dropcluster`，除非 `pg_lsclusters` 显示一个你已核实为空/未使用的**第二个**集群
- **不要**对现有数据目录执行 `initdb`
- **不要**仅仅因为跑过 apt 升级就假定“有两个集群” — 常常只剩一个数据目录，缺失的是**配置注册**

## 现象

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

## 最安全的恢复（只启动现有数据）

### 1. 确认版本匹配（只读）

```bash
sudo cat /var/lib/postgresql/mindgraph/PG_VERSION
ls /usr/lib/postgresql/
```

两者应显示相同的主版本（MindGraph 期望 **18**）。如果 `PG_VERSION` 是 `18`，但只存在 `/usr/lib/postgresql/16/`，先停下并修复软件包，再启动。

### 2. 用 `pg_ctl` 启动（不重新创建集群）

```bash
sudo mkdir -p /var/log/postgresql
sudo chown postgres:postgres /var/log/postgresql

sudo -u postgres /usr/lib/postgresql/18/bin/pg_ctl \
  -D /var/lib/postgresql/mindgraph \
  -l /var/log/postgresql/postgresql-18-mindgraph.log \
  start
```

如果 `PG_VERSION` / `/usr/lib/postgresql/` 不同，替换其中的 `18`。

期望：`server started`。

### 3. 验证 TCP（Unix socket 可能缺失）

裸的 `pg_ctl` 启动常常只监听 TCP。默认 `psql` 使用 Unix socket，即使 Postgres 已启动也可能失败：

```bash
ss -ltnp | grep 5432
# expect LISTEN on 127.0.0.1:5432

# use -h 127.0.0.1
sudo -u postgres psql -h 127.0.0.1 -d mindgraph -c 'SELECT version();'
sudo -u postgres psql -h 127.0.0.1 -d mindgraph -c '\dt'
```

用 `\q` 退出交互式 `psql`（使用 `-c` 的命令已经会退出）。

### 4. 运行迁移 / 应用检查

```bash
cd ~/MindGraph   # or your deploy path
alembic current
alembic upgrade head
alembic current
```

使用 `localhost` 或 `127.0.0.1` 的 `DATABASE_URL` / `DATABASE_MIGRATION_URL` 走 TCP，因此即使没有 Unix socket 也能工作。

## 是否有“无用集群”需要删除？

通常**没有**。

如果 `pg_lsclusters` 为空，且 `/var/lib/postgresql/` 只包含 `mindgraph`，你已经在唯一的数据目录上。没有可删除的东西。

仅当以下**全部**为真时，才考虑删除另一个集群：

1. `pg_lsclusters` 列出**两个**（或更多）集群
2. 你已用 `psql --cluster <ver>/<name> -c '\l'`（或在每个端口上走 TCP）检查过两者
3. 要删除的那个**没有** `mindgraph` 数据库 / 没有需要的数据
4. 保留的那个正在运行，并且应用 + Alembic 能对其工作

然后，且仅在那时：

```bash
sudo pg_ctlcluster <ver> <useless_name> stop
sudo pg_dropcluster <ver> <useless_name> --stop
pg_lsclusters
```

## 恢复之后：重启不会自动启动 Postgres

`pg_ctl` 启动**不会**把集群注册到 systemd。重启之后，Postgres 可能再次停掉，直到你用同样方式启动，或直到你重新注册集群（下一节）。

重启后的快速拉起（与第 2 步相同）：

```bash
sudo -u postgres /usr/lib/postgresql/18/bin/pg_ctl \
  -D /var/lib/postgresql/mindgraph \
  -l /var/log/postgresql/postgresql-18-mindgraph.log \
  start
```

## 可选的后续步骤：重新注册以便 `pg_lsclusters` / systemd

仅在生产稳定、并且可以承受短暂 Postgres 重启窗口时执行。优先选择有维护的变更窗口；如可能先做备份（`pg_dump` / 现有 MindGraph 转储工具）。

目标：让 Debian 集群配置指向**同一**数据目录 — 不要创建数据的第二份副本。

高层做法：

1. 干净地停止正在运行的实例：

   ```bash
   sudo -u postgres /usr/lib/postgresql/18/bin/pg_ctl -D /var/lib/postgresql/mindgraph stop
   ```

2. 创建使用 `/var/lib/postgresql/mindgraph` 作为 `data_directory` 的集群配置（如果工具接受现有目录则用 `pg_createcluster`，或创建 `/etc/postgresql/18/mindgraph/` 配置并设置 `data_directory` 和 `port = 5432`）。

3. 用下面命令启动：

   ```bash
   sudo pg_ctlcluster 18 mindgraph start
   pg_lsclusters
   ```

4. 仅在 `pg_lsclusters` 显示集群健康之后再取消屏蔽/启用：

   ```bash
   sudo systemctl unmask postgresql
   sudo systemctl enable postgresql@18-mindgraph
   ```

如果重新注册过程中有任何不清楚的地方，**停下**并回退到上面的 `pg_ctl -D ... start` 路径。排查配置时不要删除数据目录。

## 预防（软件包升级）

- 优先在同一主版本内做**次要**升级（`18.x` → `18.y`），通过 apt 进行，**不要**创建新集群或更改 `data_directory`。
- 在生产上升级之前：

  ```bash
  pg_lsclusters
  sudo ls -la /var/lib/postgresql/
  sudo systemctl status postgresql
  # or: sudo systemctl status 'postgresql@*'
  ss -ltnp | grep 5432
  ```

- 升级之后：

  ```bash
  pg_lsclusters
  ss -ltnp | grep 5432
  sudo -u postgres psql -h 127.0.0.1 -d mindgraph -c 'SELECT version();'
  ```

- 除非你有意只通过命名单元 / 容器运行 Postgres，并且已经记录如何启动它，否则避免 `systemctl mask postgresql`。
- 保持 `DATABASE_URL` 和 `DATABASE_MIGRATION_URL` 指向实际提供 `/var/lib/postgresql/mindgraph` 的主机/端口（通常是 `127.0.0.1:5432`）。

## Redis 说明

关于 `127.0.0.1:5432` 的 Alembic / SQLAlchemy 错误**只与 PostgreSQL 有关**。Redis 无关；如果 Postgres 已健康但应用在会话/缓存上失败，请单独检查 Redis（`redis-cli ping` / `systemctl status redis-server`）。
