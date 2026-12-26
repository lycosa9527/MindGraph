# RLS 编码前检查清单（实现签核）

**中文** · [English](../db-rls-pre-coding-checklist.md)

已标记为代码库实现阶段完成。预发仍须运行 [db-rls-rollout.md](db-rls-rollout.md) 中的手动冒烟。

## A. 迁移与核心

- [x] `alembic/versions/rev_0042`–`0048`
- [x] `config/database.py` — 迁移 URL、监听器、种子、`get_async_db`
- [x] `alembic/env.py`、`env.example`、`models/domain/env_settings.py`
- [x] `utils/db/rls_context.py`、`utils/db/rls_admin_scope.py`、`utils/db/session_open.py`
- [x] `utils/auth/admin_scope.py` — `to_rls_session_vars()`
- [x] `routers/auth/dependencies.py`、`middleware.py`
- [x] `scripts/lint/lint_rls_session.py`

## K. PostgreSQL 18.3

- [x] `pg_dump` 在转储导入、管理导出和定时备份中保留策略
- [x] `docs/db-tuning.md`、`docs/db-rls-rollout.md`
- [x] `tests/db/test_rls_explain_hot_paths.py`

## C–E. 会话接线（应用代码）

- [x] AdminScope + `require_superadmin` 面板 RLS
- [x] 公开组织列表、仪表盘、MindBot 回调/用量、工作坊聊天
- [x] Celery 知识任务、认证 API 密钥路径
- [x] 直接会话已迁移到 `user_rls_session` / `actor_rls_session` / `system_rls_session`（见 lint）
- [x] HTTP 请求：认证中间件设置默认 `RlsContext` 上下文变量

## 脚本（仅 migrate 角色 — 无应用 RLS）

- [ ] 运维确认手动运行时，`scripts/db/` 下的脚本使用 `DATABASE_MIGRATION_URL`

## L. 预发冒烟

- [ ] 手动 — 见 [db-rls-rollout.md](db-rls-rollout.md) 中的表格
