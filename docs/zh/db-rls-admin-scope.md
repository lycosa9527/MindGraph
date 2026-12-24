# AdminScope 与 PostgreSQL RLS

**中文** · [English](../db-rls-admin-scope.md)

本文说明管理面板 **AdminScope** 如何映射到 Postgres 行级安全（RLS）会话变量、哪些路由使用哪些过滤器，以及如何验证行为。

迁移角色和运维命令另见 [`alembic/README.md`](../../alembic/README.md)。

## 1. 角色 × 路由矩阵

| 角色 | 全局选项卡（用户、组织、统计、计费） | 邀请选项卡 | 学校仪表盘 |
|------|---------------------------------------------|------------|------------------|
| **superadmin** | 完整读写；RLS `panel_global_read=1` | 完整 | 完整 |
| **platform_bd** | 全局只读；RLS `panel_global_read=1` | 受邀组织 + 旧的 NULL `invited_by_user_id` | 只读（数据中心） |
| **expert** | 组织选项卡：仅受邀组织（无旧数据）；其他全局选项卡拒绝（403） | 仅受邀组织（无旧数据） | 拒绝 |
| **school_admin** | 拒绝（403） | 拒绝 | 仅本组织；RLS `readable_org_ids=<org>` |

**过滤器辅助函数（应用层）：**

| 辅助函数 | 用于 | 效果 |
|--------|---------|--------|
| `true()` / 无过滤器 | 超级管理员全局列表 | 全部行（RLS 仍生效） |
| `panel_org_table_filter` | `GET /admin/organizations` | 全局上限 → 全部组织；专家 → 仅受邀 |
| `invite_org_filter` | `GET /admin/invites/organizations` | BD：受邀 + 旧数据；专家：仅受邀 |
| `org_filter` | 带组织范围的 token 统计 | 受邀组织角色的组织 ID 子查询 |
| IDOR 守卫 | 详情/变更路由 | `assert_panel_org_readable`、`assert_resource_org_in_scope` |

## 2. GUC 映射（AdminScope → `app.*`）

由 [`admin_scope_to_session_vars()`](../../utils/db/rls_admin_scope.py) 构建，并通过 [`RlsContext`](../../utils/db/rls_context.py) 应用。

| AdminScope 条件 | `app.rls_mode` | 关键 GUC | SQL 消费方 |
|---------------------|----------------|----------|---------------|
| Superadmin | `panel` | `panel_global_read=1`、`user_id`、`role` | `rls_panel_global_read()`、`rls_org_visible()` |
| `scope.global`（platform_bd） | `panel` | `panel_global_read=1` | 全局管理读取短路为 true |
| `scope.org`（school_admin） | `panel` | `readable_org_ids`、`organization_id` | `rls_org_id_in_readable_list()`、`rls_user_visible()` |
| 专家 / 仅受邀 | `panel` | `readable_org_ids`、`role=expert` | 仅 `rls_org_id_in_readable_list()`；`rls_org_visible()` 没有旧组织分支（rev 0169） |
| `require_admin` 路由 | `panel_superadmin` | `panel_global_read=1` | 与全局面板相同的有效访问 |
| 普通 API 用户 | `authenticated` | `user_id`、`organization_id` | 同组织与所有者检查 |
| 匿名 | `deny` | `rls_mode=deny` | 全部拒绝 |

**顺序说明：** `CAP_SCOPE_GLOBAL` 在受邀组织映射之前求值，因此 platform_bd 得到 `panel_global_read`，而不仅是 `readable_org_ids`。

## 3. 平台 BD 双重范围

- **全局选项卡：** `scope.global` → RLS `panel_global_read=1`；应用列表不按受邀组织限制。
- **邀请选项卡：** `invite_org_filter` 使用 `panel_readable_org_condition`（BD：受邀组织 + 旧 NULL；专家：仅受邀）。

## 4. 会话生命周期

1. **认证中间件**把上下文变量设为已认证用户或默认拒绝。
2. **`resolve_admin_scope_rls`**（`get_admin_scope` 的依赖）构建 AdminScope，并在请求数据库会话打开**之前**钉住面板 `request.state.rls_context`。`require_superadmin` 以同样方式使用 `bind_panel_superadmin_rls`。
3. **`get_async_db`** 读取 `request.state.rls_context`，设置上下文变量，并把同一个 `RlsContext` 钉在 `session.info["rls_context"]` 上。
4. 每个事务上的 **`after_begin`** 对所有 GUC 运行 `set_config`（事务本地），优先使用 `session.info` 而不是 ContextVar（可在 BaseHTTPMiddleware / 嵌套 `rls_*_session` 重置 ContextVar 后存活）。
5. **`commit` 之后：** 新事务从 `session.info`（以及仍设置时的 ContextVar）重新应用 GUC — 管理变更必须保持在面板模式。
6. **专家创建组织**还需要 Alembic **`0072`**（`rls_panel_org_invited_by_actor`），以便在 `invited_by_user_id = app.user_id` 时 `INSERT` 的 WITH CHECK 通过。创建处理函数会在 INSERT 之前立即重新应用面板 SET LOCAL。

