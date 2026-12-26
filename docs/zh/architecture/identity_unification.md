# 身份统一（MindGraph ↔ Dify ↔ 钉钉）

**中文** · [English](../../architecture/identity_unification.md)

MindGraph 如何在网页 MindMate、Chrome 扩展、钉钉 MindBot 以及图示资料库保存之间跟踪同一位教师。

## 规范身份

| 层 | 标识符 | 用途 |
|-------|------------|---------|
| **MindGraph 账号** | `users.id`（整数主键） | 图示所有权、鉴权、管理分析 |
| **网页 MindMate（Dify）** | `{prefix}_mg_user_{pk}`、旧版 `mg_user_{pk}`，或 `users.phone` 中的八一 UUID | 浏览器/PWA/扩展聊天的 Dify API `user` |
| **钉钉 MindBot（Dify）** | `mindbot_{org_id}_{dingtalk_staff_id}` | 每名已绑定员工的 Dify API `user`；群聊按成员限定范围 |
| **跨组织钉钉群** | `mindbot_{org_id}_unknown` | LWCP / 跨组织群线程的共享 Dify 用户 |

OAuth 扫码登录（微信/钉钉）与 **MindBot 账号绑定** 是分开的流程。教师登录并绑定后，两者都解析到同一个 `users.id`。

`MINDMATE_DIFY_USER_PREFIX` 为必填（小写字母、数字和单个下划线，1–32）。新聊天使用 `{prefix}_mg_user_{pk}`。在八一安装上，不是厂商 UUID 的账号使用 `bayi_mg_user_{pk}`，因此共享前缀 `prod` 的学校服务器不会在生产上按该 id 计费。历史列表仍会查询 `mg_user_{pk}`，并在八一上查询先前的 `{prefix}_mg_user_{pk}` 线程。每位开发者设置自己的 `dev_<name>`（`dev_roy`、`dev_alice`），不要复制别人的。学校安装使用稳定名称如 `bayi`，而不是 `dev_` 名称。在该值下已有聊天后，不要再改。八一厂商 UUID 不加前缀。资料库保存接受 `mg_user_{pk}` 以及本安装的带前缀形式，并拒绝另一安装的前缀。

当 `/api/generate_dingtalk` 无法解析该键时，HTTP 正文携带资料库回传：Dify 用户键、键以 `mg_user_<id>` 结尾时的数字账号 id，以及图示 spec。拥有该人的服务器上的网页 MindMate、研讨和 MindBot 会在展示前移除该块，并在那里保存图示。携带的账号 id 仅对该账号保存。研讨房间 id 或 MindBot 员工 id 没有账号编号，因此当前轮到的人拥有该图示。不需要额外的 Dify 工作流变量。HTTP 节点已经从 `{{sys.user_id}}` 发送 `dify_user_id`。

## 绑定表

`dingtalk_staff_links`：每个组织一个 MindGraph 用户 ↔ 一名钉钉 `senderStaffId`。

- 在网页签发绑定/解绑码；MindBot 通过 [`dingtalk_bind_service.py`](../../../services/auth/dingtalk_bind_service.py) 认领。
- 绑定成功后，会为该员工回填历史 `mindbot_usage_events.linked_user_id` 行。

## 统一对话列表

[`unified_conversations.py`](../../../services/dify/unified_conversations.py) 合并：

- 网页 MindMate 线程（`channel: web`）
- 已绑定的 MindBot 线程（`channel: mindbot`），包括重新绑定后的历史员工 ID
- 仅当当前 Dify 应用仍列出跨组织群线程时才包含它们。导出仍会加入实时收件箱未列出的仅用量线程。

每一列表行携带 `dify_user`、`server` 和 `mindbot_config_id`，用于消息/删除/重命名路由。

按用户收件箱 **不包含** 未绑定的 MindBot 员工（有意如此）。组织导出/管理视图使用 `include_unbound=True`。

## 生成会话登记表

当 MindMate 或 MindBot 打开 Dify 聊天时，MindGraph 在 Redis 中记录（约 `GEN_SESSION_TTL_SECONDS`，默认 600）：

- `conversation_id` → `{ user_id, dify_user_id, channel, organization_id }`
- `dify_user_id` → 相同载荷

`/api/generate_dingtalk`（Dify HTTP 工具，无浏览器 Cookie）通过以下方式解析资料库保存：

1. JWT / API token（直接调用方）
2. 头 `X-MG-Dify-User`，然后正文 `dify_user_id` / `mg_dify_user`（`mindbot_*` 的钉钉绑定）
3. 按 `conversation_id` / `mg_conversation_id` / Dify 键查找会话登记表
4. 单独的近期 MindBot 会话回退（仅 MindBot）

见 [`docs/ops/dify_generate_dingtalk_header.md`](../../ops/dify_generate_dingtalk_header.md)。

## 图示来源

`diagrams` 可选列（旧行可为空）：

- `source_channel` — 例如 `mindgraph`、`mindmate`、`dingtalk`、`chrome_extension`
- `conversation_id` — 从聊天工具流保存时的 Dify 对话
- `dify_user_key` — 保存时的 Dify `user` 字符串

权威所有者仍是 `diagrams.user_id`。

## 置顶对话

`pinned_conversations` 存储可选路由元数据（`dify_user`、`channel`、`server`、`mindbot_config_id`），以便置顶的 MindBot 线程在滚出合并列表页后仍可打开。

## Chrome 扩展

通过 Bearer 鉴权使用相同的 `mg_user_{pk}`。从 `GET /api/dify/conversations` 获取统一历史，并用 Dify 路由查询参数加载消息。使用该行的 `dify_user` 继续所选 MindBot 线程的流式传输。

## API 客户端来源（`X-MG-Client`）

mgat_ 客户端发送 `X-MG-Client`（`chrome-extension`、`edge-extension`、`openclaw`、`workbuddy`、`file-reader`）。服务器净化该标签，将其绑定到 `request.state.mg_client`，发出 `[TokenAudit]` 行，并在 Redis 活动会话 / 历史中记录 `client_source`（管理实时）。浏览器 JWT 会话绑定为 `web`。见 [`utils/auth/mg_client.py`](../../../utils/auth/mg_client.py)。

## 相关文档

- [钉钉账号绑定](dingtalk_account_binding.md)
- [MindBot 工具入口](mindbot_tool_ingress.md)
- [generate_dingtalk 运维](../../ops/dify_generate_dingtalk_header.md)
