# Fail2ban + AbuseIPDB（MindGraph）

**中文** · [English](../FAIL2BAN_SETUP.md)

MindGraph 在 [`resources/fail2ban/`](../../resources/fail2ban/) 下提供 **Fail2ban 模板**，以及用于部署和 **封禁 → AbuseIPDB** 上报的 Python 模块 **`fail2ban_integration`**。Fail2ban **守护进程**运行在 **Linux 主机**上（systemd），不在 FastAPI 进程内。

## 官方 AbuseIPDB + Fail2Ban 教程

AbuseIPDB 文档描述的是**原厂**集成：Fail2ban **v0.10.0+** 自带 `action.d/abuseipdb.conf`（用 curl 调用 `POST /api/v2/report`）、`jail.local` 中的 `action_abuseipdb`，以及每个 jail 的选项如 `abuseipdb_apikey` 和 `abuseipdb_category`（例如 **18** 暴力破解、**22** SSH）。前置条件、启用方式、分类表和故障排除（API 限额、约 **15 分钟**的重复上报节流 — 他们建议 `bantime = 900` 或更高以对齐该窗口）见 **[Integrating AbuseIPDB with Fail2Ban](https://www.abuseipdb.com/fail2ban.html)**。

本仓库的 **MindGraph + NPM** 流程使用**自定义**的 `action.d/mindgraph-abuseipdb.conf`，它调用随仓库提供的 Python 上报器（读取 `/etc/fail2ban/abuseipdb.conf`），使封禁上报与应用侧分类一致，并且不必把 API 密钥写进 `jail.local`。如果你已经为其他 jail（例如 `sshd`）使用 AbuseIPDB 的**内置** action，可以继续保留；我们的模板针对 **Nginx Proxy Manager** 访问日志和 MindGraph 部署路径。

### AbuseIPDB APIv2 参考（Python 文档）

权威参数表和示例：**[AbuseIPDB APIv2](https://docs.abuseipdb.com/?python#introduction)**。

| 范围 | 链接 |
|------|------|
| Fail2Ban `actionban` → `POST /report`（`categories`、`Key` 头、URL 编码的 `ip`） | [Configuring Fail2Ban](https://docs.abuseipdb.com/?python#configuring-fail2ban) |
| `GET /check` — `ipAddress`、`maxAgeInDays`、`abuseConfidenceScore`、可选 `verbose` | [CHECK endpoint](https://docs.abuseipdb.com/?python#check-endpoint) |
| `GET /reports` — 某个 IP 的分页上报历史 | [REPORTS endpoint](https://docs.abuseipdb.com/?python#reports-endpoint) · [Reports parameters](https://docs.abuseipdb.com/?python#reports-parameters) |
| `POST /report` — 提交一条上报（与 Fail2Ban 相同操作；MindGraph 锁定 / 封禁动作使用） | [REPORT endpoint](https://docs.abuseipdb.com/?python#report-endpoint) · [Report parameters](https://docs.abuseipdb.com/?python#report-parameters) |

**注意：** **REPORTS**（复数）列出已有上报；**REPORT**（单数）创建一条上报。不要混淆。

## 前置条件

- `sudo apt install fail2ban`（或你的发行版对应命令）
- `sudo systemctl enable --now fail2ban`
- 主机可读磁盘上的 **Nginx Proxy Manager**（或其他反向代理）访问日志

`scripts/setup/setup.py` 的 **第 9 步**（系统验证）会在 Linux 上运行 **`fail2ban-client status`**，并像 Redis 一样打印 **SUCCESS** 或 **WARNING**，并指向本文档。

### 随仓库提供的 CLI（check / deploy / reload）

在 Linux 上从 MindGraph 仓库根目录运行（设置 `PYTHONPATH` 或使用可编辑安装）：

```bash
python3 -m services.infrastructure.security.fail2ban_integration check
sudo PYTHONPATH="$PWD" python3 -m services.infrastructure.security.fail2ban_integration setup --npm-home /root/npm --proxy-host 1
```

子命令：**`check`**（状态 + jail + logpath）、**`deploy`**（复制模板并修补 MindGraph 路径；可选 `--npm-home` / `--proxy-host`）、**`reload`**、**`validate`**（对已配置日志运行 `fail2ban-regex`）、**`setup`**（deploy + reload + check）。对该模块或每个子命令使用 **`--help`**。

在 **Linux** 上，应用启动时会运行相同检查（仅主 worker），如果 Fail2ban 缺失、守护进程未运行、模板不在 `/etc/fail2ban` 下，或 `npm-mindgraph` jail 未加载，会**退出并打印可复制粘贴的说明**。在 `.env` 中用 **`FAIL2BAN_STARTUP_CHECK=false`** 关闭（例如没有 Fail2ban 的 Docker 或开发主机）。可选的 **`FAIL2BAN_ETC`** 覆盖配置根目录（默认 `/etc/fail2ban`）。

对于**全部**启动依赖（Redis 端口空闲、HTTP 端口、Celery、PostgreSQL 提示、Tesseract）：运行 **`python -m services.infrastructure.utils.launch_commands`**，并使用打印出的速查表。

## Nginx Proxy Manager — 标准布局（所有服务器相同）

NPM 通常从我们称为 **`NPM_HOME`** 的目录部署（例如 `~/npm` 或 `/root/npm`）。典型的 **`docker-compose.yml`**：

```yaml
services:
  app:
    image: 'jc21/nginx-proxy-manager:latest'
    restart: unless-stopped
    environment:
      TZ: "Australia/Brisbane"
    ports:
      - '80:80'
      - '81:81'
      - '443:443'
    volumes:
      - ./data:/data
      - ./letsencrypt:/etc/letsencrypt
```

在**主机**上，日志位于 **`NPM_HOME/data/logs/`**（因为 `./data` 被绑定挂载到容器内的 `/data`）。每个代理主机的访问日志用途如下：

| 文件 | 用作 Fail2ban `logpath` |
|------|----------------------------|
| `proxy-host-<N>_access.log` | **是** — 每个代理主机一个文件（把 `<N>` 换成 NPM 中的 ID；第一个代理通常是 `1`）。 |
| `proxy-host-<N>_error.log` | 可选 — 如果按错误做 jail，使用单独的 filter。 |
| `fallback_http_access.log` | 回退 / 默认主机流量（与特定代理不同）。 |
| `fallback_*_error.log` | 仅错误；仅在你编写匹配 filter 时使用。 |

root 安装上第一个代理主机的**规范路径**：

```text
/root/npm/data/logs/proxy-host-1_access.log
```

如果不是 `/root/npm`，请使用真实的 **`NPM_HOME`**（例如 `/home/deploy/npm/data/logs/proxy-host-1_access.log`）。

把该确切路径写入 **`jail.d/mindgraph-npm.local.conf`** 的 `logpath = ...`。用下面命令验证：

```bash
sudo fail2ban-regex /root/npm/data/logs/proxy-host-1_access.log /etc/fail2ban/filter.d/npm-mindgraph.conf
```

## 基线黑名单文件（`data/abuseipdb/`）

仓库包含 [`data/abuseipdb/blacklist_baseline.txt`](../../data/abuseipdb/blacklist_baseline.txt)（在你填充之前只有注释）。启动时，MindGraph 会把这些 IP **合并**进 Redis（与中间件黑名单查找使用同一集合），因此它们会在远程同步之间保留。从 API 刷新：

```bash
python scripts/setup/download_abuseipdb_baseline.py
```

格式和再分发说明见 [`data/abuseipdb/README.md`](../../data/abuseipdb/README.md)。

### Redis 共享黑名单键（AbuseIPDB + CrowdSec + 基线）

MindGraph 把**合并后的**封禁列表存在单个 Redis **SET** 键中：

| 键 | 内容 |
|-----|----------|
| `abuseipdb:blacklist:ips` | 来自 AbuseIPDB `GET /blacklist` 的 IP（替换同步），以及从 `data/abuseipdb/blacklist_baseline.txt`、CrowdSec Raw IP List API 和 `data/crowdsec/blocklist_baseline.txt` 合并 **`SADD`** 的 IP。前缀是历史名称；该集合**不只**属于 AbuseIPDB。 |

可选元数据：`abuseipdb:blacklist:meta`（AbuseIPDB 同步）、`crowdsec:blocklist:meta`（上次 CrowdSec 拉取时间）。

**COS 镜像（多服务器）：** 生产/测试/开发可以共用**同一套** `.env` 密钥（COS + AbuseIPDB + CrowdSec）。控制面是 **`COS_SYNC_ROLE`**，而不是去掉密钥：

| 主机 | 设置 |
|------|----------|
| **一台发布者** | `COS_SYNC_ENABLED=true`、`COS_SYNC_ROLE=publisher` — 每天拉取一次 CrowdSec / AbuseIPDB API，并上传到 COS |
| **其余所有主机** | `COS_SYNC_ENABLED=true`、`COS_SYNC_ROLE=consumer` — 只从 COS 拉取封禁列表（避免 CrowdSec 约每天 1 次拉取触发 HTTP 429） |

使用共享同步前缀，使每个环境读取相同对象（PG 转储仍可按环境分开）：

```bash
COS_KEY_PREFIX=backups/mindgraph-CHANGE          # optional; default is {env}/backups
COS_SYNC_KEY_PREFIX=backups/mindgraph-shared     # shared blocklists / Celery / Playwright / GeoLite
```

`COS_SYNC_KEY_PREFIX` 下的布局：

```
sync/crowdsec/blocklist.txt + meta.json
sync/abuseipdb/blocklist.txt + meta.json
sync/geolite/GeoLite2-Country.mmdb + meta.json
sync/celery/…  sync/playwright/… (browser + apt-deps)
```

**播种 / 强制发布**（仅发布者主机；同一天不要在超过一台机器上运行 CrowdSec 强制拉取）：

```bash
python scripts/db/publish_blocklists_to_cos.py --as-publisher
python scripts/db/publish_blocklists_to_cos.py --as-publisher --prune-orphan-qdrant
```

从 **Admin → Settings → COS**（`/api/auth/admin/cos/crowdsec|abuseipdb|geolite/...`）管理同步。见 [`env.example`](../../env.example) 中的 `COS_SYNC_*`。

封禁列表 COS **发布**由进程内封禁列表调度器运行（`BACKUP_HOUR`）。COS 镜像调度器在发布者上发布 Celery、Playwright 和 GeoLite，并在消费端拉取封禁列表和栈产物。它不会发布向量服务器。`--prune-orphan-qdrant` 仍会删除 `meta.json` 未点名的遗留 `sync/qdrant/` tarball。

### 验证请求热路径（每个请求一次 `SISMEMBER`）

启用 **`ABUSEIPDB_BLACKLIST_LOOKUP_ENABLED`** 和/或 CrowdSec 查找时，中间件会对客户端 IP 在 **`abuseipdb:blacklist:ips`** 上调用一次 **`SISMEMBER`**（黑名单检查本身没有额外的 Redis 往返）。

**预发检查** — 在另一个终端中，一边访问应用一边观察命令：

```bash
redis-cli -u "$REDIS_URL" MONITOR
```

触发一个不会被中间件跳过的请求（不是 `/health` 等）。对每个此类请求，你应看到针对黑名单键的一次 **`SISMEMBER`**。会话、限流等可能出现其他键上的 `GET`/`SET`。

可选：把 **`IP_REPUTATION_SISMEMBER_CACHE_TTL_SECONDS`**（见 [`env.example`](../../env.example)）设为一个较小值（例如 `2`）。该 TTL 在**启动时读取一次**（连同 SISMEMBER 进程内缓存）；在该窗口内，**同一规范化客户端 IP** 可以跳过一次 Redis 往返。在 TTL 过期或成功同步封禁列表后清缓存之前，条目可能短暂过期。更改此变量需要重启进程。

Redis 连接之后，应用会把 AbuseIPDB/CrowdSec 查找相关的环境开关**快照**一次（`ip_reputation_env_snapshot`），这样中间件热路径就不会在每个请求上重新解析 `os.getenv`。要让 `.env` 变更生效，需要重启进程。

## 1. MindGraph 中的 AbuseIPDB（应用）

配置 [`env.example`](../../env.example) → `.env`：

- `ABUSEIPDB_ENABLED=true`
- `ABUSEIPDB_API_KEY=...`
- **`ABUSEIPDB_CHECK_ENABLED=false`**（默认）— 不发起实时 **`GET /check`** 调用；拦截只使用 Redis 中的**每日黑名单**（加上基线文件）。仅当你需要按 IP 做信誉检查时才设为 **`true`**（计入 AbuseIPDB **check** 配额，并带 Redis 缓存）。
- 可选：`ABUSEIPDB_BLACKLIST_SYNC_ENABLED`、阈值、TTL

启用后，每日**黑名单同步**在应用内运行（Redis 锁）；**中间件**拦截已同步 Redis 集合中的 IP。**锁定**和 **Fail2ban** 在这些功能触发时仍可 **`POST /report`**（与 check 配额分开）。

**同步何时运行：** 封禁列表调度器与自动数据库备份使用同一时钟 — **`BACKUP_HOUR`**（默认 **3** = 本地时间 03:00），因此日志与备份/COS 活动对齐。它不用 `ABUSEIPDB_BLACKLIST_SYNC_INTERVAL_SECONDS` 做定时；除非 **`ABUSEIPDB_BLACKLIST_SYNC_RELAX_MIN_INTERVAL=true`**，该变量仍会**钳制**到至少 **86400** 秒（24 小时），以符合 AbuseIPDB API 语义。AbuseIPDB **Standard** 档每天允许 **5** 次 `GET /blacklist`（[速率限制](https://docs.abuseipdb.com/?python#api-daily-rate-limits)）。遇到 **HTTP 429** 时，调度器会等待 **`Retry-After`**（或 3600 秒）再重试，并记录速率限制头。

## 2. 部署 Fail2ban 模板

从 MindGraph 仓库根目录（Linux）：

```bash
export MINDGRAPH_ROOT=/path/to/MindGraph
chmod +x scripts/deploy/fail2ban_sync.sh
sudo env MINDGRAPH_ROOT="$MINDGRAPH_ROOT" ./scripts/deploy/fail2ban_sync.sh
```

或手动复制：

```bash
sudo cp -r resources/fail2ban/filter.d/* /etc/fail2ban/filter.d/
sudo cp -r resources/fail2ban/jail.d/* /etc/fail2ban/jail.d/
sudo cp -r resources/fail2ban/action.d/* /etc/fail2ban/action.d/
```

`deploy_fail2ban_templates` 和上面的脚本会**覆盖** `/etc/fail2ban/` 下同名文件 — 重新部署前请备份本地修改。

### 在 `fail2ban-client reload` 之前编辑

1. **`jail.d/mindgraph-npm.local.conf`**
   - 把 `logpath` 设为 **`NPM_HOME/data/logs/proxy-host-<N>_access.log`**（见上文 [Nginx Proxy Manager — 标准布局（所有服务器相同）](#nginx-proxy-manager--标准布局所有服务器相同)）。仓库默认 **`enabled = true`**；如果路径尚未正确、需要先关闭 jail，请设为 **`enabled = false`**。
   - **防火墙 + AbuseIPDB（默认）：** jail 把 **`%(action_)s`**（发行版默认封禁动作，例如 iptables/nftables）与 **`mindgraph-abuseipdb`** 串联。没有第一行时，Fail2ban 只会运行 Python 上报器，**不会**添加内核防火墙规则。如果 `fail2ban-client reload` 在 `action_` 上报错，运行 `sudo fail2ban-client -d`，并与你的 `/etc/fail2ban/jail.local` / `[DEFAULT]` 对齐（有的安装使用 `nftables`，有的使用 `iptables`）。
   - **仅上报：** 如果拦截由其他地方完成（CDN、上游），把 `action` 块替换为单行 `action = mindgraph-abuseipdb`。

2. **`action.d/mindgraph-abuseipdb.conf`**
   - 把 **`/CHANGE/ME/MindGraph`** 换成你的 MindGraph 克隆的**绝对路径**（与 `python3 -m ...` 的 `cd` 使用同一字符串）。
   - **Miniconda：** Fail2ban 以最小环境运行；按 action 文件注释块所示，把 `actionban` 指向 conda 环境的 Python（例如 `~/miniconda3/envs/mindgraph/bin/python`），或在服务器上把该解释器符号链接为 `python3`。

3. **封禁上报用的 API 密钥**（Fail2ban 不读取 `.env`）：

   ```bash
   sudo install -m 600 /dev/null /etc/fail2ban/abuseipdb.conf
   sudo sh -c 'echo "KEY=YOUR_ABUSEIPDB_API_KEY" >> /etc/fail2ban/abuseipdb.conf'
   ```

   见 [`resources/fail2ban/abuseipdb.conf.example`](../../resources/fail2ban/abuseipdb.conf.example)。

### 验证 filter

```bash
sudo fail2ban-regex /full/path/to/proxy-host-1_access.log /etc/fail2ban/filter.d/npm-mindgraph.conf
```

### 重新加载

```bash
sudo fail2ban-client reload
sudo fail2ban-client status npm-mindgraph
```

## 3. 测试 AbuseIPDB CLI（封禁上报）

```bash
cd /path/to/MindGraph
export PYTHONPATH="$PWD"
python3 -m services.infrastructure.security.fail2ban_integration.report_ban 198.51.100.1
```

## 4. 可选：`allowipv6` 警告

如果日志显示 `'allowipv6' not defined`，在 `/etc/fail2ban/jail.local` 中加入：

```ini
[DEFAULT]
allowipv6 = auto
```

## 5. 说明

- **黑名单 API** 可能需要 AbuseIPDB 订阅；如果同步返回 HTTP 403/401，应用会记录日志并继续；**check** + **report** 仍按你的套餐工作。`/blacklist`、`/check` 或 `/report` 上的 **HTTP 429** 会记录 **`Retry-After`**，以及存在时的 **`X-RateLimit-*`**。
- 检查真实 NPM 日志行之后再收紧 `failregex`，避免拦截合法用户（例如大量 401）。
