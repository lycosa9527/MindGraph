# Word 加载项嵌入鉴权

**中文** · [English](../../architecture/word_addin_embed_auth.md)

MindGraph for Word（`word-addin/`）在 Office.js 任务窗格中打开实时 SPA。会话 cookie 必须设置在 **SPA 源** 上，而不是加载项外壳运行的 `https://localhost`。

## 功能开关

| 变量 | 默认值 | 效果 |
|----------|---------|--------|
| `FEATURE_WORD_ADDIN` | **`False`** | 账号插件下载胶囊和 `GET /api/downloads/mindgraph-word-addin`。已托管的 `/word-addin/*` 外壳、嵌入交接和 Voice 对已安装的加载项仍可用。 |

公开 flags API 暴露 `feature_word_addin`（未设置时默认为 `false`）。在 `.env` 中设置 `FEATURE_WORD_ADDIN=True` 以提供部署 zip。

## 流程

1. 设置页存储手机号 + `mgat_`（OfficeRuntime.storage / localStorage），并在保存时**探测** `POST /api/auth/embed/probe`（只校验凭据 — 没有 Redis 交接）。当外壳托管在 `/word-addin/*` 时，**Server URL 锁定为 `location.origin`**（CSP 同源）；水合时迁移过期的测试/生产默认值。
2. MindGraph / MindMate / Showcase 宿主页以 `Authorization: Bearer mgat_…`、`X-MG-Account`、`X-MG-Client: word-addin` 调用 `POST /api/auth/embed/handoff`。
3. API 存储一次性 Redis 码（约 60 秒）并返回 `{ "handoff": "…" }`。
4. 宿主导航到 `GET /api/auth/embed/complete?handoff=…&next=/mindgraph`（顶层 `location.replace` — SPA 源上的第一方 cookie；响应使用 `Referrer-Policy: no-referrer`）。
5. API 消费该码，通过与登录相同的路径签发 JWT access + refresh（`issue_new_auth_cookies`），并以 `?embed=word-addin` 重定向。
6. SPA `checkAuth()` 从 httpOnly cookie 成功 — **没有 `/auth` 登录页**。布局保持**桌面**（`?embed=word-addin` / sessionStorage）— 从不进入 `/m/*`。
7. **Voice** 是专用 Office **对话框**（不是 SPA 交接）。功能区打开 **`{Settings baseUrl}/word-addin/src/taskpane/voice.html`**（与 API / Voice Notes WS 同源），然后连接 `WS /api/ws/voice-notes?token=mgat_…&account=…&client=word-addin` 并中继到 DashScope Fun-ASR 实时。这使 `COLLAB_WS_ALLOWED_ORIGINS` CSWSH 保持完整（对话框 `Origin` 匹配 API 主机）。Vite sideload 仍在 `https://localhost:3000` 托管功能区命令；只有 Voice 导航到所选服务器。不要把 `mgat_` 放进 SPA 导航 URL；Voice 对话框查询是浏览器 WebSocket 支持的客户端令牌路径（没有自定义请求头）。

如果交接失败，外壳留在原地并提供可选的访客打开（访客不是免登录）。`next` 必须是允许列表下的同站路径（`/mindgraph`、`/mindmate`、`/canvas`、`/showcase`、`/my-library`、`/l/`）。允许列表中的查询键 `diagramId` 和 `type` 会保留。Word complete 仍追加 `embed=word-addin`。WorkBuddy complete 使用 `embed=workbuddy`。`/voice-notes` 仍是网页 SPA 路由；Word Voice 不使用嵌入交接。
