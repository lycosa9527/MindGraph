# Dify `generate_dingtalk` 身份（图库保存）

**中文** · [English](../../ops/dify_generate_dingtalk_header.md)

`POST /api/generate_dingtalk` 由 Dify HTTP 工具调用，没有浏览器 Cookie。MindGraph 仍需要一个用户，才能把图示保存到图库，并为“在画布中编辑”返回 `![mg:uuid](…)`。

## 推荐的工具接线

至少传入以下之一：

| 字段 | 建议的 Dify 值 | 说明 |
|-------|----------------------|--------|
| 请求头 `X-MG-Dify-User` | `{{inputs.mg_dify_user}}` 或 `{{sys.user_id}}` | 最高优先级 |
| 请求体 `mg_dify_user` / `dify_user_id` | `{{inputs.mg_dify_user}}` | MindMate SSE 会注入 `inputs.mg_dify_user` |
| 请求体 `conversation_id` / `mg_conversation_id` | `{{sys.conversation_id}}` | 省略用户键时的会话注册表桥接 |

网页端 MindMate（已登录）还会按会话 / Dify 用户注册一个短时 Redis 生成会话，因此即使工具忘记带请求头，图库保存仍可能成功。

## 解析顺序

1. HTTP 请求上的 JWT / API 密钥（直接调用方）
2. `X-MG-Dify-User`，然后是请求体 `dify_user_id` / `mg_dify_user`
3. 生成会话注册表（`conversation_id` / Dify 键）
4. `mindbot_{org}_{staff}` 键的钉钉绑定表

## 仅预览回复

无法解析身份时，API 仍会返回一张临时 PNG 和一条简短的最终用户提示（MindMate / 访客 / 钉钉措辞）。面向运维的 `X-MG-Dify-User` 文本不会嵌入聊天回复；调试工具配置时请检查服务器日志（`Library save skipped reason=no_user`）。

另见：[身份统一](../architecture/identity_unification.md)。
