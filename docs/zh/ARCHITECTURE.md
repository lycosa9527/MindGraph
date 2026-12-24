# MindGraph — 在线协作架构

**中文** · [English](../ARCHITECTURE.md)

画布工作坊 WebSocket 扇出。模块文档列于 [README.md](README.md)。实现：`services/features/ws_redis_fanout_publish.py`、`services/features/ws_pg_notify_fanout.py` 以及 `services/online_collab/`。运维步骤：[在线协作手册](operations/online-collab-runbook.md)。

_已于 2026-10-10 对照上述包核对。Redis 键名定义在 `services/online_collab/`。_

---

## 概述

在线协作（工作坊）模块让教师通过 WebSocket 协同编辑图示。目标是每个会话 200–500 名并发用户。技术栈为：

- **FastAPI**（Uvicorn worker）— WebSocket 端点
- **Redis 8.6** — 会话状态、实时 spec 存储、pub/sub 广播、限流
- **PostgreSQL 18.3** — 权威图示存储、会话生命周期

---

## 扇出拓扑

```
Client A  ──ws──►  Worker-1  ──SPUBLISH──►  Redis Pub/Sub channel
                                              │
                        ┌─────────────────────┤
                        │                     │
                     Worker-1              Worker-2  …  Worker-N
                   (listener)            (listener)
                        │                     │
                    local sockets         local sockets
                  (ACTIVE_CONNECTIONS)   (ACTIVE_CONNECTIONS)
```

### 投递链（每次广播）

1. **发送方**调用 `publish_workshop_fanout_async(envelope)`。
2. `SPUBLISH`（分片 pub/sub，默认）或 `PUBLISH`（回退）到工作坊频道。
3. 每个 worker 的 `ws_redis_fanout_listener` 收到消息后调用 `deliver_local_workshop_broadcast`。
4. 载荷先**一次性**预编码为字节，再经 `asyncio.TaskGroup + asyncio.Semaphore(50)` 扇出到房间分片。
5. 每个分片遍历其 `ConnectionHandle` 对象，调用 `handle.send_queue.put_nowait(payload)`。
6. 每个 handle 的 `_writer_loop`（后台 `asyncio.Task`）出队并调用 `ws.send_bytes`。

### 回退链

```
SPUBLISH  ──fails──►  PUBLISH  ──fails──►  PG LISTEN/NOTIFY  (COLLAB_PG_NOTIFY_FALLBACK=1)
```

当 `PUBLISH` 抛出 `RedisError` 时，后台任务会发布到本机 PG 频道（`collab_{hostname}`）。启动时有一个 `asyncio.Task` 监听器执行 `LISTEN`，并在收到通知时调用 `deliver_local_workshop_broadcast`。

---

## 每连接写入架构

```
incoming ws frame
       │
  handler coroutine
       │
  handle.send_queue.put_nowait(payload)   ← O(1), non-blocking
       │
  _writer_loop (background asyncio.Task)
       │
  ws.send_bytes(payload)
```

- **有界队列**（`asyncio.Queue(maxsize=WORKSHOP_WS_QUEUE_SIZE)`）。
- **慢消费者驱逐**：若 `put_nowait` 抛出 `QueueFull`，则驱逐该 handle，并以代码 4008 关闭 WebSocket。
- **合并**：50 ms 窗口内的 `node_editing` 帧会按对端合并为批量帧，从而降低大房间中的队列深度。
- **背压策略**：`update` / `node_editing` 使用 `put_nowait`（队列满则丢弃）；`join` / `room_state` / `error` 始终入队。

---

## 参与者存储（Redis 8.6 HASH + HEXPIRE）

```
participants:{code}   (HASH)
  field: str(user_id)
  value: int(join_epoch_seconds)
  per-field TTL: HEXPIRE (Redis 7.4+), fallback: whole-key EXPIRE
```

