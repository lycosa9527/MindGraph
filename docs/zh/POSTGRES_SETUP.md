# Ubuntu 上的 PostgreSQL 安装指南

**中文** · [English](../POSTGRES_SETUP.md)

MindGraph 使用 **PostgreSQL 18**，并启用**行级安全（RLS）**。推荐的安装路径是迁移 CLI（`scripts/db/run_migrations.py`），它会创建 RLS 角色、运行 Alembic、修补 `.env`，并可从 `backup/` 恢复。

Alembic / RLS 内部细节见 [`alembic/README.md`](../../alembic/README.md)。

## 为什么使用 PostgreSQL 18？

PostgreSQL 18（2025 年 9 月发布）带来了与 MindGraph 相关的显著性能提升：

| 改进 | 对 MindGraph 的收益 |
|-------------|----------------------|
| **I/O 最高快 3 倍** | 图示加载、认证查询、知识空间查找更快 |
| **索引 skip scan** | 用户/图示搜索和过滤查询更快 |
| **并行 GIN 索引构建** | 全文检索搭建更快 |

**结论**：PostgreSQL 18 为 MindGraph 的关系型数据提供更快的 I/O 和更好的查询规划。

## 前置条件

在对 PostgreSQL 运行 MindGraph 之前：

1. **Python 驱动**（启动检查和迁移所必需）：

   ```bash
   pip install psycopg2-binary
   ```

   或在 conda/venv 中从项目 requirements 安装。

2. 项目根目录的 **`.env` 文件**（缺失时从 `env.example` 复制）：

   ```bash
   cp -n env.example .env
   ```

3. **PostgreSQL 客户端工具**（`psql`、`pg_dump`、`pg_restore`）— 包含在 `postgresql-client-18` 中。

## 安装 PostgreSQL 18（Ubuntu / WSL）

使用官方 PostgreSQL APT 仓库。

**第 1 步：安装所需软件包**

```bash
sudo apt-get install lsb-release curl ca-certificates
```

**第 2 步：添加官方 PostgreSQL 仓库**

```bash
sudo install -d /usr/share/postgresql-common/pgdg

sudo curl -o /usr/share/postgresql-common/pgdg/apt.postgresql.org.asc \
  --fail https://www.postgresql.org/media/keys/ACCC4CF8.asc

echo "deb [signed-by=/usr/share/postgresql-common/pgdg/apt.postgresql.org.asc] https://apt.postgresql.org/pub/repos/apt $(lsb_release -cs)-pgdg main" | \
  sudo tee /etc/apt/sources.list.d/pgdg.list
```

**第 3 步：更新并安装 PostgreSQL 18**

```bash
sudo apt-get update
sudo apt-get install postgresql-18 postgresql-client-18
```

**第 4 步：启用并启动 PostgreSQL**

```bash
sudo systemctl enable postgresql
sudo systemctl start postgresql
```

**第 5 步：验证安装**

```bash
psql --version
sudo -u postgres psql -c "SELECT version();"
```

## 快速开始（推荐）

在**全新的 PostgreSQL 安装**上，迁移 CLI 会为你创建数据库、RLS 角色和 schema（通过 Unix socket 上的 `sudo -u postgres` peer 认证 — Ubuntu 上不需要 `postgres` 角色密码）。

```bash
# From project root, with .env present
cd ~/MindGraph
conda activate python313   # or your venv
PYTHONPATH=. python scripts/db/run_migrations.py
```

选择 **选项 4 — Full local setup**。脚本将：

- 确认 PostgreSQL 在 `POSTGRESQL_PORT`（默认 `5432`）上可达
- 通过 `sudo -u postgres psql` 创建 **`mindgraph_app`** 和 **`mindgraph_migrate`**（提示时输入 Linux 密码）
- 运行 `alembic upgrade head` 并写入组织种子数据
- 询问是否把 **`DATABASE_URL`** / **`DATABASE_MIGRATION_URL`** 写入 `.env`
- 询问是否清空 Redis（URL 变更后建议执行）

然后启动应用：

```bash
python main.py
```

### 从备份恢复，而不是使用空库

如果你在 `backup/`（或 `.env` 中的 `BACKUP_DIR`）下有转储：

```bash
PYTHONPATH=. python scripts/db/run_migrations.py
```

1. **选项 4** — 角色 + schema（如果数据库为空）
2. **选项 2** — 导入 `mindgraph.postgresql.*.dump`（以及匹配的 `*.dump.manifest.json`）

