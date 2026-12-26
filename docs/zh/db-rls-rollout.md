# PostgreSQL RLS 上线

**中文** · [English](../db-rls-rollout.md)

## 代码布局

| 路径 | 用途 |
|------|---------|
| `alembic/migration_support.py` | 在 `sys.modules` 上注册 `rls_functions_sql` / `rls_policy_builder` |
| `utils/db/alembic_migration.py` | 应用、测试和 `alembic/env.py` 的导入面 |
| `scripts/db/migration_urls.py` | 为 `run_migrations.py` 自动解析 `DATABASE_MIGRATION_URL` |

## 角色

| 角色 | 环境变量 | 用途 |
|------|-----|---------|
| `mindgraph_app` | `DATABASE_URL` | FastAPI/Celery 运行时；**没有** `BYPASSRLS` |
| `mindgraph_migrate` | `DATABASE_MIGRATION_URL` | Alembic、组织种子、管理合并；**BYPASSRLS** |

## 阶段 0（对现有数据库安全）

1. 部署带有 `utils/db/rls_context.py` 和中间件上下文接线的应用。
2. 在预发证明 RLS 之前，保持 `DATABASE_URL` 指向旧的 `mindgraph_user`。
3. RLS 禁用期间，`SET LOCAL app.*` 无害。

## 阶段 1（预发）

1. `python scripts/db/run_migrations.py` — 如需要则启动本地 Postgres，即使 `.env` 已有 `DATABASE_URL=mindgraph_app` 也会自动设置 `DATABASE_MIGRATION_URL`（`mindgraph_migrate` / `mindgraph_user`），运行 `alembic upgrade head` 直到 0049，验证 RLS，并可选择修补 `.env`。
   - **选项 3** — 检查 Alembic 修订 + RLS 状态，缺失时引导角色，修补 `.env`，可选 Redis `FLUSHDB`
   - 快捷方式：`PYTHONPATH=. python scripts/db/check_migration_status.py`（与选项 3 相同）
   - CLI 退出后，子进程 Postgres **保持运行**（默认）。设置 `MINDGRAPH_STOP_POSTGRES_ON_EXIT=1` 可在退出时停止它。
2. 确认 `.env`：`DATABASE_URL` → `mindgraph_app`，`DATABASE_MIGRATION_URL` → `mindgraph_migrate`（脚本可在提示时写入这些值）。
3. 把应用指向 `mindgraph_app` 并重启。
4. 运行 `tests/db/test_rls_*.py` 和手动冒烟（见计划 §L）。
5. 清空一次 Redis 中的图示/用户/组织缓存。

## 阶段 2（生产）

1. 维护窗口可选；把 `DATABASE_URL` 切换到 `mindgraph_app`。
2. 先在预发启用 `RLS_CONTEXT_STRICT=1`；修复任何缺失上下文的 ERROR 日志。
3. 监控 5xx、空列表、Celery 知识队列、MindBot 回调。

## 回滚

1. 回退应用部署。
2. 以 migrate 角色执行 `alembic downgrade 0041`（删除策略）。
3. 如需要，恢复先前的 `DATABASE_URL`。
4. 清空 Redis 缓存。

## 转储 / 恢复（PG 18.3）

- `pg_dump` 包含 `ENABLE ROW LEVEL SECURITY` 和 `CREATE POLICY`。
- 以 `mindgraph_migrate` 恢复，然后 `alembic upgrade head`。当转储仍停在 `0166` 时，修订 `0167` 会安装当前目录。在 `0167` 或之后取得的转储已经包含策略。
- 修订 `0169` 会再次安装辅助函数和整个目录，并采用收紧后的范围（仅所有者可见的图示、仅私信双方、仅平台管理员可见的密钥；见 [`db-rls-admin-scope.md`](db-rls-admin-scope.md) §5a）。其 downgrade 是空操作；要回退请恢复备份。
- 管理端 PG 合并（`services/admin/pg_merge_service.py`、`services/admin/pg_merge_staging.py`）使用 `pg_restore --no-policies` 恢复到临时 schema，并通过 `mindgraph_migrate`（BYPASSRLS）写入线上；那里永远不要依赖转储中的策略或扩展。

## 预发冒烟（手动，生产之前）

| 检查 | 期望 |
|-------|----------|
| 教师登录 + 图示列表/创建 | 图库非空 |
| 知识上传 + Celery | 任务完成 |
| 工作坊频道 + 消息 | 组织 + 公告频道 |
| 学校管理员用户选项卡 | 仅本组织 |
| 专家邀请 | 仅受邀组织 |
| 超级管理员组织统计 | 带 `organization_id` 参数 |
| `GET /organizations` | 注册下拉列表 |
| 管理端全国数据中心 | 超级管理员可加载地图 |
| MindBot 回调 URL | 200 + 用量记录 |
| 在线协作加入 | 参与者看到共享图示 |
| ESP32 设备注册 + 状态轮询 | 注册成功；状态返回手表记录 |
| 智答设备管理列表 | 超级管理员看到全部设备 |

## Lint

```bash
python scripts/lint/lint_rls_session.py
```

标记在 `user_rls_session` / `actor_rls_session` / `system_rls_session` 辅助函数之外裸用的 `AsyncSessionLocal()`。
