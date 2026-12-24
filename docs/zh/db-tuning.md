# 数据库调优（PostgreSQL 18.3）

**中文** · [English](../db-tuning.md)

## 连接池

默认值位于 `config/db_pool_budget.py`。四个 uvicorn worker 和四个 Celery 子进程，每个带 6+2 的异步池和 1+1 的同步池，再加上 10 个管理会话和 3 个超级用户槽位，需要 93 个连接。这能放入 PostgreSQL 默认的 `max_connections` 100。`init_db` 读取实时连接上限和两项 PostgreSQL 保留值，如果检查失败或连接池放不下则停止启动。环境变量覆盖：`DATABASE_ASYNC_POOL_SIZE`、`DATABASE_ASYNC_MAX_OVERFLOW`、`DATABASE_SYNC_POOL_SIZE`、`DATABASE_SYNC_MAX_OVERFLOW`（`DATABASE_POOL_SIZE` / `DATABASE_MAX_OVERFLOW` 仍会设置异步池）。连接池大小和 `DATABASE_POOL_TIMEOUT` 必须为正。overflow 为零有效；负 overflow 无效。

启动计算覆盖一种启动器拓扑。副本、滚动更新重叠、其他应用和维护连接需要另行加上。见[连接容量](connection_capacity_analysis.md)。

## 从 Redis API 密钥计数器切换

1. 暂停 API 密钥流量，让旧的 flush worker 继续运行，并等待
   其最后一批提交。用完整游标扫描确认没有残留的 `apikey:usage:*` 增量，
   并把 PostgreSQL 计数与请求日志对账。
   优雅停止旧 worker。不要清空 Redis：会话和待处理的
   token 用量事件与它共用。如果旧 worker 失败或键已过期，
   在恢复流量之前先对账受影响的计数。
2. 运行一次[迁移作业](../../alembic/README.md)，使用直连或会话池化
   连接到运行时数据库，然后一起部署新 worker。
   不要混用计数协议。旧的 API 密钥缓存条目会自行过期。
3. 每个被接受的 API 密钥请求现在使用一次带守卫的 PostgreSQL
   `UPDATE ... RETURNING` 并提交。数据库中断会阻止准入。
   对一个高使用密钥和许多密钥都做负载测试；监控行锁等待、
   提交延迟和连接检出时间。回退到旧版本之前，再次静默流量，并让任何旧的缓存密钥记录过期。

## 共享缓存与用量流

