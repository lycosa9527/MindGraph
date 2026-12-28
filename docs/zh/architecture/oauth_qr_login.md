# OAuth 扫码登录（微信 + 钉钉）

**中文** · [English](../../architecture/oauth_qr_login.md)

MindGraph 支持 **微信开放平台 网站应用** 和 **钉钉 OAuth 2.0 扫码登录**，供终端用户登录。这与 Gewe（管理员微信机器人）以及 MindBot 配对码绑定是分开的。

## 功能开关

| 变量 | 默认值 | 用途 |
|----------|---------|---------|
| `FEATURE_WECHAT_LOGIN` | **`False`** | 微信扫码登录/绑定。微信开放平台只允许 **一个** 回调域名 — 仅在生产启用 |
| `FEATURE_DINGTALK_LOGIN` | **`False`** | 钉钉扫码登录/绑定（按学校 AppKey/Secret）。在生产启用。 |
| `WECHAT_OAUTH_APP_ID` | *（空）* | 全局微信 网站应用 AppID — 微信开启时必填 |
| `WECHAT_OAUTH_APP_SECRET` | *（空）* | 全局微信 AppSecret |

微信登录是 **全平台** 的：`FEATURE_WECHAT_LOGIN` 加上 AppID/Secret。它不是按学校设置。钉钉在学校于 `FEATURE_DINGTALK_LOGIN` 下添加 AppKey/Secret 之前保持关闭。公开开关 API 暴露 `feature_wechat_login` 和 `feature_dingtalk_login`。任一开关开启时，共享的 `/providers` 和 `/links` 保持可用。生产仅在 `FEATURE_WECHAT_LOGIN=True` 时校验微信密钥（未设置则警告；只设置 AppID/Secret 之一则失败）。残留的 `FEATURE_OAUTH_LOGIN` 会被忽略（启动警告）— 请从 `.env` 删除。

## 官方 API 参考

对照这些文档核对实现（**不要**使用旧版钉钉 `oapi.dingtalk.com` / `ddLogin.js` 0.0.5）：

