# MindMate 研讨

**中文** · [English](../../architecture/mindmate_seminar.md)

面向教师的共享 MindMate AI 聊天室：一个房间、一场 Dify 对话，所有参与者看到相同的用户消息和流式助手回复。

## 概述

| 层 | 位置 |
|-------|----------|
| REST | `/api/mindmate/seminar/*` — [`routers/api/mindmate_seminar_routes.py`](../../../routers/api/mindmate_seminar_routes.py) |
| WebSocket | `/api/ws/mindmate-seminar/{code}` — [`routers/api/mindmate_seminar_ws.py`](../../../routers/api/mindmate_seminar_ws.py) |
| 服务 | [`services/features/mindmate_seminar/`](../../../services/features/mindmate_seminar/) |
| 数据库 | `mindmate_seminar_sessions`、`mindmate_seminar_messages`（Alembic `rev_0076`）、`mindmate_seminar_members`（`rev_0146`） |
| 前端房间 | `/mindmate/seminar?code=` — `MindmateSeminarPage.vue`、`useMindmateSeminar.ts` |
| 入口 UI | `/mindmate` 工具栏上的 `MindmateSeminarPanel.vue` |
| 侧栏 | `SidebarRecentHistory.vue` 从 `GET /my/library` 列出进行中和已保存的研讨 |

## 可用性

MindMate 研讨和 MindGraph 在线协作是常规服务。它们不在 `FEATURE_*` 开关或学校档位功能之后。学校版本仍按成员席位和图示存储区分。

## 可见性（对齐画布协作）

| 模式 | 发现 | 加入 |
|------|----------|------|
| `organization` | 通过 `GET /organization/sessions` 浏览同组织（分享到研讨）。已关闭的房间只对主持人和已接受邀请的人列出 | 房间开放时：同组织，或 expert/superadmin/school_admin 跨组织。主持人指定成员之后，仅这些教师。用进行中的邀请码 `POST /join` 会登记一个新的已接受席位 |
| `network` | 不列出 | 手机/组织多选邀请需要对方同意。用进行中的邀请码 `POST /join` 会登记一个新的已接受席位。待处理的手机/组织邀请仍需同意。历史记录和套接字不会增加席位 |

## 会话生命周期

Redis 键位于 `mindmate_seminar:*`；扇出房间前缀为 `mms:{CODE}`。

- **主持人房间：** 开始另一场研讨不会停止该主持人已经保持打开的房间。重新打开一场已保存的研讨会停止该主持人的其他进行中房间。一所学校可以同时保持 50 场进行中的学校研讨（`MINDMATE_COLLAB_MAX_ORG_CONCURRENT_SESSIONS`）。学校管理员和超级管理员可以在学校仪表盘列出并结束该校进行中的研讨。
- **空闲监视：** [`idle_monitor.py`](../../../services/features/mindmate_seminar/idle_monitor.py) 丢弃孤立的 Redis 分数。静默、空名单、房间时长以及 1 小时/10 小时预设都不会结束房间。由领导者结束。进程生命周期在关闭时取消监视任务。
- **所有者停止：** `POST /stop` → **4011**。
- **消息：** `POST /{session_id}/messages` 保存一行。`GET /{session_id}/messages` 分页读取。套接字推送已保存的行、AI token，以及谁在线。
- **恢复令牌：** `joined` 帧中的 `{u,c,s}`；子协议 `mg-resume.{token}`。
- **Dify 流锁：** 每个房间一次 AI 回复；第二条 MindMate 行在 POST 上返回 `mindmate_responding`。
- **Dify 中止信号：** 通过 Redis `dify_abort:{CODE}` 做跨 worker 的协作中止；每个流块都会检查；锁只在流的 `finally` 中释放。
- **消息保留：** 已结束的会话和消息无限期保留（历史 API 有门禁；进行中的房间仅在 `ended_at IS NULL` 时有效）。
- **研讨历史：** 结束房间时，在与 `ended_at` 同一笔写入中盖上 `library_saved_at`（主持人停止，或主持人重新打开另一场已保存研讨时的替换）。所有加入过的人（`mindmate_seminar_members` 行，在套接字连接时以及主持人开始房间时写入）都能在最近历史和 我的作品库 中看到该研讨。主持人可以把已结束的研讨从 我的作品库 移出（`DELETE /mindmate/seminar/{session_id}/library`），记录仍留在最近历史，之后可以再存回。置顶、重命名和删除仍归主持人。所有者可以继续同一房间（`POST /reopen`），移出作品库之后也可以：`ended_at` 被清除，邀请码和记录保留，Redis 再次发布。加入者在该房间再次进行中之前只能看到只读记录。进行中的房间会留在作品库，直到结束。最近历史在作品库变更事件以及标签页变为可见时重新加载。
- **Redis 重启与发布：** 进行中的行、名单、记录和 Dify 对话 id 留在 Postgres。持久变更先在那里提交，再复制到现有 Redis 哈希（标题、Dify 对话 id、最新消息 id）。该复制不会创建缺失的哈希；下一次套接字连接会重新发布完整行。打开的套接字和进行中的回复随进程一起断开。在线状态和恢复令牌随 Redis 一起丢失。
- **文件与 COS：** 共享文件、聊天芯片和产物是 Postgres 行加上 COS 字节（`COS_SEMINAR_PREFIX`）。新上传先写入 COS，再保存行。每小时一轮，以及 Redis 被清空后的重新发布，会上传仍只在磁盘上的副本，包括已结束的房间。Office 预览与该键一起留在 COS。缺失预览用 HEAD 检查。LibreOffice 拒绝的文件会在本地记下，并以文本提供，直到字节变化、存入预览 PDF，或磁盘清理丢掉该记录。画布预览 PNG 使用长期有效的临时图片 URL，在 COS 持有它们之前不会在本地删除。
- **Redis 拆除：** `touch_activity` 不会重建已被清除的房间哈希。空闲监视丢弃会话哈希已经不存在的分数。连接和发送会重新发布进行中的行。

