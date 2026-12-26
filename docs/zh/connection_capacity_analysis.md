# 连接容量

**中文** · [English](../connection_capacity_analysis.md)

HTTP 并发上限不是测得的请求速率。空闲的 SSE 或
WebSocket 连接会占用套接字和内存，但不应占用
PostgreSQL 事务。一个短请求可以按顺序使用多个连接池。

## PostgreSQL

对每一组进程，用其峰值进程数乘以同步与异步连接池大小
**以及**两个 overflow 上限之和。跨主机求和，
包括部署期间新旧 worker 同时存在的情况。加上维护余量、
其他数据库客户端，以及每台服务器一次的 `superuser_reserved_connections` 和
`reserved_connections`。把结果与 `max_connections` 比较。

使用[默认连接池设置](db-tuning.md)时，八个进程可以检出
80 个连接。十个维护连接和三个保留槽位使
预算达到 93。如果第二套相同部署共享该服务器，重叠期间需要
173 个槽位，而不是 93。启动检查无法发现
其他部署。

在增大连接池之前，检查检出等待、`pg_stat_activity` 事务
年龄和等待事件、查询计划，以及数据库 CPU 和 I/O。在流式传输、
等待外部服务或预热 Redis 之前归还连接。提高连接池
上限可能增加争用，并更快耗尽服务器。

## Redis

同步连接池默认为每个进程 `REDIS_MAX_CONNECTIONS=50`。异步
连接池默认为每个事件循环 `REDIS_ASYNC_MAX_CONNECTIONS=256`。这些是
上限，不是预先分配的连接。对照
`maxclients` 和操作系统文件描述符限制做预算时，还要计入单独的 Celery broker/result
客户端、监听器、阻塞消费者和监控。在代表性流量下检查已连接和被拒绝的
客户端、连接池等待、命令延迟、驱逐速率，以及最旧的待处理
流条目。

## 发布检查

在预发环境回放预期的 HTTP、SSE、WebSocket 和任务组合。包括
冷缓存、并发写入、worker 重启，以及 Redis
或 PostgreSQL 中断后的恢复。记录吞吐量、p95/p99 延迟、超时、连接池
占用、内存、打开文件数和积压消化时间。恢复后核对已提交数据
和用量合计。根据这些结果设定部署上限，
并为滚动重启预留余量。