在导入时选择 **execute** 之前，先停止 MindGraph 应用。

## RLS 数据库角色

安装完成后，MindGraph 为迁移与运行时使用不同的 PostgreSQL 角色：

| 角色 | 用途 | 使用位置 |
|------|---------|---------|
| **`mindgraph_migrate`** | Alembic DDL，`BYPASSRLS` | `DATABASE_MIGRATION_URL` |
| **`mindgraph_app`** | 应用查询；RLS 策略强制租户隔离 | `DATABASE_URL`（生产切换） |
| **`mindgraph_user`** | `env.example` 中的旧开发 URL；由 CLI 升级为 RLS 角色 | 选项 4 修补 URL 之前的初始 `.env` |

默认密码与 `env.example` 一致（`mindgraph_password`）。可用以下变量覆盖：

```bash
MINDGRAPH_APP_PASSWORD=your_app_secret
MINDGRAPH_MIGRATE_PASSWORD=your_migrate_secret
```

**不要**把 `DATABASE_MIGRATION_URL` 指向 `mindgraph_app` — Alembic 需要具备迁移能力的角色。

## 配置（`.env`）

**外部 PostgreSQL**（systemd 服务，不是应用子进程）的最小设置：

```bash
POSTGRESQL_MANAGED_BY_APP=false

# After full local setup (option 4), prefer RLS URLs:
DATABASE_URL=postgresql://mindgraph_app:mindgraph_password@localhost:5432/mindgraph
DATABASE_MIGRATION_URL=postgresql://mindgraph_migrate:mindgraph_password@localhost:5432/mindgraph

POSTGRESQL_PORT=5432
POSTGRESQL_DATABASE=mindgraph
```

当 `POSTGRESQL_MANAGED_BY_APP=true`（默认）时，应用会复用 `POSTGRESQL_PORT` 上已有的服务器，或启动一个本地子进程。

**超级用户 URL（可选）** — 如果无法使用 `sudo -u postgres`：

```bash
PG_ADMIN_URL=postgresql://postgres:YOUR_POSTGRES_PASSWORD@localhost:5432/postgres
```

**备份目录**（用于选项 2 导入）：

```bash
BACKUP_DIR=backup
```

## 迁移 CLI 参考

```bash
PYTHONPATH=. python scripts/db/run_migrations.py
```

| 选项 | 操作 |
|--------|--------|
| 1 | 仅 Alembic `upgrade head` |
| 2 | 从 `BACKUP_DIR` 导入备份 |
| 3 | 检查 Alembic 修订 + RLS 状态；修补 `.env`；清空 Redis |
| 4 | **完整本地安装**（全新安装时推荐） |
| 5 | 退出 |

仅查看状态的快捷方式：

```bash
PYTHONPATH=. python scripts/db/check_migration_status.py
```

独立转储/导入（无菜单）：

```bash
PYTHONPATH=. python scripts/db/dump_import_postgres.py
```

## 手动安装（备选）

仅在无法使用迁移 CLI 时需要。

```bash
sudo -u postgres psql
```

```sql
CREATE DATABASE mindgraph;
\c mindgraph
-- Roles are normally created by run_migrations.py / Alembic rev 0043.
-- To create manually, see alembic/rls_roles_sql.py and alembic/README.md.
\q
```

生产环境请使用强密码，并相应更新 `.env`。

## 验证安装

在选项 4（或手动安装）之后：

```bash
# App runtime role
PGPASSWORD=mindgraph_password psql -h localhost -U mindgraph_app -d mindgraph -c "SELECT 1;"

# Migration role
PGPASSWORD=mindgraph_password psql -h localhost -U mindgraph_migrate -d mindgraph -c "SELECT 1;"
```

检查 RLS 上线状态：

```bash
PYTHONPATH=. python scripts/db/check_migration_status.py
```

期望：Alembic 位于 head（0053+），并且 `RLS rollout check: OK`。

## 故障排除

### `password authentication failed for user "mindgraph_migrate"` 或 `"postgres"`

在**全新安装**上，MindGraph 角色尚不存在。**不要**按旧文档手动创建 `mindgraph_user`。

1. 确保 PostgreSQL 正在运行：`sudo systemctl start postgresql`
2. 运行 `PYTHONPATH=. python scripts/db/run_migrations.py` → **选项 4**
3. `sudo` 提示时输入你的 **Linux 密码**（不是 PostgreSQL 的 `postgres` 角色密码）

