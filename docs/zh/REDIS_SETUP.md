# Ubuntu 上的 Redis 安装指南

**中文** · [English](../REDIS_SETUP.md)

## 版本预期（MindGraph）

开发和生产都运行 **Redis 8.6**（从较旧发行版升级时，8.4+ 仍然合理，但我们实际运行和测试的是 8.6）。token 用量流在 8.6 上使用带 **IDMPAUTO** 的 **XADD**，这需要较新的 **Python** 客户端：

- **软件包：** PyPI 上的 `redis` 发行版（通常称为 redis-py；以 `import redis` 导入）。
- **版本：** 至少为 [requirements.txt](../../requirements.txt) 中的版本（当前为 `redis>=7.4.0`）；如果启动时报缺少 `idmpauto=`，在应用环境中运行 `pip install -U "redis"`。

服务器 8.6 加上最新的 `redis` 包，可避免旧的 `xadd` / `idmpauto` 客户端不匹配。

## 为什么升级到 Redis 8.4？性能改进

Redis 8.4 相对 Redis 7.0 带来显著性能提升：

### 性能收益

| 改进 | 收益 | 对 MindGraph 的影响 |
|------------|---------|---------------------|
| **命令执行快 87%** | 命令执行最多快 87% | 限流、短信验证、验证码检查明显更快 |
| **吞吐量 2 倍** | 每秒处理的操作数翻倍 | 可承载 2 倍并发用户 |
| **复制快 18%** | 节点间数据同步快 18% | 更适合多服务器部署 |
| **查询处理 16 倍** | Redis Query Engine 能力提升 16 倍 | 复杂查询（用于限流的有序集合）明显更快 |
| **内存降低 92%** | 字符串和数组的存储更优化 | 短信验证码、验证码存储占用更少内存 |

### 技术改进

1. **多线程 I/O**：更好地处理并发连接
2. **优化的数据结构**：统一的键值对象降低内存开销
3. **增强的复制**：数据同步更快
4. **查询引擎改进**：复杂操作性能更好

### 实际影响

对 MindGraph 的使用场景：
- **限流**：检查最多快 87%（高流量场景至关重要）
- **短信验证**：GET/SET/DELETE 操作更快
- **验证码存储**：内存占用更低（可能降低 92%）
- **Token 缓冲**：列表操作性能更好
- **活动追踪**：有序集合操作更高效

**结论**：Redis 8.4 可以承载 **2 倍并发用户**，响应时间快 **87%**，并且**内存占用更低**。

## 安装

**这是通过 apt 获取 Redis 8.4 最简单的方式！** 只需添加官方 Redis 仓库并安装。

**第 1 步：安装所需软件包**

```bash
sudo apt-get install lsb-release curl gpg
```

**第 2 步：添加官方 Redis 仓库**

```bash
# Add Redis GPG key
curl -fsSL https://packages.redis.io/gpg | sudo gpg --dearmor -o /usr/share/keyrings/redis-archive-keyring.gpg
sudo chmod 644 /usr/share/keyrings/redis-archive-keyring.gpg

# Add Redis repository
echo "deb [signed-by=/usr/share/keyrings/redis-archive-keyring.gpg] https://packages.redis.io/deb $(lsb_release -cs) main" | sudo tee /etc/apt/sources.list.d/redis.list
```

**第 3 步：更新软件包列表并安装 Redis 8.4**

```bash
sudo apt-get update
sudo apt-get install redis
```

**或安装指定版本：**

```bash
sudo apt-get install redis=6:8.4.0-1rl1~$(lsb_release -cs)1
```

**第 4 步：启用并启动 Redis**

```bash
sudo systemctl enable redis-server
sudo systemctl start redis-server
```

**第 5 步：验证安装**

```bash
redis-cli --version
redis-cli ping  # Should return: PONG
redis-cli INFO server | grep redis_version  # Should show: redis_version:8.4.0
```

**优点：**
- ✅ **安装简单** — 只需添加仓库并 apt install
- ✅ 获得 Redis 8.4（最新稳定版）
- ✅ 可通过 `apt upgrade` 轻松升级
- ✅ 原生 Ubuntu 服务集成
- ✅ 通过 apt 自动更新

**注意：** 如果已从 Ubuntu 仓库安装 Redis 7.0，它会被升级到 8.4。数据会保留。

## 管理 Redis 服务

```bash
# Start Redis
sudo systemctl start redis-server

# Stop Redis
sudo systemctl stop redis-server

# Restart Redis
sudo systemctl restart redis-server

# Enable auto-start on boot
sudo systemctl enable redis-server

# Check status
sudo systemctl status redis-server
```

## 验证安装

```bash
redis-cli ping
```

期望输出：`PONG`

## 配置

