# School SSO portal (校外登录)

**English** · [中文](../zh/architecture/school_sso_portal.md)

The `/auth` card has a **校外登录** tab next to student login. Each school is an adapter with its own jump contract, portal copy, and account policy. After the first successful jump, MindGraph stores `mg_school_sso` so a later visit can reopen the session without another school login.

Existing 小致 links keep using `/loginByXz?token=`.

Partner-facing copy for the next school: [school_sso_partner_template.md](school_sso_partner_template.md). Copy-paste adapter: [school_sso_adapter_template.md](school_sso_adapter_template.md).

WeChat and DingTalk QR login stay a separate system. See [oauth_qr_login.md](oauth_qr_login.md). School SSO does not reuse `/api/auth/oauth` or the `oauth:state:` Redis keys.

## Add a school

1. Send the partner template and wait for their OAuth 2.0 authorize, token, and userinfo endpoints, plus the `client_id` and `client_secret` they issue to MindGraph.
2. Copy [`school_sso_adapter_template.md`](school_sso_adapter_template.md) into `services/auth/school_sso/<slug>_adapter.py`.
3. Register that school's OAuth settings in [`oauth_config.py`](../../services/auth/school_sso/oauth_config.py).
4. Append that adapter to `_ADAPTERS` in [`registry.py`](../../services/auth/school_sso/registry.py).
5. Add `auth.schoolSso.<slug>Name` in zh, then en. Add a toast/hint key only when that school needs special portal copy.
6. Add the school's env knobs.
7. Verify one real authorize round trip.

Each adapter owns jump aliases, portal toast/hint, readiness, token resolve, legacy-account lookup, and whether a missing name must be saved. OAuth schools set `oauth_start=True`. The shared client then runs authorization code with PKCE S256, one-time Redis `state`, exact `redirect_uri`, and a server-side token exchange.

The portal list, jump route, resume cookie, and frontend toast/hint all read from the adapter. Do not hardcode a new slug in the Vue panel.

The third portal option is **加入我们**. It is not a school adapter. Clicking it opens a Swiss glass modal with the loaded login-entry template, callback template, and contact QRs. `GET /api/auth/school-sso/schools` returns the public `origin`, each school's `jump_url`, `callback_url`, and `login_mode`, and a `join` block (`jump_url_template`, `callback_url_template`, optional `wecom_qr_url` / `mp_qr_url`). Empty QR env vars fall back to the bundled contact images. The login tab shows those URLs so a school can copy the OAuth start and callback addresses.

## Portal

| School | Start URL | Adapter policy |
|--------|-----------|----------------|
| 北京八一学校 | `/sso/bayi?token=` or `/loginByXz?token=` | Decrypt the 小致 AES payload (`from`, `timestamp`, `userId`) with `BAYI_DECRYPTION_KEY`. Portal click shows a DingTalk toast. Missing names use `八一用户` and the teacher is asked to save a real name. Legacy UUID phones still map to the old Bayi accounts. |
| 雁南小学 | `/sso/yannan` | OAuth 2.0 authorization code + PKCE. Callback `/sso/yannan/callback`. The login tab shows the login entry and callback URL. When the client is configured, **前往该校授权页** starts the authorize redirect. Until the OAuth env is set, the school stays listed as not ready. |

`GET /api/auth/school-sso/schools` lists the schools, including each adapter's `pick_toast_key`, `pick_hint_key`, and `login_mode`. `GET /api/auth/school-sso/resume` restores login from the cookie.

## OAuth 2.0 school contract

MindGraph is the confidential client. The school is the authorization server.

1. Browser opens `https://www.mindspringedu.com/sso/{slug}` from our portal or the school platform.
2. MindGraph stores a one-time `state` and PKCE verifier in Redis (`school_sso:oauth:`, 10 minutes) and redirects to the school's authorize URL with `response_type=code`, `client_id`, exact `redirect_uri`, `scope`, `state`, `code_challenge`, and `code_challenge_method=S256`.
3. The school redirects back to `https://www.mindspringedu.com/sso/{slug}/callback?code=&state=`.
4. MindGraph consumes `state`, POSTs the token endpoint with `grant_type=authorization_code`, `code`, `redirect_uri`, `client_id`, `client_secret`, and `code_verifier`.
5. MindGraph GETs userinfo with `Authorization: Bearer <access_token>`. The access token is not stored.
6. A stable subject (`sub`, or `userId` / `id`) provisions the local account and session cookies.

Register this exact redirect URI with the school:

```text
https://www.mindspringedu.com/sso/{slug}/callback
```

Userinfo must include a stable user id. OpenID Connect `sub` is preferred; `userId`, `user_id`, `userid`, `uid`, `id`, `accountId`, and `account_id` are also accepted. The display name is the first non-empty value among `name`, `nickname`, `preferred_username`, `realName`, `real_name`, `displayName`, `display_name`, `userName`, `username`, and `nickName`. Username and nickname are not stored as separate fields. A nested `data`, `result`, or `user` object is accepted.

## 雁南小学 env

```text
YANNAN_OAUTH_CLIENT_ID
YANNAN_OAUTH_CLIENT_SECRET
YANNAN_OAUTH_AUTHORIZE_URL
YANNAN_OAUTH_TOKEN_URL
YANNAN_OAUTH_USERINFO_URL
YANNAN_OAUTH_SCOPE=openid profile
```

The school issues the client id and secret. Do not reuse `BAYI_DECRYPTION_KEY`. Until those values are set, 雁南小学 stays listed and shows as not ready.

## Cookies

Successful SSO writes the usual access/refresh cookies plus `mg_school_sso` (`SCHOOL_SSO_COOKIE_DAYS`, default 30). Logout and session kick clear that cookie.

## Accounts

Each school subject maps through `school_sso_identities`. The school user id is stored as `subject`. The chosen display name is stored on `users.name` and `school_sso_identities.display_name`. New users join the school organization (`BAYI_DEFAULT_ORG_CODE` / `YANNAN_DEFAULT_ORG_CODE`) and store a synthetic `sso.<school>.<subject>` value in `users.phone`. The school access token is not stored.
