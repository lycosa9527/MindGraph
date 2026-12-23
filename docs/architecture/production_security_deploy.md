# Production security deploy checklist

Use this when rolling hardened MindGraph to **www.mindspringedu.com** (or any TLS-terminated reverse-proxy deployment). `mg.mindspringedu.com` is the legacy name for the same app and should redirect to `www`.

## Pre-deploy: server `.env`

`enforce_production_security_guards()` aborts startup in non-debug when secrets are missing, weak, or placeholder values (`CHANGE-ME`, etc.).

| Variable | When required |
|----------|----------------|
| `BAYI_DECRYPTION_KEY` | Required when Bayi jumps are enabled. Must be the value issued by 小致 for `/loginByXz` (do not generate a replacement). Leave empty to keep the Bayi adapter off. A leftover `CHANGE-ME` value fails production startup. `BAYI_PASSKEY` is removed; delete it from `.env`. |
| `YANNAN_OAUTH_CLIENT_ID` / `YANNAN_OAUTH_CLIENT_SECRET` / `YANNAN_OAUTH_AUTHORIZE_URL` / `YANNAN_OAUTH_TOKEN_URL` / `YANNAN_OAUTH_USERINFO_URL` | Required when 雁南小学 jumps are enabled. OAuth 2.0 authorization-code client issued by the school. Leave empty to keep that adapter listed as not ready. Register redirect `https://www.mindspringedu.com/sso/yannan/callback`. Delete leftover `YANNAN_USERINFO_*` from `.env`. |
| `AUTH_MODE` | **Removed.** JWT authentication is always on. Delete leftover `AUTH_MODE`, `ENTERPRISE_DEFAULT_ORG_CODE`, `ENTERPRISE_DEFAULT_USER_PHONE`, and `ENTERPRISE_MODE_PUBLIC_ACK` from `.env`. A leftover value is ignored (startup warning). |
| `DEVICE_REGISTRATION_SECRET` | `FEATURE_SMART_RESPONSE=True` |
| `FEATURE_WECHAT_LOGIN` | `True` on production only (WeChat Open Platform: one callback domain). Defaults off. |
| `FEATURE_DINGTALK_LOGIN` | `True` on production when school DingTalk QR is needed. Defaults off. |
| `FEATURE_OAUTH_LOGIN` | **Removed.** Delete from `.env`. A leftover value is ignored (startup warning); it does not enable QR login. |
| `WECHAT_OAUTH_APP_ID` + `WECHAT_OAUTH_APP_SECRET` | Required when `FEATURE_WECHAT_LOGIN=True`; both empty leaves WeChat off; one-sided pair aborts startup |
| `EXTERNAL_BASE_URL` | HTTPS public origin for OAuth callbacks and Alipay `return_url` (warns if unset while WeChat or DingTalk OAuth is on). School hosts keep their own temp-image, PWA, and session origin; WeChat still callbacks here, then hands the session back to the school host. |
| `SCHOOL_DNS_AUTO` | `true` on production so 组织管理 → 其他设置 creates a DNSPod CNAME `{slug}.mindspringedu.com` → `www`. Leave unset on local and test. The CAM key is `TENCENT_SMS_SECRET_*` unless `DNSPOD_SECRET_*` is set. NPM must already have a `*.mindspringedu.com` Proxy Host. When `ALLOWED_HOSTS` is set, the app also accepts `*.mindspringedu.com`. COS CORS and the lesson CDN must allow `https://*.mindspringedu.com`. |
| `MAIL_TYPE` + `MAIL_DEFAULT_SEND_FROM` + `RESEND_API_URL` + `RESEND_API_KEY` | Required for canvas share-invite email. Login and register codes still use Tencent SES. |
| `COLLAB_WS_ALLOWED_ORIGINS` | When non-empty, cookie-authenticated WebSocket upgrades accept an HTTPS `Origin` whose host equals this request's `Host` (so `bayi` and `test` work without being listed; the proxy must keep `Host $host`), plus `https://www.mindspringedu.com` and the legacy `https://mg.mindspringedu.com`. The list does not have to name those hosts. `X-Forwarded-Host` is not an allow signal. Plain `http` on a public host stays rejected. Leave unset to keep the check off. |
| `ALIPAY_APP_ID` + `ALIPAY_NOTIFY_BASE_URL` + merchant keys | Required when `FEATURE_MARKETS=True` or `FEATURE_THINKING_COINS=True`. Live checkout also requires `ALIPAY_SELLER_ID` unless the app certificate supplies the merchant PID. See [Alipay rollout and reconciliation](alipay_operations.md). |

Do **not** copy `CHANGE-ME-before-production` from `env.example`.

## Pre-deploy: COS prefixes (do not migrate yet)

