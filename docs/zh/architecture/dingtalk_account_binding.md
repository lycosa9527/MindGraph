# 钉钉账号绑定（轮换配对码）

**中文** · [English](../../architecture/dingtalk_account_binding.md)

MindGraph ↔ 钉钉身份的通用规则。适用于 **全部** 当前和未来的绑定入口通道。

另见：[`mindbot_tool_ingress.md`](mindbot_tool_ingress.md)，了解 MindBot 在 Dify 之前的工具框架。

## 原则

1. **一条通用绑定流水线** — 任何收到配对码的通道（目前是 MindBot 文本）都必须调用 `services.auth.dingtalk_bind_service.claim_dingtalk_pair_bind` 或 `claim_dingtalk_unbind_pair`，参数为 `(token, bind_code, organization_id, dingtalk_staff_id)`。

2. **一个 MindGraph 用户 → 每个组织一名钉钉员工** — 教师在其学校组织内最多可关联一个 `senderStaffId`。

3. **一名钉钉员工 → 每个组织一个 MindGraph 用户** — 员工已被占用时，认领返回 `MINDBOT_BIND_STAFF_TAKEN`。

4. **配对会话 token 是信任锚** — 用户在网页已登录时签发。MindBot 只提供 **哪名钉钉员工** 确认了该码。

5. **轮换的 6 位 HMAC 码** — 网页上显示为 `000-000`；每 30s 刷新。按员工/token 限制猜测速率（10 分钟窗口内 30 名员工 / 40 个 token）。

6. **提交后再消费** — 仅在数据库成功提交后消费 token。

7. **认领锁** — 每个 token 一把 Redis `NX` 锁，防止数据库提交前的并发双重认领（TOCTOU）。

8. **解绑需要 MindBot 确认** — `POST /dingtalk-bind/unbind` 返回 `410 Gone`；仅支持经 `/unbind/start` 的配对码流程。

9. **组织+码索引** — Redis 在签发和房间码刷新时索引 `(org, time-step, code) → token`，以便批量绑定事件中 MindBot 快速解析。

## 配对用途

| `pair_purpose` | 网页端点 | MindBot 消息 | 认领函数 |
|----------------|--------------|-----------------|----------------|
| `bind` | `POST /dingtalk-bind/start` | 裸 `123456` 或 `123-456` | `claim_dingtalk_pair_bind` |
| `unbind` | `POST /dingtalk-bind/unbind/start` | 来自 **已关联** 员工的相同形态 | `claim_dingtalk_unbind_pair` |

## 流程（绑定）

```
Web → mint bind session → show rotating code (DingTalkPairModal, pulsing “waiting”)
       ↓
MindBot text → PairCodeToolHandler → resolve org + code → claim → reply
       ↓
Web poll status → linked
```

## 相关代码

| 模块 | 角色 |
|--------|------|
| `services/mindbot/tools/handlers/pair_code.py` | MindBot 拦截 |
| `services/auth/dingtalk_bind_service.py` | 绑定/解绑认领 |
| `frontend/src/components/auth/DingTalkPairModal.vue` | 蓝牙式 UI |