| 提供方 | 官方文档 | MindGraph 用法 |
|----------|---------------|-----------------|
| 微信 网站应用 | [网站应用微信登录](https://developers.weixin.qq.com/doc/oplatform/Website_App/WeChat_Login/Wechat_Login.html) | `wxLogin.js`，scope `snsapi_login`，回调 `?code=&state=` |
| 微信 UnionID | [授权后接口 UnionID](https://developers.weixin.qq.com/doc/oplatform/Website_App/WeChat_Login/Authorized_Interface_Calling_UnionID.html) | 将 `unionid`（回退 `openid`）存入 `oauth_user_links` |
| 钉钉 OAuth 2.0 | [统一授权登录第三方网站](https://developers.dingtalk.com/document/app/use-dingtalk-account-to-log-on-to-third-party-websites-1) | `ddlogin.js` 0.21.0，`DTFrameLogin`，`prompt: "consent"` |
| 钉钉用户 token | [获取用户 token (userAccessToken)](https://open.dingtalk.com/document/development/obtain-user-token) | 用 `authCode` **立即** `POST api.dingtalk.com/v1.0/oauth2/userAccessToken` |
| 钉钉资料 | [获取用户通讯录个人信息](https://open.dingtalk.com/document/orgapp/tutorial-obtaining-user-personal-information) | `GET contact/users/me` → `unionId` |
| 钉钉企业 scope | [获取登录用户的访问凭证](https://open.dingtalk.com/document/development/obtain-identity-credentials) | 设置了 `dingtalk_corp_id` 时：scope `openid corpid`，校验 token 响应中的 `corpId` |

### 端到端流程（与官方嵌入 + 服务端交换一致）

```mermaid
flowchart LR
  subgraph wechat [WeChat official flow]
    W1[WxLogin iframe] --> W2["redirect ?code=&state="]
    W2 --> W3[GET /oauth/wechat/callback]
    W3 --> W4[sns/oauth2/access_token]
  end
  subgraph dingtalk [DingTalk official flow]
    D1[DTFrameLogin iframe] --> D2[successCb authCode]
    D2 --> D3[POST /oauth/dingtalk/complete]
    D3 --> D4[userAccessToken + contact/users/me]
  end
  W4 --> Link[oauth_user_links lookup]
  D4 --> Link
  Link --> Session[JWT cookies]
```

## 登录行为

- **仅预绑定用户** — 在微信侧扫码成功，但 MindGraph 返回 `oauth_not_linked`，并且 **不会创建账号**。教师先用密码登录，然后 **账户 → 账户绑定 → 绑定微信**。在该行存在（或管理员预绑定）之前，登录保持阻断。
- **登录 UI** — 登录弹窗：忘记密码 \| 验证码登录 / **微信登录** → 微信二维码（`feature_wechat_login` 为 false 时隐藏）。面板请用户扫码；没有绑定行的扫码之后，`oauth_not_linked` 以 toast 出现。
- **组织上下文** — 微信登录不需要邀请码；绑定账号在扫码后解析。钉钉扫码登录仍需要 `?invite=` 或注册表单邀请码。
- **回调 Cookie** — 微信 GET 回调在返回的 `RedirectResponse` 上设置 JWT Cookie（与 Word 嵌入鉴权相同模式）。`WxLogin` 使用 `self_redirect: false`，以便顶层窗口跟随该重定向。
- **学校主机** — 微信仍回调到 `EXTERNAL_BASE_URL`。在 `yannan.mindspringedu.com` 上开始的扫码会把该源存入 OAuth state。www 回调签发一次性票据，并重定向到 `https://yannan.mindspringedu.com/api/auth/oauth/handoff?ticket=…`，由该地址设置学校主机 Cookie。

## 账号绑定（三个提供方）

| 提供方 | 机制 | 用途 |
|----------|-----------|---------|
| MindBot | 配对码（`DingTalkPairModal`） | 通过机器人将图示保存到钉钉 |
| 微信 | OAuth 绑定（`GET /oauth/wechat/bind/start`） | 扫码登录 MindGraph |
| 钉钉 | OAuth 绑定（`POST /oauth/dingtalk/bind/complete`） | 扫码登录 MindGraph |

## 管理 UI（组织管理）

**钉钉 AppKey / AppSecret / CorpId** 位于 **组织管理 → 编辑学校 → 其他设置**（常规页签）。微信状态（AppID + 回调）在此向运维展示，但不是学校开关 — 凭据留在服务器 `.env`。保存 **其他设置** 会持久化钉钉组织字段。

## 数据模型

- **`organization_oauth_configs`** — 按组织的钉钉 AppKey/Secret 以及可选的 `dingtalk_corp_id`。
- **`oauth_user_links`** — 将 `(org_id, provider, external_id)` 映射到 `user_id`。存储微信 `unionid` 和钉钉 `unionId`。

## API 路由（`/api/auth/oauth`）

| 路由 | 鉴权 | 用途 |
|-------|------|---------|
| `GET /providers` | 公开 | 已启用的提供方；钉钉需要 `?invite=` |
| `GET /wechat/start`, `/wechat/callback` | 公开 / 重定向 | 微信登录 |
| `GET /dingtalk/start`, `POST /dingtalk/complete` | 公开 | 钉钉登录（优先 JS `authCode` POST） |
| `GET /links`, `DELETE /links/{provider}` | 会话 | 自助绑定状态 / 解绑（`wechat_enabled` 为全平台） |
| `GET /wechat/bind/start`, `/wechat/bind/callback` | 会话 | 微信自助绑定 |
| `GET /dingtalk/bind/start`, `POST /dingtalk/bind/complete` | 会话 | 钉钉自助绑定 |

管理：`GET/PUT /api/auth/admin/organizations/{id}/oauth-config`。

## 回调 URL

在外部控制台配置（钉钉要求 URL **精确**匹配）：

- 微信 **授权回调域**：仅生产域名（例如 `mindgraph.example.com`）
- 微信重定向：`https://{domain}/api/auth/oauth/wechat/callback`
- 钉钉 **钉钉登录与分享**：`https://{domain}/api/auth/oauth/dingtalk/callback`

## 安全

- Redis OAuth `state` — 10 分钟 TTL，一次性使用（与微信 `code` 有效期一致）。
- 匿名微信/钉钉登录回调绑定 `system_bootstrap` RLS（与 `/api/auth/login` 相同），以便 `resolve_login_user` 能加载已绑定的 `users` 行。否则，默认拒绝的 RLS 会找到链接然后返回 `oauth_not_linked`（`user missing`）。
- 钉钉 `authCode` — 收到后立即交换；没有重试队列。
- 设置了 `dingtalk_corp_id` 时，校验 token 响应中的 `corpId`（不匹配则为 `oauth_corp_mismatch`）。
- 生产守卫在启用 OAuth 但没有 HTTPS `EXTERNAL_BASE_URL` 时发出警告。
- CSP 必须允许官方控件主机，否则绑定/登录弹窗无法加载二维码
  （[`oauth_csp.py`](../../../services/auth/oauth/oauth_csp.py)，HTTP 头 + Vite `index.html` meta）：
  - 微信父页：`script-src` `res.wx.qq.com`，`frame-src` `open.weixin.qq.com`，
    `connect-src` `open.weixin.qq.com` + `long.open.weixin.qq.com`（二维码 uuid 轮询）
  - 钉钉：`script-src` `g.alicdn.com`，`frame-src` / `connect-src` `login.dingtalk.com`
  - 未列入：企业微信 `open.work.weixin.qq.com`，公众号 `mp.weixin.qq.com`，网页微信 `wx.qq.com`

## 运维清单

### 微信（MindGraph 运维，一次）

1. 在 [open.weixin.qq.com](https://open.weixin.qq.com) 注册 **网站应用** — 见 [Wechat_Login](https://developers.weixin.qq.com/doc/oplatform/Website_App/WeChat_Login/Wechat_Login.html)。
2. 将 **授权回调域** 设为生产域名。
3. 仅在 **生产** 服务器上设置 `FEATURE_WECHAT_LOGIN=True` 以及 `WECHAT_OAUTH_APP_ID` / `WECHAT_OAUTH_APP_SECRET`。
4. 重启应用。此后每所学校都可以使用微信绑定/登录。本地/开发保持两个开关为 `False`。生产需要学校钉钉扫码时，设置 `FEATURE_DINGTALK_LOGIN=True`。

### 钉钉（按学校，与学校 IT 一起）

1. 在生产服务器 `.env` 设置 `FEATURE_DINGTALK_LOGIN=True`（默认关闭）。
2. 创建带 **登录第三方网站 / 扫码登录** 的 **企业内部应用** — 见 [钉钉 OAuth 文档](https://developers.dingtalk.com/document/app/use-dingtalk-account-to-log-on-to-third-party-websites-1)。
3. 在 **钉钉登录与分享** 中，将重定向 URL 设为上面的钉钉回调（**精确匹配**）。
4. 申请 **个人权限**：`permission-open_app_api_base`、`Contact.User.Read`（若存储 `mobile`，再加 个人手机号信息权限）。
5. 向 MindGraph 管理员提供 AppKey、AppSecret，以及可选的 CorpId。
6. 在 **组织管理 → 其他设置 → 扫码登录** 中填入凭据并启用钉钉登录。

## 代码 ↔ 官方文档审计（已在仓库中核对）

| 官方要求 | 文档来源 | 代码位置 | 状态 |
|---------------------|------------|---------------|--------|
| WxLogin.js 来自 `res.wx.qq.com` + iframe `open.weixin.qq.com` + 轮询 `long.open.weixin.qq.com` | [Wechat_Login](https://developers.weixin.qq.com/doc/oplatform/Website_App/WeChat_Login/Wechat_Login.html) | CSP `oauth_csp.py` + Vite `index.html` | 一致 |
| WxLogin + `snsapi_login` + `self_redirect: false` | [Wechat_Login](https://developers.weixin.qq.com/doc/oplatform/Website_App/WeChat_Login/Wechat_Login.html) | `useOAuthQrLogin.ts`（`wxLogin.js`，官方默认顶层窗口跳转） | 一致 |
| 回调 `?code=&state=` | 微信文档 | `router.py` `wechat_oauth/callback` | 一致 |
| `GET sns/oauth2/access_token` | 微信文档 | `wechat_oauth_client.py` | 一致 |
| 存储 `unionid`（回退 `openid`） | [UnionID 文档](https://developers.weixin.qq.com/doc/oplatform/Website_App/WeChat_Login/Authorized_Interface_Calling_UnionID.html) | `WechatOauthClient.resolve_external_id` | 一致 |
| `ddlogin.js` 0.21.0 + `DTFrameLogin` | [钉钉教程](https://open.dingtalk.com/document/orgapp/tutorial-obtaining-user-personal-information) | `useOAuthQrLogin.ts` | 一致 |
| 需要 `prompt: "consent"` | 钉钉 OAuth 文档 | `useOAuthQrLogin.ts` | 一致 |
| JS 回调返回 `authCode`（不是 `code`） | 钉钉文档 | `useOAuthQrLogin.ts` → POST `/dingtalk/complete` | 一致 |
| `POST …/oauth2/userAccessToken` 请求体 `{ clientId, clientSecret, code, grantType }` | [userAccessToken](https://open.dingtalk.com/document/development/obtain-user-token) | `dingtalk_oauth_client.py` | 一致 |
| `GET contact/users/me` + `x-acs-dingtalk-access-token` | 钉钉文档 | `dingtalk_oauth_client.py` | 一致 |
| 存储钉钉 `unionId` | 钉钉文档 | `oauth_login_service.exchange_dingtalk_identity` | 一致 |
| iframe 嵌入仅 `scope: openid`（不是 `openid corpid`） | 钉钉教程 | `oauth_login_service._dingtalk_scope_for_config` | 一致（已修复） |
| 不使用旧版 `oapi.dingtalk.com` OAuth | — | OAuth 模块仅使用 `api.dingtalk.com` | 一致 |
| State TTL 10 分钟（微信 code 有效期） | 微信文档 | `oauth_constants.OAUTH_STATE_TTL_SECONDS = 600` | 一致 |

回归测试：`tests/test_oauth_official_alignment.py`、`tests/test_oauth_login.py`。

## 错误处理与用户通知

后端通过重定向（`/auth?error=…`）以及 POST complete 端点上的 JSON `detail` 暴露稳定的 `oauth_*` 代码。内部客户端代码（`wechat_exchange_failed` 等）在到达客户端之前由 `normalize_oauth_error_code()` 规范化。

| 代码 | 含义 | 前端 toast |
|------|---------|----------------|
| `oauth_not_linked` | 扫码成功但没有 `oauth_user_links` 行 — 扫码登录从不创建账号 | 错误 toast + 登录表单提示 — 先在账户绑定中绑定 |
| `oauth_already_bound` | 该用户已绑定另一个微信/钉钉 | 警告 — 先解绑 |
| `oauth_external_taken` | 该身份已绑定到另一个用户 | 警告 |
| `oauth_invalid_code` | 微信 `40029` / `40163` / `41008` — `code` 过期或已使用 | 错误 — 重新扫码 |
| `oauth_rate_limited` | 微信 `-1` / `45009` / `45011` | 错误 — 等待后重试 |
| `oauth_misconfigured` | 微信 `40013` / `40125` 或缺少 AppID/Secret | 错误 — 管理员 |
| `oauth_invalid_state` | Redis state 过期或无效 | 错误 — 重新扫码 |
| `oauth_corp_mismatch` | 钉钉 corpId ≠ 学校配置 | 错误 |
| `oauth_exchange_failed` | Token/userinfo 交换失败 | 错误 |
| `oauth_disabled` | 功能关闭，或该学校未启用钉钉 | 错误 |

来自 [全局错误码](https://developers.weixin.qq.com/doc/oplatform/developers/errCode/) 的微信 `errcode` / `errmsg` / `rid` 会记在后端日志（`WeChat sns/oauth2/access_token failed errcode=…`）。只有网站登录子集映射到 toast。

前端：`App.vue` 中的 `useOAuthRouteFeedback` 处理 `/auth?error=…`（登录）以及 `/?error=…` / `/?oauth_bind=wechat|dingtalk`（绑定）；`useOAuthQrLogin.ts` 处理钉钉 JS POST 和二维码启动失败。共享映射在 `oauthLoginUi.ts`。toast 之后会去掉查询参数。

**说明：** MindBot 机器人/媒体仍使用 `oapi.dingtalk.com` — 那是单独的钉钉 OpenAPI 功能，不是 OAuth 扫码登录。

## 相关文档

- MindBot 配对绑定：[`dingtalk_account_binding.md`](dingtalk_account_binding.md)
- 生产发布：[`production_security_deploy.md`](production_security_deploy.md)