The shared `{env}/{module}` tree is **dev/** and **test/** only. Production still uses the live keys. **Do not** set `COS_ENV_PREFIX=production` and **do not** strip `COS_*_PREFIX` from the production `.env` until the bucket is copied.

| Variable | Keep on the production host |
|----------|------------------------------|
| `COS_KEY_PREFIX` | `backups/mg.mindspringedu.com` (host dumps) |
| `COS_SYNC_KEY_PREFIX` | `backups/mindgraph-shared` |
| `COS_DOCUMENTS_PREFIX` | `documents/mindgraph` |
| `COS_TEMP_IMAGES_PREFIX` | `temp_images/mindgraph` |
| `COS_ZHIHUI_PREFIX` | `zhihui/mindgraph` |
| `COS_SHOWCASE_PREFIX` | current live prefix (`showcase/mindgraph-mg` if that is what the host already uses) |
| `COS_TRAINING_PREFIX` / `COS_WORKSHOP_PREFIX` | leave unset or keep live values; do not invent `production/…` |
| `COS_SEMINAR_PREFIX` | leave unset. Production then writes `mindmate/mindgraph`. The test host (`ENVIRONMENT=test`) writes `test/mindmate`. Do not point both servers at the same folder. |
| `COS_AUTH_LOGIN_PREFIX` | `auth-login/mindgraph` (test host uses `test/auth-login` when `ENVIRONMENT=test` and this is unset) |
| `COS_AUTH_LOGIN_ENABLED` | `true` (or omit). `/auth` 302s four silent MP4s. `DEBUG=true` on test is fine. Do **not** set `VITE_DEV_PORT` on test/prod (that skip is only for local Vite). |
| `COURSE_BUILDER_LOAD_FROM_COS` | `true` (or omit) |
| `FEATURE_TRAINING` | `False` until Course Builder is ready on prod |
| `FEATURE_AI_COURSE_RESOURCE` | `False` until `course.mindspringedu.com` points at this process. See [AI course resources](ai_course_resources.md). |
| `COS_COURSE_RESOURCE_PREFIX` | leave unset. Production then writes `course-resources/mindgraph`. Keep the bucket private. |

On boot the main worker logs `[COS] layout=…`. Confirm `layout=live-production` and that every prefix matches the table. `layout=production-tree` means the host will write empty `production/` folders — revert `COS_ENV_PREFIX` before serving traffic.

Packed role WebPs are never published from a production process (no write to `dev/training`, `test/training`, or `production/training`).



## Pre-deploy: reverse proxy (openresty / nginx)

TLS usually terminates at the edge. The Python app must see HTTPS semantics for **Secure cookies**, **HSTS**, and **CSRF** consistency.

1. Forward protocol to the app:

```nginx
proxy_set_header X-Forwarded-Proto $scheme;
proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
proxy_set_header Host $host;
```

2. Set MindGraph env on the app host:

```bash
TRUSTED_PROXY_IPS=private
FORCE_SECURE_COOKIES=true
```

Unset or blank ``TRUSTED_PROXY_IPS`` now defaults to ``private`` (NPM / Docker).
Pin exact peers instead with ``127.0.0.1,<openresty-peer-ip>`` if you prefer.
Opt out with ``TRUSTED_PROXY_IPS=none`` only when port 9527 is reachable by
untrusted hosts and you must ignore forwarded headers.

`TRUSTED_PROXY_IPS` accepts exact IPs, CIDR ranges, and the keywords `private`
(loopback + all RFC1918 / Docker / LAN ranges) and `loopback`. Behind a reverse
proxy the app must trust the proxy peer so `X-Forwarded-For` is honored —
otherwise every client looks like the proxy IP and per-IP rate limits plus
AbuseIPDB / CrowdSec IP-reputation blocking key off the wrong address.

### Nginx Proxy Manager (Docker)

NPM runs in a container, so its peer IP (a Docker bridge address like
`172.x.x.x`) changes when the container is recreated. Set once and forget:

```bash
TRUSTED_PROXY_IPS=private
```

This is safe **only when port 9527 is not directly reachable by untrusted hosts**
(i.e. the firewall exposes 80/443 via NPM and the app port is internal). NPM
already forwards `X-Forwarded-For`, `X-Real-IP`, and `X-Forwarded-Proto` by
default, so Secure cookies + HSTS work without extra config. To pin an exact
peer instead, run a request and read `grep "Request:" logs/app.log` — the
`from <IP>` value (until the proxy is trusted) is the peer to whitelist.

3. Optional defense-in-depth at the edge:

```nginx
add_header Strict-Transport-Security "max-age=63072000; includeSubDomains" always;
```

4. **MindMate / SSE upstream timeouts** — Dify image + long answers can stay silent for 60–220+ seconds before the first token. Default nginx/NPM `proxy_read_timeout` (60s) closes `/api/ai_assistant/stream` while Dify is still working. Match `DIFY_TIMEOUT` (default **300s**):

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

**Nginx Proxy Manager:** Proxy Host → **Edit** → **Advanced** → Custom Nginx Configuration, add the same `proxy_read_timeout` / `proxy_send_timeout` lines inside the generated `location /` block (or a dedicated `/api` custom location if you split routes).

The backend also emits SSE comment keepalives every 25s during Dify silence ([`sse_streaming.py`](../../routers/api/sse_streaming.py)); raising the proxy timeout to 300s is still required for very long single gaps and aligns with Dify client `sock_read`. Org training follow (`GET /api/training/events`) uses the same `X-Accel-Buffering: no` plus ~20s comment keepalives; see [training_follow.md](training_follow.md).

5. **Extension mind-map PNG** — `POST /api/web_content_mindmap_png` can take up to **180s** (extension client abort). Use the same `proxy_read_timeout` / `proxy_send_timeout` **≥ 180s** on `/api` (300s is fine and matches MindMate above). Playwright render + LLM run server-side; cert testers need a current backend build on `www.mindspringedu.com` / `test.mindspringedu.com`.

6. **MCP Streamable HTTP** — `POST /api/mcp` tool calls proxy into `/api/generate_dingtalk` (up to **180s**). Use the same `proxy_read_timeout` / `proxy_send_timeout` **≥ 180s** on `/api` (300s is fine). Requires `FEATURE_MCP_HTTP=True`, Bearer `mgat_…` + `X-MG-Account`. See [`docs/operations/mcp_http.md`](../operations/mcp_http.md).

## Deploy order (same maintenance window)

Deploy **backend and frontend build together**. CSRF double-submit is enforced once the `csrf_token` cookie exists; the SPA must send `X-CSRF-Token` on mutations (global fetch interceptor in `frontend/src/utils/installCsrfFetchInterceptor.ts`). **mgat_ API clients** (Chrome extension, OpenClaw, file-reader) skip CSRF when `Authorization: Bearer mgat_…` is present; the extension also uses `credentials: 'omit'` so incidental session cookies are not sent.

1. Apply `.env` + proxy headers.
2. Deploy backend (Python).
3. Deploy frontend production build (includes `/pwa-install-early.js`, CSRF interceptor, CSP meta without `unsafe-eval` or `frame-ancestors` — framing is enforced via the HTTP `Content-Security-Policy` header from the backend).
4. Run post-deploy verification (below).

## Post-deploy verification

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

Manual in browser: login → idle refresh or wait → perform a mutation (rename conversation) → logout. Confirm no `403 Invalid or missing CSRF token` and `csrf_token` cookie is present after login.

Monitor logs for `[Security] CSRF_BOOTSTRAP` events; they should taper off after users receive new cookies.

## ESP32 / Smart Response

`GET /api/devices/{watch_id}/status` requires header `X-Device-Registration-Secret` when `FEATURE_SMART_RESPONSE=True`. The public response omits `student_name`.

**Before enabling the feature on production:**

1. Flash firmware that sends `X-Device-Registration-Secret: <DEVICE_REGISTRATION_SECRET>` on status polls.
2. Set `DEVICE_REGISTRATION_SECRET` in server `.env`.
3. Enable `FEATURE_SMART_RESPONSE=True` and restart.

## JWT secret rotation (operations)

Use the CLI after Redis is reachable:

```bash
conda activate python313
cd ~/src/MindGraph
python scripts/ops/rotate_jwt_secret.py
```

This moves the current secret to `jwt:secret:previous` and generates a new active secret. In-flight access tokens signed with the previous secret remain valid until expiry.

## Follow-up after stable rollout

- Reduce CSRF bootstrap allow-once path once `[Security] CSRF_BOOTSTRAP` logs are near zero.
- Record security release notes in `CHANGELOG.md`.

## Pre-production hardening (before mg prod)

These are **optional hygiene** items for a public production cutover. They are **not required** on test/dev hosts during active development (`DEBUG=true` local dev and informational endpoints on test are acceptable).

| Item | File | Change | Dev impact |
|------|------|--------|------------|
| Minimal public `/status` | `routers/core/health.py` | Return `{"status":"ok"}` only; drop version, uptime, memory | None — rich metrics remain on authenticated `/health/*` routes |
| Anonymous preview org IDs | `routers/api/config.py` | Return `workshop_chat_preview_org_ids=[]` when `current_user is None` | None — server-side workshop access unchanged; list only needed after login |
| Prod CSP `img-src` | `services/infrastructure/http/middleware.py` | In non-debug branch only: use `https:` instead of `http: https:` in `img-src` | None when gated on `config.debug` — local dev keeps `http:` for localhost temp images |
| API docs | `docs/API_REFERENCE.md` | Update `/status` response shape if trimmed | — |

Suggested tests when implementing the above in one PR:

```bash
python -m pytest tests/routers/test_health_status.py \
  tests/routers/test_config_features_anonymous.py \
  tests/test_security_production_hardening.py -q
```

Post-hardening verification:

```bash
curl -s https://www.mindspringedu.com/status
curl -s https://www.mindspringedu.com/api/config/features | grep workshop_chat_preview
curl -sI https://www.mindspringedu.com/ | grep -i content-security
```

**Explicitly deferred** (separate epics, not blockers for prod): CSP nonces to replace `'unsafe-inline'`, `Cross-Origin-Opener-Policy`, `/.well-known/security.txt`, hiding `server: openresty` at the proxy.