操作：
- **加入**：`HSET` + `HEXPIRE`（较旧 Redis 上为 `EXPIRE`）。
- **心跳**：带 `GT` 标志的 `HEXPIRE`（只延长，从不缩短）。
- **离开**：`HDEL` + `HLEN`（检查是否为空 → 可能将 spec 刷入 PG）。
- **计数**：`HLEN`（替代 `SCARD`）。
- **列表**：`HKEYS`（替代 `SMEMBERS`）。

---

## 实时 Spec 存储

### 写入路径

```
WS update → mutate_live_spec_after_ws_update
                │
         json_backend_available?
          Yes ─► _mutate_live_spec_json        (RedisJSON fast path)
                    │                                │
               JSON.MERGE (granular)          JSON.SET (full replace)
                    │                                │
                 on failure ──────────────────►  WATCH/MULTI/EXEC loop
          No  ─► WATCH/MULTI/EXEC loop         (up to 10 retries, exp. backoff)
```

### 部分 JSONB 刷写（PostgreSQL）

`apply_live_update` 返回 `(doc, version, changed_keys: frozenset)`。

- `__full__` 哨兵 → 整列写入：`UPDATE diagrams SET spec = :spec WHERE id = :id`。
- 否则 → 部分写入：`UPDATE diagrams SET spec = jsonb_set(jsonb_set(spec, '{nodes}', ...), '{connections}', ...)`，仅更新已变更的顶层键，可将线路流量削减 70–90%。

已变更键记录在 Redis 集合 `workshop:live_changed_keys:{code}` 中，并在每次数据库刷写前原子地读取并清空。

---

## 会话清理（PostgreSQL 18 MERGE）

```sql
MERGE INTO diagrams AS t
USING (
    SELECT id, workshop_code
    FROM   diagrams
    WHERE  workshop_code IS NOT NULL
      AND  NOT is_deleted
      AND  workshop_expires_at IS NOT NULL
      AND  workshop_expires_at <= :now
) AS s ON t.id = s.id
WHEN MATCHED THEN
    UPDATE SET workshop_code = NULL, ...
RETURNING t.id, s.workshop_code   -- s.workshop_code = pre-update value
```

`RETURNING s.workshop_code`（不是 `t.workshop_code`）给出原始代码，以便清除 Redis 键。每次清理运行由一把 15 分钟的 NX 锁把关，并带 5 分钟心跳。

---

## 限流

加入限流（按用户 + 按 IP）由单个原子 Lua 脚本经 `EVALSHA` 执行（启动时通过 `SCRIPT LOAD` 预加载）。一次 Redis 往返即可原子地检查并递增两个计数器，避免分次检查之间的竞态。

---

## Redis 键命名空间

| 键模式 | 类型 | 用途 |
|-------------|------|---------|
| `workshop:session:{code}` | HASH | 会话元数据（diagram_id、org_id、visibility、expires_at） |
| `workshop:session_meta:{code}` | HASH | 轻量元数据缓存（供 CLIENT TRACKING 使用） |
| `workshop:registry:{code}` | HASH | 代码→图示映射 |
| `participants:{code}` | HASH | 参与者 user_id，带按字段 TTL |
| `workshop:live_spec:{code}` | String/JSON | 实时图示 spec（RedisJSON 或普通字符串） |
| `workshop:live_changed_keys:{code}` | SET | 自上次数据库刷写以来变更的顶层 spec 键 |
| `workshop:live_flush_pending:{code}` | String | 数据库刷写调度的防抖键 |
| `workshop:live_last_db_flush:{code}` | String | 上次成功数据库刷写的时间戳 |
| `workshop:idle_scores` | ZSET | code → last_activity_epoch（用于空闲监控） |
| `workshop:idle_kick_lock:{code}` | String | 空闲踢出的 NX 锁（一个 worker） |
| `workshop:idle_warning_sent:{code}` | String | 标志：空闲警告已发送到房间 |
| `workshop:mutation_idle:{code}` | String | 上次变更时间戳（用于空房间刷写触发） |
| `workshop:editors:{code}` | HASH | 节点 → user_id 的活动编辑锁 |
| `workshop:rate_limit:join:user:{uid}` | String | 用户加入限流计数器 |
| `workshop:rate_limit:join:ip:{ip}` | String | IP 加入限流计数器 |

