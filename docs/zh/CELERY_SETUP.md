# Celery 安装指南

**中文** · [English](../CELERY_SETUP.md)

MindGraph 使用 **Celery** 处理后台工作：个人知识库入库（抽取、切分、OSS 上传）、MindMate 导出、智绘课件、Mind Classroom 和 Showcase 封面。启用知识空间时 Celery **是必需的** — 没有可达的 worker 和 Redis broker，应用不会启动。检索不使用本地向量服务器；见 [PERSONAL_KNOWLEDGE.md](PERSONAL_KNOWLEDGE.md)。

## 前置条件

先安装并启动依赖：

| 服务 | 指南 |
|---------|-------|
| **Redis**（broker + 结果后端） | [REDIS_SETUP.md](REDIS_SETUP.md) |
| **PostgreSQL**（文档元数据、RLS） | [POSTGRES_SETUP.md](POSTGRES_SETUP.md) |
| **阿里云 OSS**（个人知识库 markdown） | [PERSONAL_KNOWLEDGE.md](PERSONAL_KNOWLEDGE.md) |

首次安装整套栈（Linux）的推荐步骤：

```bash
conda activate mindgraph
pip install -r requirements.txt
sudo -E env PATH="$PATH" "$(which python)" scripts/setup/setup.py
cp env.example .env   # then edit .env
```

## Python 包

Celery 固定在 [requirements.txt](../../requirements.txt) 中。与应用其余部分一起安装：

```bash
conda activate mindgraph
pip install -r requirements.txt
```

验证：

```bash
python -c "import celery; print(celery.__version__)"
```

## 配置（`.env`）

Celery 默认使用 **Redis DB 1**（DB 0 是应用缓存）。见 [env.example](../../env.example) 中的 `CELERY CONFIGURATION` 块：

```bash
REDIS_URL=redis://localhost:6379/0
REDIS_CELERY_DB=1

# Optional overrides (auto-built from REDIS_HOST / REDIS_PORT / REDIS_CELERY_DB if unset)
# CELERY_BROKER_URL=redis://localhost:6379/1
# CELERY_RESULT_BACKEND=redis://localhost:6379/1
```

进程监视器会在 worker 崩溃时重启它（默认开启）：

```bash
PROCESS_MONITOR_ENABLED=true
CELERY_MANAGED_BY_APP=true   # default — app starts/stops the worker with main.py
CELERY_WORKER_CONCURRENCY=4  # default — prefork slots; lower on small WSL boxes
CELERY_WORKER_LOGLEVEL=info  # default — use debug only for short local diagnosis
PERF_SAMPLE_LOG=true         # default — one line / 60s in logs/performance.*.log (not app.log)
# Redis lock (per hostname) picks one Uvicorn worker as writer; needs REDIS_URL
```

除非正在调试独立 worker，否则不要在 WSL 或生产服务器上设置 `CELERY_MANAGED_BY_APP=false`。

当 `CELERY_MANAGED_BY_APP=true` 时，只要 PID 存活，进程监视器就把 worker 子进程视为健康，并且**不会**每个周期都调用 broker 的 `inspect.active()`（那会用 DEBUG pidbox 行淹没 `logs/celery_worker_error.log`）。始终从仓库根目录通过 `python -m celery -A config.celery worker` 启动（应用托管时会这样做）；尽量避免以 root 运行。

## 运行 Celery（由应用托管）

**你不需要手动启动 Celery。** 安装 Python 包并运行应用：

```bash
conda activate mindgraph
python main.py
```

当 `FEATURE_KNOWLEDGE_SPACE=true` 时，服务器启动器会：

1. 验证 Celery 已安装
2. 启动一个 worker 子进程（或复用同一 Redis broker 上已有的 worker）
3. 注册关闭清理和进程监视器重启

期望的日志行：

```
[CELERY] Starting Celery worker for background task processing...
[CELERY] Worker started (PID: xxxxx)
```

如果已有 worker 在运行，**并且** `inspect.registered()` 列出了每一个应用任务（包括 `mind_classroom.*`）：

```
[CELERY] Found 1 existing Celery worker(s):
[CELERY] ✓ Using existing Celery worker(s), skipping startup
```

如果无法验证已注册任务，或正在运行的 worker 缺少启动之后新增的任务，启动过程会关掉该 worker 并启动当前版本。部署之后，不要把“worker 还活着”当作足够条件。如果关闭后过期 worker 仍在消费，启动会**退出**，而不会再启动第二个消费者（旧 worker 会丢弃未知任务名）。

应用运行期间，进程监视器会把当前 worker 横幅与本进程的任务列表比较（有节流，默认 60 秒）。过期横幅（例如 API 回收后留下了旧的 Celery PID）会把 Celery 标为 `DEGRADED`，并**自动替换 worker**。

Worker 日志（Linux）：