用户、组织和图示记录是 PostgreSQL 数据。Redis 填充是
尽力而为。失效期间 Redis 中断可能留下旧缓存条目
直到过期；恢复后对账受影响的 ID。永远不要把缓存
写入当作 SQL 事务已提交的证明。多键脚本
针对单个 Redis 主节点，而不是任意分片的 Redis Cluster 键。
见 Redis 关于[租约寿命](https://redis.io/docs/latest/develop/clients/patterns/distributed-locks/#correct-implementation-with-a-single-instance)
和[原子脚本与流水线](https://redis.io/docs/latest/develop/using-commands/pipelining/#pipelining-vs-scripting)的说明。

用量事件与可丢弃缓存不同。监控最旧的
待处理事件、消费者滞后、被拒绝的行和内存回退丢弃。
进程内回退无法在进程崩溃后存活。对照可容忍的丢失
窗口验证 Redis 持久化、驱逐策略和恢复时间，
并测试 PostgreSQL 提交之后、确认之前的重放。

## 工作坊与任务 worker 切换

暂停工作坊写入，让旧 worker 完成最后一次保存。关闭它们之前检查
失败的保存，并对账未完成的编辑。在最后一个旧操作预留之后至少等待
120 秒，再在新 worker 上接受编辑。一起部署工作坊 worker：它们共享
Redis Function 库，旧的变更协议不检查
关闭租约。所有 worker 保持相同的 `COLLAB_REDIS_HASH_TAGS` 设置。

实时工作坊编辑需要 RedisJSON。把持久化键排除在驱逐之外，
并为访问截止之后 13 小时的保留做预算，覆盖
两个六小时清理间隔。对失败保存、缺失绑定和
错过的清理周期告警。Redis 编辑 ACK 不是 PostgreSQL 提交。上线前用
未保存编辑测试故障转移。当本地
Redis 包包含 `/usr/lib/redis/modules/rejson.so` 时，`tests/test_workshop_persistence_order.py`
和 `tests/db/test_fresh_migrations.py` 会实际跑 RedisJSON。

暂停发布者，并用上一版本的 Celery worker 排空 `knowledge_space.update_document`、
`knowledge_space.batch_process_documents` 以及两参数的
`knowledge_space.process_document` 消息，包括已调度的重试。
不要混用 worker 版本。崩溃后，把排队中的文档、课堂和
导出记录与 broker 和 worker 状态对账。数据库提交
和 broker 发布是分开的操作；不要盲目重放
worker 可能已经持有的任务。

## 个人知识库发布

旧的 `POST /api/knowledge-space/documents/upload` 和 `batch-upload`
路由返回 410。把每个源发送到
`POST /api/knowledge-space/packages/{package_id}/documents/upload`，然后
`POST /api/knowledge-space/packages/{package_id}/documents/start-processing`。
旧的无文件夹文件仍可列出和删除。切换前清点它们；保留原始字节，如有需要再导入到明确的文件夹。
不会自动分配文件夹或删除数据。

文档任务的第三个参数是 PostgreSQL 队列认领。Worker
在启动和重试时轮换 `processing_task_id`。运行中的尝试每分钟续期
`updated_at`。五分钟扫描会把空闲
15 分钟的认领标为失败，包括未被消费的提交。在该阈值之前对队列年龄告警。
通过文件夹端点重试失败文件；较旧的
投递无法认领替换项。先前已发布的修订
仍可检索。交接的 `done` 表示入库已提交，而不是
后台索引已完成。

排空旧发布者，并一起部署 API 读取端和 Celery worker。
新读取端支持旧 TOC，但旧读取端无法解析带修订的
清单。确认 VibeFlow 监视包含 `vibeflow/source/` 下嵌套的 `_revisions/` 对象，
并且 OSS 允许访问部署前缀下的 `knowledge/revisions/`。
在启用写入之前，先在预发环境测试替换和向量检索。PostgreSQL `doc_metadata.vibeflow_revision`
选择当前清单；发布新修订之后不要回滚到旧读取端。不需要 schema 变更。

提交响应丢失时，worker 会保留两个修订和本地
文件。垃圾回收之前检查 PostgreSQL 指针和活动任务。
不完整的上传不能作为已发布文档的有效替换。

## 文档摘要切换

排空进行中的抽取，并一起替换所有 API worker。旧 worker 仍可能
提供仅有包的文本，或把存储中断误判为抽取缺失。
新 worker 按包和不可变对象 ID 读取文本；让
旧键过期。不需要清空 Redis 或回填 PostgreSQL。

运行中的文件抽取每分钟续期 `updated_at`。15 分钟
无活动后，新的入库可以收回预留；五分钟
扫描也会把被遗弃的抽取标为失败。用户必须重试中断的
上传。最后一次成功抽取在被替换之前仍然可用。

存储读取失败返回 503。重试前检查存储桶配置和存储
可用性。确认缺失的抽取仅在匹配的数据库引用被移除之后才返回 409。提交后的文件和对象清理
是尽力而为：worker 崩溃或出现清理警告后，
在删除孤儿之前，把受影响的对象 ID 与活动引用和待处理任务比较。共享 COS 存储桶可能包含其他部署。

## RLS 热路径

启用 RLS 之后，使用 `tests/db/test_rls_explain_hot_paths.py`（以 `mindgraph_app` 身份）确保 `user_id` 和 `organization_id` 上走索引路径。

在以下路径上，比较应用 p95 延迟以及 `pg_stat_statements` 的调用次数和平均执行时间（前后对比）：

- `/api/diagrams` 列表
- 管理端 token 用量统计
- 知识文档列表

## PG 18 异步 I/O（上线后可选）

在 `postgresql.conf` 中（先在预发）：

- `io_method = 'io_uring'`（如果 io_uring 不可用则用 `'worker'`）
- 按工作负载调优 `io_combine_limit`

需要重启；按环境记录变更。
