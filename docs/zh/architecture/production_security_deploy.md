# 生产安全发布清单

**中文** · [English](../../architecture/production_security_deploy.md)

在将加固后的 MindGraph 发布到 **www.mindspringedu.com**（或任何 TLS 在反向代理终止的部署）时使用本清单。`mg.mindspringedu.com` 是同一应用的旧名称，应重定向到 `www`。

## 发布前：服务器 `.env`

`enforce_production_security_guards()` 在非 debug 模式下，若密钥缺失、过弱或为占位值（`CHANGE-ME` 等），会中止启动。

| 变量 | 何时需要 |
|----------|----------------|
| `BAYI_DECRYPTION_KEY` | 启用八一跳转时必填。必须是小致为 `/loginByXz` 签发的值（不要自行生成替代值）。留空则保持八一适配器关闭。残留的 `CHANGE-ME` 值会导致生产启动失败。`BAYI_PASSKEY` 已移除；请从 `.env` 删除。 |
| 学校 OAuth 客户端 | 在组织管理 → SSO设置 中粘贴授权/token/userinfo 地址以及 `client_id` 和 `client_secret`。登记回调 `https://www.mindspringedu.com/sso/gxzh/callback`（`gxzh` 即雁南小学）。从 `.env` 删除残留的 `YANNAN_OAUTH_*`、`YANNAN_DEFAULT_ORG_CODE`、`YANNAN_ORG_DISPLAY_NAME` 和 `YANNAN_USERINFO_*`。 |
| `AUTH_MODE` | **已移除。** JWT 认证始终开启。从 `.env` 删除残留的 `AUTH_MODE`、`ENTERPRISE_DEFAULT_ORG_CODE`、`ENTERPRISE_DEFAULT_USER_PHONE` 和 `ENTERPRISE_MODE_PUBLIC_ACK`。残留值会被忽略（启动警告）。 |
| `DEVICE_REGISTRATION_SECRET` | `FEATURE_SMART_RESPONSE=True` |
| `FEATURE_WECHAT_LOGIN` | 仅在生产设为 `True`（微信开放平台：一个回调域名）。默认关闭。 |
| `FEATURE_DINGTALK_LOGIN` | 生产需要学校钉钉扫码时设为 `True`。默认关闭。 |
| `FEATURE_OAUTH_LOGIN` | **已移除。** 从 `.env` 删除。残留值会被忽略（启动警告）；它不会启用扫码登录。 |
| `WECHAT_OAUTH_APP_ID` + `WECHAT_OAUTH_APP_SECRET` | `FEATURE_WECHAT_LOGIN=True` 时必填；两者都空则微信保持关闭；只填一侧会中止启动 |
| `EXTERNAL_BASE_URL` | OAuth 回调与支付宝 `return_url` 使用的 HTTPS 公网源（在微信或钉钉 OAuth 开启但未设置时发出警告）。学校主机保留各自的临时图片、PWA 和会话源；微信仍回调到此处，再把会话交回学校主机。 |
| `SCHOOL_DNS_AUTO` | 生产设为 `true`，以便 组织管理 → 其他设置 创建 DNSPod CNAME `{slug}.mindspringedu.com` → `www`。本地和测试不要设置。CAM 密钥是 `TENCENT_SMS_SECRET_*`，除非设置了 `DNSPOD_SECRET_*`。NPM 必须已经有 `*.mindspringedu.com` Proxy Host。设置 `ALLOWED_HOSTS` 时，应用也会接受 `*.mindspringedu.com`。COS CORS 和课程 CDN 必须允许 `https://*.mindspringedu.com`。 |
| `MAIL_TYPE` + `MAIL_DEFAULT_SEND_FROM` + `RESEND_API_URL` + `RESEND_API_KEY` | 画布分享邀请邮件必填。登录和注册验证码仍使用腾讯云 SES。 |
| `COLLAB_WS_ALLOWED_ORIGINS` | 非空时，带 Cookie 认证的 WebSocket 升级接受 HTTPS `Origin`，其主机等于本次请求的 `Host`（因此 `bayi` 和 `test` 无需列入即可工作；代理必须保留 `Host $host`），外加 `https://www.mindspringedu.com` 和旧的 `https://mg.mindspringedu.com`。该列表不必点名这些主机。`X-Forwarded-Host` 不是放行信号。公网主机上的明文 `http` 仍被拒绝。留空则保持该检查关闭。 |
| `ALIPAY_APP_ID` + `ALIPAY_NOTIFY_BASE_URL` + 商户密钥 | `FEATURE_MARKETS=True` 或 `FEATURE_THINKING_COINS=True` 时必填。正式结账还需要 `ALIPAY_SELLER_ID`，除非应用证书提供了商户 PID。见 [支付宝上线与对账](alipay_operations.md)。 |