与画布协作的运维对齐：Redis/注册表/空闲模式见 [`docs/operations/online-collab-runbook.md`](../../operations/online-collab-runbook.md)（MindMate 使用单独的键前缀，并且不包含图示 live-spec 合并）。

## 安全与标识符

| 标识符 | 范围 | 客户端可见？ | 说明 |
|------------|-------|-----------------|-------|
| `session_id`（UUID） | 一个协作房间 | 是 — 加入/浏览/历史 | 不可猜测；访问前做路由级可见性检查 |
| `code`（XXX-XXX） | 一个进行中的房间 | 是 — 邀请链接、WS 路径 | 指向一个进行中的房间。`POST /join` 登记尚未处于待处理状态的邀请码持有者；待处理的手机/组织邀请仍需接受 |
| `dify_conversation_id` | 每个房间一条共享 AI 线程 | **否** — 仅服务器内部 | 存为 `s{server}:{difyId}`，使 主服务器 和 备用服务器 保持区分。Dify 用户：`{MINDMATE_DIFY_USER_PREFIX}_mindmate_seminar_{orgId}_{sessionId}` |
| `resume_token` | 一次重连 | 是 — `joined` 帧 | 绑定到 `{user, code, session}`；Redis 一次性消费 |

**组织加入对齐（画布协作）：** 当主持人没有 `organization_id` 时，任何已认证的组织成员都可以加入 `organization` 可见的房间（[`online_collab_visibility_helpers.py`](../../../services/online_collab/lifecycle/online_collab_visibility_helpers.py)）。

**网络房间：** 仅邀请。主持人通过学校名单加人（平台档角色可以筛选其他组织），或分享邀请码/链接。组织选择在对方同意之前保持待处理。用进行中的邀请码 `POST /join` 会登记一个新的已接受席位。待处理邀请仍需同意。打开套接字不会登记席位。

**跨组织选择器：** `GET /api/mindmate/invite-organizations` 以及 `/api/mindmate/org-members` 上的 `org_id` 供 superadmin / platform_bd / expert 使用。

**访问层：** 可见性规则 → 每条路由的授权 → 用户范围读取上的 PostgreSQL RLS。


## WebSocket 帧

加入在 WebSocket 连接时**隐式**完成（在鉴权和可见性检查之后）。服务器没有处理客户端 `join` 帧的处理器。

客户端 → 服务器：`ping`、`socket_ping`、`read`。聊天行是 `POST /api/mindmate/seminar/{session_id}/messages`，不是套接字帧。

服务器 → 客户端：`joined`、`snapshot`、`user_message`、`ai_message_chunk`、`ai_message_end`、`seminar_minutes`、`session_closing`，以及在线状态/错误帧。

**关闭投递：** 当领导者、单一主持人，或学校管理员结束房间时，服务器先以 JSON 发送 `session_closing`，然后以 **4011** 强制关闭所有套接字。**4010** 是其他系统停止的关闭码。空闲监视不会发出它。`room_idle_shutdown` / `session_ended_shutdown` 帧类型是内部扇出信号，不会作为 JSON 投递给客户端。

**参与者登记：** REST `POST /join` 只校验权限；Redis 参与者计数在 WebSocket 连接时增加（`ws_managed_session` 内的 `add_participant`）。

**重复标签页：** 同一用户的第二次连接会以 **4003** 关闭先前的套接字；当更新的句柄仍活动时，被取代的断开清理会跳过参与者移除（[`ws_disconnect_cleanup.py`](../../../services/features/mindmate_seminar/ws_disconnect_cleanup.py)）。

## 协作房间中的社交层

- **组织联系人：** 共享的 `frontend/src/composables/social/` 模块 — `OrgContactsPanel`，`source="mindmate-seminar"`（协作 API + 通知 WS 在线状态；名单不需要 `FEATURE_WORKSHOP_CHAT`）。在线和离线使用与工作坊聊天相同的 Redis `po` 扇出，投递到 `/api/ws/mindmate-notify`。
- **工作坊对齐：** 同一面板/composables，`source="workshop"`（工作坊 store + 聊天 WS 在线状态）。
- **未来 IM 小组件：** 在任意页面挂载 `OrgContactsPanel` 或调用 `useOrgRosterPanel()`。
- **私信：** `MindmateDmDrawer` 通过 `/api/workshop-chat/dm/*`（需要 `FEATURE_WORKSHOP_CHAT`）；组织隔离由 `access_dm_partner` 强制。

## 深链

`/mindmate?join_mindmate_seminar=ABC-DEF` → 去掉查询参数，打开协作面板，按邀请码自动加入。

## 测试

- 后端：`tests/test_mindmate_seminar_*.py`
- 前端：`frontend/tests/useMindmateSeminar.spec.ts`、`mindmateSeminarReconnect.spec.ts`、`MindmateSeminarPanel.spec.ts`
