# MindBot 工具入口

**中文** · [English](../../architecture/mindbot_tool_ingress.md)

管理/用户工具的 Dify 前处理器，这些工具 **不得** 经过 LLM（配对码、未来的斜杠命令）。

## 流水线位置

在钉钉中填写管理端为该机器人生成的回调地址：`/api/mindbot/dingtalk/callback/t/{token}`。消息和事件订阅使用 `POST`，连通性检查使用 `GET`。钉钉登录使用独立的 `/api/auth/oauth/dingtalk/callback`。

共享地址 `/api/mindbot/dingtalk/callback` 仍支持通过 `GET` 和空 `POST` 检查连通性。发送到该地址的消息会收到 HTTP 200 和 `X-MindBot-Error-Code: MINDBOT_PATH_CALLBACK_REQUIRED`，但不会被转发。事件订阅也必须使用对应机器人的回调地址。

```
DingTalk callback → validate → try_handle_mindbot_tools() → Dify (if None)
```

在导入时于 `services/mindbot/tools/handlers/__init__.py` 登记。流水线调用 `services.mindbot/tools/dispatch.py`。

## 添加工具

1. 实现 `MindbotToolHandler`（`services/mindbot/tools/registry.py`）：
   - `priority` — 数值更低的先运行（默认配对码使用 `10`）
   - `matches(ctx)` — **廉价** 检查（正则、前缀）；不访问 Redis/DB
   - `handle(ctx)` — 已处理时返回 `(200, headers)`，否则返回 `None`
2. 在 `services/mindbot/tools/handlers/__init__.py` 中登记
3. 在相应的 messages 模块中添加面向用户的文案
4. 若工具使用轮换配对码，添加网页/API 签发端点

## 配对码工具（蓝牙式）

绑定、解绑以及未来账号操作的共享模式：

| 层 | 模块 |
|-------|--------|
| 网页签发 + 房间码 | `routers/auth/dingtalk_bind.py` |
| Redis 会话 + 组织索引 | `services/auth/dingtalk_bind_redis.py` |
| 认领（绑定/解绑） | `services/auth/dingtalk_bind_service.py` |
| MindBot 拦截 | `services/mindbot/tools/handlers/pair_code.py` |
| 6 位解析 | `services/mindbot/bind/code_parse.py` |
| UI | `frontend/src/components/auth/DingTalkPairModal.vue` |

会话载荷包含 `pair_purpose`：`bind` | `unbind`。使用相同的 6 位消息形态；用途从该组织 + HMAC 码的待处理 Redis 会话解析。

## 性能

普通聊天：每个已登记处理器一次 `matches()` 正则（微秒级）。配对码消息：小型 Redis 查找；仍然完全跳过 Dify。

## 审计日志

管理工具流量使用 **独立的日志前缀**，便于从普通 `[MindBot]` Dify 聊天日志中过滤：

| 前缀 | 来源 | 示例 |
|--------|--------|---------|
| `[MindBotTool]` | MindBot Dify 前入口 | `intercepted tool=pair_code skip_dify=1` |
| `[MindBotTool]` | 配对码处理器 | `attempt tool=pair_code purpose=bind` |
| `[MindBotTool]` | 配对码处理器 | `outcome tool=pair_code ok=1 purpose=bind outcome=bind_ok` |
| `[DingtalkBind:web]` | 网页签发/取消 API | `mint_ok user_id=42 org_id=5 purpose=bind token=…abc` |
| `[DingtalkBind:claim]` | 数据库认领服务 | `ok action=bind user_id=42 org_id=5 staff=…` |

模块：`services/mindbot/tools/audit_log.py`、`services/auth/dingtalk_bind_audit_log.py`。

未来的管理工具应在处理器上设置 `tool_name`，并使用 `audit_log.py` 中的 `[MindBotTool]` 辅助函数。

### 客户端（浏览器）

| 前缀 | 来源 | 示例 |
|--------|--------|---------|
| `[DingtalkPair:client]` | 配对弹窗 / 账号入口 | `modal_open purpose=bind generation=1` |
| `[DingtalkPair:client]` | 签发 + 轮询生命周期 | `mint_ok token=…abc ttl_seconds=600` → `pairing_completed linked=1` |

模块：`frontend/src/utils/dingtalkPairAuditLog.ts`。关键生命周期事件在生产中也会 POST 到 `/api/frontend_log`，并带 `source=dingtalk_pair`，以便服务端日志聚合能与 `[DingtalkBind:web]` 和 `[MindBotTool]` 关联。