Redis 默认运行在 `localhost:6379`。在 `.env` 文件中配置：

```bash
REDIS_URL=redis://localhost:6379/0
```

## 键内存直方图（Redis 8.6+）

MindGraph 会在启动时尝试打开 **键内存直方图**（`CONFIG SET key-memory-histograms yes`），以便 Redis 暴露每个键的大小分布（例如通过 `INFO` / 调试）。在许多服务器上，这**无法在运行时生效**：Redis 把该设置视为**仅启动时有效**，或 `CONFIG` 受到限制，因此你可能看到类似 *key-memory-histograms not applied at runtime* 的 INFO 日志。这是预期行为，除非你需要该功能，否则可以安全忽略。

要真正启用直方图，该指令必须在 Redis **启动之前**就存在（或你的主机必须允许通过其控制面修改）。

### Linux（Debian/Ubuntu，本地 `redis-server`）

**自动（推荐）：** 当你以 **root** 运行 MindGraph 安装脚本，且 Redis 为 8.6+ 时，脚本可以修补系统 `redis.conf` 并重启 Redis。该路径实现于 `scripts/setup/setup.py`（`ensure_redis_key_memory_histograms_linux()`），通常位于 `/etc/redis/redis.conf` 或 `/etc/redis.conf`。如果在首次安装之后升级了 Redis，请重新运行安装：

```bash
sudo $(which python3) scripts/setup/setup.py
```

使用与项目相同的 Python（conda：`sudo $(which python3)`，以便 sudo 解析到你的解释器）。

**手动：**

1. 编辑当前生效的配置（通常是 `/etc/redis/redis.conf`）：

   ```conf
   # MindGraph: INFO keysizes memory histograms (Redis 8.6+)
   key-memory-histograms yes
   ```

2. 重启 Redis：

   ```bash
   sudo systemctl restart redis-server
   ```

3. 确认：

   ```bash
   redis-cli CONFIG GET key-memory-histograms
   ```

   应看到 `key-memory-histograms` 后跟 `yes`。

### Windows、Docker、云 / 托管 Redis

- **Windows（本地安装）：** 在 Redis 配置文件中加入 `key-memory-histograms yes`（路径取决于安装程序），然后重启 Redis 服务或进程。
- **Docker：** 在挂载进容器的自定义 `redis.conf` 中设置该指令，或使用在 `redis-server` 启动前写入配置的 `entrypoint`；改完配置后重启容器。
- **托管服务商**（ElastiCache、Azure Cache 等）：使用厂商的参数组或控制台；通常无法从 MindGraph 进程修补 `redis.conf`。

在启动时启用之后，MindGraph 运行时的 `CONFIG SET` 可能成功，也可能变得不必要；无论哪种情况，直方图都会生效。

## 检查状态

```bash
sudo systemctl status redis-server
```

**期望输出：**
- `Active: active (running)` — Redis 正在运行
- `enabled` — 已配置开机自启
- `Status: "Ready to accept connections"` — 可以开始使用
- 监听 `127.0.0.1:6379` — 默认端口

## 查看 Redis 日志

### 实时日志（跟随模式）
```bash
sudo journalctl -u redis-server -f
```

### 最近日志（最后 100 行）
```bash
sudo journalctl -u redis-server -n 100
```

### 今天以来的日志
```bash
sudo journalctl -u redis-server --since today
```

### 带时间戳的日志
```bash
sudo journalctl -u redis-server --since "1 hour ago"
```

### 直接查看日志文件（如已配置）
```bash
# Default log location (if logfile is set in redis.conf)
sudo tail -f /var/log/redis/redis-server.log

# Or check redis.conf for logfile location
sudo grep "^logfile" /etc/redis/redis.conf
```

## VPN / 中国地理强制键（可选）

当 `VPN_CN_KICKOUT_ENABLED` 为 true 时，应用会在 Redis 中存储每个用户的 VPN/地理状态（见 `services/redis/keys.py`）：

| 键模式 | 用途 |
|-------------|---------|
| `geo:login_cc:{user_id}` | 登录时的国家代码（或一次性回填） |
| `geo:last_ip:{user_id}` | 最近观察到的客户端 IP |
| `geo:last_cc:{user_id}` | 最近解析出的国家 |

TTL 与访问令牌会话窗口一致（`TTL_ACCESS_SESSION`）。命中 Redis 快速路径的请求（同一 IP）以及访问令牌刷新时，TTL 会向前滑动，因此长时间的浏览器会话在用户保持活跃时不会悄悄丢掉基线。

## 常用命令

```bash
# Stop Redis
sudo systemctl stop redis-server

# Restart Redis
sudo systemctl restart redis-server

# View Redis logs (real-time)
sudo journalctl -u redis-server -f
```