**不要**从 `env.example` 复制 `CHANGE-ME-before-production`。

## 发布前：COS 前缀（暂不迁移）

共享的 `{env}/{module}` 树仅用于 **dev/** 和 **test/**。生产仍使用线上键。在桶完成复制之前，**不要**设置 `COS_ENV_PREFIX=production`，也**不要**从生产 `.env` 去掉 `COS_*_PREFIX`。

| 变量 | 在生产主机上保留 |
|----------|------------------------------|
| `COS_KEY_PREFIX` | `backups/mg.mindspringedu.com`（主机转储） |
| `COS_SYNC_KEY_PREFIX` | `backups/mindgraph-shared` |
| `COS_DOCUMENTS_PREFIX` | `documents/mindgraph` |
| `COS_TEMP_IMAGES_PREFIX` | `temp_images/mindgraph` |
| `COS_ZHIHUI_PREFIX` | `zhihui/mindgraph` |
| `COS_SHOWCASE_PREFIX` | 当前线上前缀（若主机已在使用，则为 `showcase/mindgraph-mg`） |
| `COS_TRAINING_PREFIX` / `COS_WORKSHOP_PREFIX` | 留空或保留线上值；不要自行编造 `production/…` |
| `COS_SEMINAR_PREFIX` | 留空。生产随后写入 `mindmate/mindgraph`。测试主机（`ENVIRONMENT=test`）写入 `test/mindmate`。不要让两台服务器指向同一文件夹。 |
| `COS_AUTH_LOGIN_PREFIX` | `auth-login/mindgraph`（测试主机在 `ENVIRONMENT=test` 且此项未设置时使用 `test/auth-login`） |
| `COS_AUTH_LOGIN_ENABLED` | `true`（或省略）。`/auth` 以 302 提供四个静音 MP4。测试上 `DEBUG=true` 可以。测试/生产**不要**设置 `VITE_DEV_PORT`（该跳过仅用于本地 Vite）。 |
| `COURSE_BUILDER_LOAD_FROM_COS` | `true`（或省略） |
| `FEATURE_TRAINING` | `False`，直到 Course Builder 在生产就绪 |
| `FEATURE_MINDAGENT` | `False`，直到 MindAgent 上线。默认关闭。 |
| `FEATURE_TEACHING_WORKSPACE` | `False`，直到需要开放 AI工作坊。默认关闭。 |
| `FEATURE_AI_COURSE_RESOURCE` | `False`，直到课程主机指向本进程。生产使用 `course.mindspringedu.com`。测试主机使用 `course-test.mindspringedu.com`。公开 URL 省略 `:9527`。见 [互动网页](ai_course_resources.md)。 |
| `COS_COURSE_RESOURCE_PREFIX` | 留空。生产随后写入 `course-resources/mindgraph`。保持桶私有。 |

启动时主 worker 会记录 `[COS] layout=…`。确认 `layout=live-production`，且每个前缀与上表一致。`layout=production-tree` 表示主机会写入空的 `production/` 文件夹 — 在对外服务之前回退 `COS_ENV_PREFIX`。

打包后的角色 WebP 不会从生产进程发布（不会写入 `dev/training`、`test/training` 或 `production/training`）。



## 发布前：反向代理（openresty / nginx）

TLS 通常在边缘终止。Python 应用必须看到 HTTPS 语义，以保证 **Secure cookies**、**HSTS** 和 **CSRF** 一致。

1. 将协议转发给应用：

```nginx
proxy_set_header X-Forwarded-Proto $scheme;
proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
proxy_set_header Host $host;
```

2. 在应用主机上设置 MindGraph 环境变量：

```bash
TRUSTED_PROXY_IPS=private
FORCE_SECURE_COOKIES=true
```

未设置或空白的 ``TRUSTED_PROXY_IPS`` 现在默认是 ``private``（NPM / Docker）。
若更希望钉死精确对端，可改为 ``127.0.0.1,<openresty-peer-ip>``。
仅当端口 9527 可被不受信任主机访问、且必须忽略转发头时，才用 ``TRUSTED_PROXY_IPS=none`` 退出。

`TRUSTED_PROXY_IPS` 接受精确 IP、CIDR 范围，以及关键字 `private`
（回环 + 全部 RFC1918 / Docker / LAN 范围）和 `loopback`。在反向
代理之后，应用必须信任代理对端，以便尊重 `X-Forwarded-For` —
否则每个客户端看起来都像代理 IP，按 IP 限流以及
AbuseIPDB / CrowdSec IP 信誉拦截会作用在错误地址上。

### Nginx Proxy Manager（Docker）

NPM 运行在容器中，因此其对端 IP（如 `172.x.x.x` 这类 Docker 网桥地址）在容器重建时会变化。设置一次即可：

```bash
TRUSTED_PROXY_IPS=private
```

这**仅在端口 9527 不能被不受信任主机直接访问时**才安全
（即防火墙通过 NPM 暴露 80/443，应用端口在内部）。NPM
默认已经转发 `X-Forwarded-For`、`X-Real-IP` 和 `X-Forwarded-Proto`，
因此 Secure cookies + HSTS 无需额外配置即可工作。若要钉死精确
对端，发起一次请求并读取 `grep "Request:" logs/app.log` —
在代理被信任之前，`from <IP>` 的值就是要加入白名单的对端。

3. 边缘可选的纵深防御：

```nginx
add_header Strict-Transport-Security "max-age=63072000; includeSubDomains" always;
```

4. **MindMate / SSE 上游超时** — Dify 出图和长回答在第一个 token 之前可能静默 60–220+ 秒。默认 nginx/NPM `proxy_read_timeout`（60s）会在 Dify 仍在工作时关闭 `/api/ai_assistant/stream`。与 `DIFY_TIMEOUT` 对齐（默认 **300s**）：

```nginx
location /api {
    proxy_pass http://127.0.0.1:9527;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_read_timeout 300s;
    proxy_send_timeout 300s;
    proxy_buffering off;
}
```

**Nginx Proxy Manager：** Proxy Host → **Edit** → **Advanced** → Custom Nginx Configuration，在生成的 `location /` 块内加入相同的 `proxy_read_timeout` / `proxy_send_timeout` 行（若拆分路由，则放到专用的 `/api` 自定义 location）。

后端在 Dify 静默期间每 25s 还会发出 SSE 注释保活（[`sse_streaming.py`](../../../routers/api/sse_streaming.py)）；对于很长的单次间隔，仍须将代理超时提高到 300s，并与 Dify 客户端 `sock_read` 对齐。组织培训跟随（`GET /api/training/events`）使用相同的 `X-Accel-Buffering: no` 加上约 20s 注释保活；见 [training_follow.md](training_follow.md)。

5. **扩展思维导图 PNG** — `POST /api/web_content_mindmap_png` 最长可达 **180s**（扩展客户端中止）。在 `/api` 上使用相同的 `proxy_read_timeout` / `proxy_send_timeout` **≥ 180s**（300s 也可以，并与上面的 MindMate 一致）。Playwright 渲染 + LLM 在服务端运行；证书测试人员需要 `www.mindspringedu.com` / `test.mindspringedu.com` 上的当前后端构建。

6. **MCP Streamable HTTP** — `POST /api/mcp` 工具调用会代理到 `/api/generate_dingtalk`（最长 **180s**）。在 `/api` 上使用相同的 `proxy_read_timeout` / `proxy_send_timeout` **≥ 180s**（300s 也可以）。需要 `FEATURE_MCP_HTTP=True`、Bearer `mgat_…` + `X-MG-Account`。见 [`docs/operations/mcp_http.md`](../../operations/mcp_http.md)。

## 发布顺序（同一维护窗口）

**后端与前端构建一起发布。** 一旦存在 `csrf_token` Cookie，就会强制 CSRF 双提交；SPA 必须在变更请求上发送 `X-CSRF-Token`（`frontend/src/utils/installCsrfFetchInterceptor.ts` 中的全局 fetch 拦截器）。**mgat_ API 客户端**（Chrome 扩展、OpenClaw、file-reader）在存在 `Authorization: Bearer mgat_…` 时跳过 CSRF；扩展还使用 `credentials: 'omit'`，以免附带发送会话 Cookie。

1. 应用 `.env` + 代理头。
2. 发布后端（Python）。
3. 发布前端生产构建（包含 `/pwa-install-early.js`、CSRF 拦截器、不含 `unsafe-eval` 或 `frame-ancestors` 的 CSP meta — 嵌入由后端 HTTP `Content-Security-Policy` 头强制）。并在 `frontend/` 运行 `npm run build:teacher-html` 与 `npm run build:teacher-canvas-html`，把 `mindgraph-teacher.html` 和 `examples/mindgraph-canvas.html` 复制进 `openclaw/skills/mindgraph/`。WorkBuddy 技能包打包该文件夹。这些 HTML 不入库。
4. 运行发布后验证（见下）。

## 发布后验证

```bash
# Response headers (no unsafe-eval; HSTS should appear)
curl -sI https://www.mindspringedu.com/ | grep -iE 'strict-transport|content-security'
# WeChat QR widget (bind/login) — header must list official 网站应用 hosts
curl -sI https://www.mindspringedu.com/ | grep -i content-security-policy | grep -E 'res.wx.qq.com|open.weixin.qq.com' || echo "FAIL: WeChat CSP hosts missing"

# External PWA bootstrap (must not 404)
curl -sI https://www.mindspringedu.com/pwa-install-early.js | head -5

# Meta CSP must not include frame-ancestors (browsers ignore it in <meta>; avoids console warning)
curl -s https://www.mindspringedu.com/ | grep frame-ancestors && echo "FAIL: redeploy frontend" || echo "OK"

# Backend smoke (from app host / CI)
python -m pytest tests/test_csrf_protection.py tests/test_security_production_hardening.py -q
python -c "from main import app; assert app.title"
```

在浏览器中手动操作：登录 → 空闲刷新或等待 → 执行一次变更（重命名对话）→ 登出。确认没有 `403 Invalid or missing CSRF token`，且登录后存在 `csrf_token` Cookie。

监控日志中的 `[Security] CSRF_BOOTSTRAP` 事件；用户拿到新 Cookie 后应逐渐减少。

## ESP32 / Smart Response

当 `FEATURE_SMART_RESPONSE=True` 时，`GET /api/devices/{watch_id}/status` 需要头 `X-Device-Registration-Secret`。公开响应省略 `student_name`。

**在生产启用该功能之前：**

1. 烧录会在状态轮询中发送 `X-Device-Registration-Secret: <DEVICE_REGISTRATION_SECRET>` 的固件。
2. 在服务器 `.env` 中设置 `DEVICE_REGISTRATION_SECRET`。
3. 启用 `FEATURE_SMART_RESPONSE=True` 并重启。

## JWT 密钥轮换（运维）

在 Redis 可达后使用 CLI：

```bash
conda activate python313
cd ~/src/MindGraph
python scripts/ops/rotate_jwt_secret.py
```

这会把当前密钥移到 `jwt:secret:previous`，并生成新的活动密钥。用先前密钥签发的在途 access token 在过期前仍然有效。

## 稳定发布后的跟进

- 当 `[Security] CSRF_BOOTSTRAP` 日志接近零后，收紧 CSRF bootstrap 一次性放行路径。
- 在 `CHANGELOG.md` 中记录安全发布说明。

## 公开响应检查

- 在发布前更新任何期望 `running` 的监控。`GET /status` 现在只返回 `{"status":"ok"}`。诊断请使用已认证的 `/health/all`，就绪检查使用 `/health/ready`。
- 匿名 `/api/config/features` 响应必须带有 `workshop_chat_preview_org_ids=[]`。
- 生产 SPA 的 `img-src` 头允许 `'self' data: https: blob:`。发布前将外部图片 URL 改为 HTTPS。Debug 模式仍允许 HTTP 图片。

回归测试：

```bash
python -m pytest tests/routers/test_health_status.py \
  tests/routers/test_config_features_anonymous.py \
  tests/test_security_production_hardening.py -q
```

加固后验证：

```bash
curl -s https://www.mindspringedu.com/status
curl -s https://www.mindspringedu.com/api/config/features | grep workshop_chat_preview
curl -sI https://www.mindspringedu.com/ | grep -i content-security
```

**明确延后**（独立史诗，不是生产阻塞项）：没有 nonce 的旧页面的 CSP nonce（SPA 壳已经使用一个）、`Cross-Origin-Opener-Policy`、`/.well-known/security.txt`、在代理处隐藏 `server: openresty`。