- `logs/celery_worker.log`（stdout）
- `logs/celery_worker_error.log`（stderr — 在 `info` 级别应保持较小；如果被旧的 DEBUG 运行撑大，升级后请轮转/截断）
- `logs/performance.YYYY-MM-DD_HH-MM-SS.log` — 每分钟一行主机/队列/任务计数（不是 `app.log`；时钟格式 `[HH:MM:SS]` 和 72 小时周期戳与 `app.*` 相同）。工作坊结束后：`q_default` 偏高、`ram_free_gb` 高于 2 且 `cpu` 低于 70 → 提高 `CELERY_WORKER_CONCURRENCY`；`api_cpu` 接近 `100 * uv_c` 且仍有空闲内存 → 提高 `UVICORN_WORKERS`；`ram_free_gb` 低于 1.5 → 不要再加 worker。

### 部署后检查清单（测试 + 生产）

1. 同时重启 API **和** Celery，以便注册新任务（例如 `showcase.generate_cover`、`mind_classroom.*`）。对于独立 worker，使用下面的重启命令。
2. 确认注册：`celery -A config.celery inspect registered` 包含 knowledge、showcase 和 mindmate_export 任务。
3. 如果测试环境中封面/PNG/钉钉因 Playwright 错误失败，在应用 conda 环境中安装 Chromium（`python -m playwright install chromium` + 系统依赖，或 COS 栈同步）。
4. 确认 DashScope / Qwen API 密钥和区域与每台主机的 `.env` 一致。

### 手动 worker（仅调试）

用于隔离调试 Celery，不是正常的 WSL/服务器运行方式：

```bash
python -m celery -A config.celery worker --loglevel=info
```

如果你运行长期存在的外部 worker，并且不希望 `main.py` 在退出时停止它，请设置 `CELERY_MANAGED_BY_APP=false`。

### 重启独立 worker（刷新任务横幅）

拉取会新增 Celery 任务的代码之后（例如 `mind_classroom.*`），停止旧 worker 并启动新 worker，使 `[tasks]` 横幅与当前检出一致：

```bash
source ~/miniconda3/etc/profile.d/conda.sh && conda activate python313
cd /home/royw/src/MindGraph
pkill -f "celery -A config.celery worker"
python -m celery -A config.celery worker --loglevel=info --concurrency=4 -Q default,knowledge
```

启动时，`[tasks]` 必须包含 `mind_classroom.run_script` 和 `mind_classroom.run_slides`。如果由 API 托管 Celery（`CELERY_MANAGED_BY_APP=true`），改为重启 API — 它会自行替换过期横幅。

## RLS 与数据库访问

Celery worker 会导入 [config/celery.py](../../config/celery.py)，它在启动时引导 PostgreSQL RLS 迁移 URL（`bootstrap_rls_migration_from_env()`）。同步数据库路径使用 `rls_sync_session(for_celery_user)` — 确保 `.env` 中的 `DATABASE_URL` / `DATABASE_MIGRATION_URL` 与 [POSTGRES_SETUP.md](POSTGRES_SETUP.md) 一致。

## 故障排除

**Redis 连接失败**

- 启动 Redis：`sudo systemctl start redis-server`
- 确认 `REDIS_URL` 和 broker DB：`redis-cli -n 1 ping` → `PONG`

**没有 worker / 应用启动时退出**

- 确保 Redis 正在运行（`sudo systemctl start redis-server`）
- 启动应用：`python main.py`（不要依赖单独的手动 worker）
- 检查 `logs/celery_worker_error.log`

**Worker 已在运行但任务停滞**

- 检查活动 worker：`celery -A config.celery inspect active`
- 重启：停止旧 PID，然后重新启动 worker 或 `python main.py`

**可复制粘贴的命令清单（全部启动依赖）**

```bash
python -m services.infrastructure.utils.launch_commands
```

其中包含 Redis、Celery、PostgreSQL、Playwright 和 Tesseract 的提示。

## COS 镜像

当无法访问 PyPI 时，发布主机把 Celery wheel 上传到 COS；消费端从 COS 安装：

```bash
python scripts/db/update_stack_from_cos.py
```

选择 **1) Check both** 或 **2) Update both from COS**。产物位于 **`COS_SYNC_KEY_PREFIX`**（默认 `backups/mindgraph-shared`）。见 [env.example](../../env.example) 中的 `COS_SYNC_*` 和 `CELERY_TARGET_VERSION`。

## 相关文件

| 文件 | 作用 |
|------|------|
| [config/celery.py](../../config/celery.py) | Celery 应用、日志、RLS 引导、worker 信号 |
| [services/infrastructure/process/_celery_manager.py](../../services/infrastructure/process/_celery_manager.py) | `main.py` 使用的子进程 worker 启动器 |
| [services/infrastructure/utils/launch_commands.py](../../services/infrastructure/utils/launch_commands.py) | 运维速查表 |
| [tasks/](../../tasks/) | Celery 任务模块 |
