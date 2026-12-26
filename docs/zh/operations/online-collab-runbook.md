# 在线协作运维手册

**中文** · [English](../../operations/online-collab-runbook.md)

## 范围

本手册覆盖 MindGraph 在线协作路径：

- FastAPI WebSocket 端点：`/api/ws/canvas-collab/{code}`
- Redis 房间状态、参与者状态、实时 spec、扇出和空闲清理键
- PostgreSQL `diagrams.workshop_code` 会话字段和已持久化的图示 spec
- 合成探测：`scripts/collab_synthetic_probe.py`

## 必需的生产设置

启用在线协作之前，在生产环境设置这些值：

- `COLLAB_STRICT_PROD_GUARDS=1`
- `COLLAB_WS_ALLOWED_ORIGINS=https://app.example.com`
- `COLLAB_WS_ALLOW_MISSING_ORIGIN=0`
- `COLLAB_FANOUT_ORIGIN_SECRET=<random 32+ byte secret>`
- `COLLAB_JOIN_RL_FAIL_OPEN=false`
- `COLLAB_WS_MAX_PER_USER_ENDPOINT=5`
- `COLLAB_WS_MAX_PER_USER_GLOBAL=20`
- `COLLAB_WS_REDIS_GLOBAL_SOCKET_CAP=1`
- `WORKSHOP_MAX_PARTICIPANTS=500`
- `COLLAB_WS_MAX_TEXT_BYTES=1048576`
- `COLLAB_WS_MAX_JSON_DEPTH=48`
- `WORKSHOP_JOIN_RESUME_TTL_SEC=900`
- `COLLAB_WS_JWT_REVALIDATE_SEC=180`
- `LIVE_SPEC_SHUTDOWN_FLUSH_CONCURRENCY=8`
- `LIVE_SPEC_HEALTH_STALE_SAMPLE=80`

除非所有 Redis 键都已过期，并且每个 worker 同时切换，否则保持 `COLLAB_REDIS_HASH_TAGS=1`。房间范围的键使用 hash tag，以便同槽操作；全局注册表和空闲分数键单独清理，在 Redis Cluster 迁移期间仍须监控。

## 合成探测

使用金丝雀工作坊代码，以及权限足以加入房间的服务账号令牌。探测会打开两个 WebSocket 客户端，并验证正常的加入、快照、ping、更新确认和干净离开路径。

```powershell
$env:COLLAB_PROBE_WS_URL = "wss://app.example.com/api/ws/canvas-collab/ABC-123?token=<jwt>"
$env:COLLAB_PROBE_DIAGRAM_ID = "<diagram-id>"
$env:COLLAB_PROBE_REQUIRE_FULL_CYCLE = "1"
python scripts/collab_synthetic_probe.py
```

退出码：

- `0`：两个客户端都完成了配置的探测。
- `1`：一个或两个客户端未通过 WebSocket 协议检查。
- `2`：缺少探测 URL。

仅在金丝雀无法安全修改图示的冒烟检查中，把 `COLLAB_PROBE_REQUIRE_FULL_CYCLE=0`。该模式仍会验证连接、加入、快照和 ping，但不能证明更新已持久化。

## 健康检查

协作变差时检查这些项：

- Redis 进程健康和应用 Redis 启动日志。
- WebSocket origin 拒绝。尖峰通常表示前端 origin 错误、代理主机改写，或未经授权的嵌入尝试。
- 加入限流拒绝。尖峰可能表示重连循环或令牌滥用。
- 实时 spec 刷新失败。这些是防数据丢失事件；空闲清理应保留房间状态并重试，而不是销毁会话。
- `/health/websocket` 的 `collab_alerts` 包含 `live_spec_db_flush_lag_detected`。这表示 Redis 已接受的编辑早于配置的刷新窗口，尚未反映到 Postgres。
- 慢消费者驱逐和出站队列丢弃。这些指向网络或客户端性能问题。

## 事故响应

### 用户无法加入

1. 确认已设置 `COLLAB_WS_ALLOWED_ORIGINS`，并且代理把 `Host` 作为公开名称发送（`proxy_set_header Host $host`）。该 HTTPS origin 会被接受，`https://www.mindspringedu.com` 和旧的 `https://mg.mindspringedu.com` 也会被接受。其他公开 origin 必须写在列表中。纯 `http` 仍会被拒绝。拒绝日志包含 `host=`。
2. 确认 WebSocket URL 上的 JWT 有效且未过期。
3. 检查加入限流设置和 Redis 可用性。
4. 确认工作坊代码存在于 Redis `sessionmeta` 以及 PostgreSQL `diagrams.workshop_code`。

### 编辑停止同步

1. 对金丝雀房间运行合成探测。
2. 检查 Redis 扇出日志中无效的 origin-secret 信封。
3. 检查更新拒绝日志中的版本缺口、schema 错误或锁过滤器。
4. 确认 `COLLAB_WS_MAX_TEXT_BYTES` 足以容纳完整快照帧。

### 空闲停止没有清空房间

超时后仍保持活动的空闲房间，通常表示最后一次实时 spec 刷新失败。这是有意为之：Redis 状态会保留，以便下一次清理可以重试而不丢失编辑。

1. 检查实时 spec 刷新失败日志中的数据库锁超时或 advisory lock 争用。
2. 确认 PostgreSQL 健康，并且目标图示行没有被长事务锁定。
3. 数据库恢复后，让清理重试，或由所有者再次停止会话。
4. 除非已核实持久化的 `diagrams.spec`，否则不要手动清除实时 spec 键。

### 重复工作坊代码迁移失败

唯一活动工作坊代码迁移会在已存在重复的未删除行时中止。

1. 在 PostgreSQL 中列出重复的活动 `workshop_code` 值。
2. 决定每一行由哪个活动会话拥有。
3. 清除非拥有行上过期的 `workshop_code` 字段。
4. 重新运行迁移。

## 手动恢复说明

- 优先通过所有者停止路径结束会话，使实时 spec 刷新、数据库清空、广播和 Redis 销毁保持有序。
- 检查数据库 spec 之前，避免删除 Redis 实时 spec 键。
- 如果 worker 在关闭期间崩溃，保留的实时 spec 键应由下一次清理或关闭刷新过程刷出。
- 轮换 `COLLAB_FANOUT_ORIGIN_SECRET` 时，一起部署所有 worker，否则滚动期间可能出现跨 worker 扇出丢弃。

## 检查卡住的房间

使用规范化后的工作坊代码：

```shell
HGETALL workshop:sessionmeta:{CODE}
HLEN workshop:participants:{CODE}
ZSCORE workshop:idle_scores CODE
GET workshop:code_to_diagram:{CODE}
JSON.GET workshop:live_spec:{CODE} $
```

如果禁用了 hash tag，去掉 `CODE` 周围的花括号。

## 合成探测

使用 `scripts/collab_synthetic_probe.py`，并设置：

- `COLLAB_PROBE_WS_URL`
- `COLLAB_PROBE_TIMEOUT_S`
- `COLLAB_PROBE_DIAGRAM_ID`
- `COLLAB_PROBE_SEND_UPDATE=1`

探测会验证加入、快照、ping/pong，以及可选的空更新确认。
