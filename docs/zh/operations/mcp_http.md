# MindGraph MCP（Streamable HTTP）

**中文** · [English](../../operations/mcp_http.md)

MindGraph 在 `/api/mcp` 暴露 Model Context Protocol 端点，供 agent 客户端（Cursor、Claude Desktop、OpenClaw 风格工具）根据自然语言提示生成图示图片。

## 启用

```bash
FEATURE_MCP_HTTP=True
```

该路由始终挂载；标志为 false 时 `feature_flag_gate` 返回 **404**（可通过管理端环境重载热开关）。默认是 **False**。

工具 → REST 跳转的可选仅回环覆盖：

```bash
# MCP_HTTP_INTERNAL_BASE_URL=http://127.0.0.1:9527
```

非回环主机会被忽略。

## 认证

除 `OPTIONS` 外，每个 MCP HTTP 方法都需要：

| 请求头 | 值 |
|--------|--------|
| `Authorization` | `Bearer mgat_…`（用户 API 令牌） |
| `X-MG-Account` | 绑定到该令牌的账号手机号 |
| `X-MG-Client` | 可选；默认为 `mcp` |

凭据无效或缺失 → 在 MCP 协议运行之前返回 **401** / **403**（`initialize` / `tools/list` 并不开放）。`/api/mcp` 跳过 CSRF（非浏览器 agent）；传输层认证是控制手段。

登录后在网页界面铸造令牌（Account → API Token）。

## 客户端配置（Cursor）

项目 `.cursor/mcp.json` 或 `~/.cursor/mcp.json`：

```json
{
  "mcpServers": {
    "mindgraph": {
      "url": "https://test.mindspringedu.com/api/mcp",
      "headers": {
        "Authorization": "Bearer ${env:MG_TOKEN}",
        "X-MG-Account": "${env:MG_ACCOUNT}"
      }
    }
  }
}
```

在环境中设置 `MG_TOKEN` / `MG_ACCOUNT`。优先使用密钥，不要硬编码。轮换任何曾粘贴到聊天或日志中的令牌。

## 工具面

WorkBuddy 实时画布和图库工具（`open_diagram`、`create_diagram`、`read_diagram`、节点操作、`canvas_command`、拖拽练习、学习单、文件夹），以及：

- 互动网页：`save_course_resource`、`save_interactive_diagram`、`list_course_resources`、`open_course_resource`、`share_course_resource`。`save_course_resource` 写入与 **上传** 相同的我的成果库行，并返回与 **复制链接** 相同的 `/c/{token}` `share_url`。`save_interactive_diagram` 把 spec 写入技能文件夹里已去掉图库的教师版画布页 `examples/mindgraph-canvas.html`，由 `npm run build:teacher-canvas-html` 生成。完整教师版是同目录的 `mindgraph-teacher.html`，由 `npm run build:teacher-html` 生成。未传入有效期或查看人数上限时，`share_course_resource` 保留剩余有效期和上限。
- `mindgraph_prompt_to_diagram_image(prompt, language="zh")` → markdown `![](url)`，与 `POST /api/generate_dingtalk` 相同。

见 [`docs/architecture/workbuddy_connector.md`](../architecture/workbuddy_connector.md)。

## 运维说明

- **代理超时：** 工具等待最长 180 秒。为 `/api` 把 nginx/NPM 的 `proxy_read_timeout` / `proxy_send_timeout` 设为 ≥ 180 秒（300 秒与 MindMate 一致）。见 [`production_security_deploy.md`](../architecture/production_security_deploy.md)。
- **多 worker：** 传输使用 `stateless_http=True`。每个 Uvicorn worker 在挂载后的宿主 lifespan 中进入 `session_manager.run()`。
- **限流：** 每个已认证用户 100 次请求 / 60 秒（`mcp_http`）。
- **IP 审计：** MCP `TokenAudit` 看到真实客户端 IP。工具对 `/api/generate_dingtalk` 的回环调用按设计显示为 `127.0.0.1`（不要把客户端 `X-Forwarded-For` 转发进该跳）。
- **DNS 重绑定：** 在 MCP 子应用上已禁用；反向代理必须设置 `Host`，应用应按惯例使用 `ALLOWED_HOSTS` / `TRUSTED_PROXY_IPS`。