## 5. 用户所有表策略（rev 0051+）

`rls_diagram_visible(owner_user_id)`：

- 所有者始终可见；`panel_global_read` → 全部行。
- 没有全局读取的面板模式 → 通过 `rls_lookup_user_organization_id` 按组织限定（rev 0052，`SECURITY DEFINER`）。
- 已认证 → 仅所有者（rev 0169；在此之前，同校任何人可见）。

适用于图示、知识空间、设备，以及引用 `rls_diagram_visible` 的子策略。

`diagrams` 使用拆分策略（rev 0169，[`split_policies.py`](../../utils/db_rls/split_policies.py)）。读取还允许 `diagram_shares` 被授权人（`rls_diagram_shared_with_current_user`）以及查看者可加入的非私有工作坊（`rls_diagram_workshop_visible`）。插入、更新和删除仍走 `rls_diagram_visible`，因此分享或工作坊从不授予写权限。

## 5a. 平台管理员行（rev 0169）

`rls_platform_admin_only()` 对系统模式、`panel_superadmin`，以及带 `panel_global_read` 的面板会话为 true。学校管理员和专家无法通过。它保护：

- `organization_oauth_configs`（钉钉登录密钥）、`feature_access_org_grants`、智绘和分享授权表、`teacher_usage_config` 写入，以及 `library_*` 文档。
- `mindbot_config` 的管理分支、没有学生的设备，以及教职工对弹幕和已关闭通知的编辑。

教师行仅所有者可见：`token_usage`（学校合计需要面板或 MindBot 服务会话）、星标和主题偏好，以及 `direct_messages` 加私信附件（仅发送方或接收方）。

当已授权请求必须从已认证会话触及这些行之一时，使用 [`rls_context.py`](../../utils/db/rls_context.py) 中的 `scoped_rls_context(session, ctx)`。它在代码块期间把会话切换到 `ctx`，之后恢复调用方上下文。当前用途包括图库浏览和评论计数、弹幕审核路由、用户外键清理、embedding 缓存写入、OAuth 绑定配置读取，以及 MindBot 端点查找。

## 6. 验证清单

**单元测试（无数据库）：**

```bash
pytest tests/auth/test_admin_scope.py tests/auth/test_expert_invite_scope.py -q
```

**集成测试（Postgres + `mindgraph_app`，迁移到 0053）：**

```bash
set RUN_RLS_DB_TESTS=1
pytest tests/db/test_rls_panel_orgs.py tests/db/test_rls_panel_diagram_scope.py tests/auth/test_rls_context_post_commit.py -q
pytest tests/db/test_rls_explain_hot_paths.py -q
```

**手动冒烟：**

- 以 **platform_bd** 登录 → 数据中心用户/组织计数与超级管理员一致（只读）。
- 以 **expert** 登录 → **组织管理** 只列出已创建的组织；创建学校可用；全局统计 403。
- **专家创建组织** → 提交后刷新成功（面板 GUC 持续存在）。

## 7. 性能

| 成本 | 何时 | 说明 |
|------|------|-------|
| AdminScope 构建 | 面板请求 | 可忽略（内存中） |
| `load_expert_invited_org_ids` | 专家/BD 面板依赖 | +1 次索引查询（`ix_organizations_invited_by_user_id`） |
| 每个 GUC 的 `set_config` | 每个事务 | 约 4–8 次往返；最大可避免开销 |
| RLS 谓词 | 所有受保护查询 | 由 rev 0048 索引缓解 |
| 0051 图示范围 | 用户所有表上的限定面板 | 通过 SECURITY DEFINER 做组织查找；全局面板不变 |

## 8. 优化待办（延后）

| ID | 项目 | 状态 |
|----|------|--------|
| Q1 | 在 `get_async_db` 之前设置面板 RLS（`resolve_admin_scope_rls`） | 完成 |
| Q2 | 批量 GUC 设置（`rls_apply_context`） | 延后 |
| Q3 | 全局面板依赖上惰性加载受邀组织 | 延后 |
| M1 | 统一 `panel` / `panel_superadmin` 模式 | 延后 |
| M2 | 显式 `invite_tab_filter` 与 `global_panel_filter` | 已在 `invite_org_filter` 中部分处理 |
| M3 | 0051 之后精简冗余应用过滤器 | 延后 |
| M4 | `readable_org_ids` 作为 `int[]` GUC | 延后 |
| L1 | 受邀组织 ID 的 Redis 缓存 | 延后 |

仅在测得的延迟证明有必要时才实现阶段 D 项目。