---

## 环境变量参考

| 变量 | 默认值 | 用途 |
|---|---|---|
| `COLLAB_REDIS_JSON_LIVE_SPEC` | `1` | 实时 spec 存储使用 RedisJSON（0 = 仅 WATCH 循环） |
| `COLLAB_REDIS_SPUBLISH` | `1` | 广播使用 SPUBLISH（分片 pub/sub） |
| `COLLAB_REDIS_STREAMS_AUDIT` | `0` | 每次发布后 XADD 审计日志 |
| `COLLAB_REDIS_WAIT_DURABILITY` | `0` | 创建/销毁会话流水线后执行 WAIT 1 200 |
| `COLLAB_REDIS_HASH_TAGS` | `0` | 集群键共置用的 Redis hash tag |
| `COLLAB_PG_NOTIFY_FALLBACK` | `0` | Redis 发布失败时回退到 PG LISTEN/NOTIFY |
| `COLLAB_IDLE_MONITOR_CONCURRENCY` | `20` | 每轮最多并发评估的过期代码数 |
| `COLLAB_JSON_THREAD_OFFLOAD_BYTES` | `65536` | 将 JSON 卸载到线程池的载荷大小阈值 |
| `WORKSHOP_FANOUT_SHARD_CONCURRENCY` | `50` | 扇出投递中最多并发分片任务数 |
| `WORKSHOP_SLOW_CONSUMER_EVICT` | `1` | 队列满时驱逐慢消费者 |
| `DATABASE_QUERY_CACHE_SIZE` | `1200` | SQLAlchemy 已编译语句 LRU 大小 |

---

## 可观测性计数器（`ws_metrics.py`）

| 计数器 | 说明 |
|---------|-------------|
| `ws_watcherror_retry_total` | WATCH/MULTI/EXEC 重试（实时 spec 争用） |
| `ws_hexpire_downgrade_total` | HEXPIRE → EXPIRE 降级（Redis < 7.4） |
| `ws_redisjson_fallback_total` | RedisJSON 失败 → 回退到 WATCH 循环 |
| `ws_fanout_publish_success_total` | Redis pub/sub 发布成功 |
| `ws_fanout_publish_failure_total` | Redis pub/sub 发布失败 |
| `ws_idle_monitor_cycle_total` | 发现过期代码的空闲监控周期 |
| `ws_cleanup_partition_size_total` | 各次清理运行中清除的过期会话 |
| `ws_broadcast_latency_samples_total` | 广播延迟样本（`COLLAB_REDIS_TIMESERIES=1` 时为 T-Digest p50/p95/p99） |
| `ws_slow_consumer_total` | 慢消费者驱逐 |
| `ws_coalesce_hit_total` | 合并缓冲区合并的消息 |
| `ws_partial_jsonb_flush_total` | 部分 JSONB 刷写（仅已变更键） |
| `ws_full_jsonb_flush_total` | 完整 spec JSONB 刷写（结构性重写） |

当 `COLLAB_REDIS_TIMESERIES=1` 时，所有计数器也会转发到 Redis TimeSeries（`TS.ADD workshop:ts:{key} * delta`），以便跨 worker 聚合，无需按 worker 抓取。

---

## PostgreSQL 18 部署说明

```ini
# postgresql.conf recommended settings for MindGraph online collab
io_method = worker          # async worker I/O (default in PG18)
# io_method = io_uring      # on Linux 5.1+ with io_uring support

max_connections = 100       # pool budget fits this; managed clusters may raise it to 175
effective_cache_size = 12GB # 75% of RAM on a dedicated PG host
checkpoint_completion_target = 0.9
max_wal_size = 4GB
```

MindGraph 默认：4 个 uvicorn worker 与 4 个 Celery 子进程，各 10 条连接，加上管理员与超级用户预留，仍低于 `max_connections = 100`。托管集群设为 175 时还有额外余量。