如果反复看到 `Password for user postgres:`，说明脚本是通过 TCP（`127.0.0.1`）而不是 Unix socket 连接的。更新到最新的 `scripts/db/rls_roles_bootstrap.py`，或在 `.env` 中设置 `PG_ADMIN_URL`：

```bash
PG_ADMIN_URL=postgresql://postgres:YOUR_POSTGRES_PASSWORD@localhost:5432/postgres
```

### `PostgreSQL Python package not installed`

```bash
pip install psycopg2-binary
```

### `sudo postgres psql failed` / 没有 sudo

在 `.env` 中把 `PG_ADMIN_URL` 设为超级用户连接字符串（见上文“配置”），然后重试选项 4。

### 应用拒绝启动 — RLS 角色未就绪

```bash
PYTHONPATH=. python scripts/db/run_migrations.py
```

运行 **选项 3**（状态）或 **选项 4**（完整安装）。切换完成后，确保 `.env` 中的 `DATABASE_URL` 指向 `mindgraph_app`。

### 发行版 `main` 集群占用 5432 / `pg_lsclusters` 为空

Ubuntu 服务器上的 MindGraph 数据库位于 `/var/lib/postgresql/mindgraph`。意外升级 PostgreSQL 之后，`pg_lsclusters` 可能为空，也可能显示一个并非该数据库的新 `main` 集群。保留 `/var/lib/postgresql/mindgraph`。

仅连接启动会巡检本地数据目录，包括另一个 postmaster 占用端口时已停止的集群。新的空发行版集群（软件包升级后的 `/var/lib/postgresql/<version>/main`）不会被选中：包含 `mindgraph` 数据库的目录会被选中，用与该目录 `PG_VERSION` 匹配的 `postgres` 二进制探测，并写入 `POSTGRESQL_DATA_DIR`。如果空集群正在同一端口监听，启动会先停止并禁用其单元（`postgresql@<version>-main`）。

当该端口上另一个目录包含 `mindgraph` 数据库时，会改写 `POSTGRESQL_DATA_DIR`。当 MindGraph 数据目录也存在时，不会保留空的 `<version>/main` 路径。启动时会打印所写入的那一行。

确认正在运行的服务器：

```bash
sudo -u postgres psql -h 127.0.0.1 -p 5432 -d mindgraph \
  -c "SELECT current_setting('data_directory');"
```

结果应为 `/var/lib/postgresql/mindgraph`。不带 `-h` 的 `psql` 使用 `/var/run/postgresql`，那是发行版 socket。

## 生产调优（PostgreSQL 18）

PostgreSQL 18 默认 `io_method = worker`。专用主机上的 `postgresql.conf` 示例：

```ini
io_method = worker
max_connections = 100
effective_cache_size = 12GB
checkpoint_completion_target = 0.9
max_wal_size = 4GB
```

**MindGraph 连接池对齐**（见 `config/db_pool_budget.py` 和 `env.example`）：

| 变量 | 默认值 | 用途 |
|----------|---------|---------|
| `DATABASE_ASYNC_POOL_SIZE` | `6` | 每个进程保持的异步连接数 |
| `DATABASE_ASYNC_MAX_OVERFLOW` | `2` | 每个进程的突发余量 |
| `DATABASE_SYNC_POOL_SIZE` | `1` | 每个进程保持的同步连接数 |
| `DATABASE_SYNC_MAX_OVERFLOW` | `1` | 每个进程的同步突发余量 |
| `POSTGRESQL_MAX_CONNECTIONS` | `175` | MindGraph 管理集群时写入 |

启动时会读取实时的 `max_connections`，如果连接池放不下则拒绝启动。默认值适合 `max_connections` 为 100 的服务器（8 个进程 × 10，加上 10 个管理会话和 3 个超级用户槽位 = 93）。`DATABASE_POOL_SIZE` 和 `DATABASE_MAX_OVERFLOW` 是异步连接池的旧名称。

## 管理 PostgreSQL 服务

```bash
sudo systemctl start postgresql
sudo systemctl stop postgresql
sudo systemctl restart postgresql
sudo systemctl status postgresql
```

## 查看 PostgreSQL 日志

```bash
sudo journalctl -u postgresql -f
sudo journalctl -u postgresql -n 100
sudo tail -f /var/log/postgresql/postgresql-18-main.log
```

## 支持的 Ubuntu 版本

官方 PostgreSQL APT 仓库支持 Ubuntu Noble（24.04）、Jammy（22.04）、Focal（20.04）和 Mantic（23.10）。
