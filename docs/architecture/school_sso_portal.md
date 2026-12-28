# School SSO portal (校外登录)

**English** · [中文](../zh/architecture/school_sso_portal.md)

The `/auth` card has a **校外登录** tab next to student login. Bayi is a token-jump adapter. OAuth schools are saved in 组织管理 → SSO设置. Teachers enter from the school platform; the tab only shows 加入我们. After the first successful jump, MindGraph stores `mg_school_sso` so a later visit can reopen the session without another school login.

Existing 小致 links keep using `/loginByXz?token=`.

Partner-facing copy for the next school: [school_sso_partner_template.md](school_sso_partner_template.md). Setup notes: [school_sso_adapter_template.md](school_sso_adapter_template.md).

WeChat and DingTalk QR login stay a separate system. See [oauth_qr_login.md](oauth_qr_login.md). School SSO does not reuse `/api/auth/oauth` or the `oauth:state:` Redis keys.

## Add a school

1. Send the partner template and wait for their OAuth 2.0 authorize, token, and userinfo endpoints, plus the `client_id` and `client_secret` they issue to MindGraph.
2. Open 组织管理 for that school, switch to **SSO设置**, turn the toggle on, and paste the slug plus the school's authorize, token, userinfo, `client_id`, and `client_secret`.
3. Copy the generated login entry and callback URL from that tab and send them to the school to register.
4. Verify one real authorize round trip.

A leftover adapter is only needed for a school that is not OAuth, such as Bayi. OAuth clients live on the organization SSO row, not in `.env`.

Bayi owns jump aliases, readiness, token resolve, legacy-account lookup, and the name-save prompt. OAuth schools use the shared client: authorization code with PKCE S256, one-time Redis `state`, exact `redirect_uri`, and a server-side token exchange.

The portal does not list Bayi or OAuth schools. Teachers enter from the school platform. Do not hardcode a new slug in the Vue panel.

When 组织管理 → SSO设置 is on for a school, the login entry and callback URL stay on that admin tab. 校外登录 only shows 加入我们.

The remaining portal option is **加入我们**. It is not a school adapter. Clicking it opens a Swiss glass modal with the loaded login-entry template, callback template, and contact QRs. `GET /api/auth/school-sso/schools` returns the public `origin`, an empty `schools` list, and a `join` block (`jump_url_template`, `callback_url_template`, optional `wecom_qr_url` / `mp_qr_url`). Empty QR env vars fall back to the bundled contact images. The join modal shows those URL templates so a school can copy the OAuth start and callback addresses.

## Portal

| School | Start URL | Adapter policy |
|--------|-----------|----------------|
| 北京八一学校 | `/sso/bayi?token=` or `/loginByXz?token=` | Decrypt the 小致 AES payload (`from`, `timestamp`, `userId`) with `BAYI_DECRYPTION_KEY`. Missing names use `八一用户` and the teacher is asked to save a real name. Legacy UUID phones still map to the old Bayi accounts. |
| 雁南小学 | `/sso/gxzh` | OAuth 2.0 authorization code + PKCE. Public slug `gxzh` is 雁南小学 (yannan); the school registered that path. Callback `/sso/gxzh/callback`. The school is not listed on 校外登录. When the client is complete, opening `/sso/gxzh` starts the authorize redirect. |

`GET /api/auth/school-sso/schools` returns an empty `schools` list and a `join` block. `POST /api/auth/school-sso/resume` restores login from the cookie. A failed school login returns to 校外登录 without starting a resume attempt.

## SSO lock

组织管理 → **SSO设置** has **SSO锁定** under the enable toggle. The lock lives on `organizations.sso_locked`, so Bayi can be locked without an OAuth row. Login and school jumps still succeed. After the session exists, school members see the live app under a 50% grey overlay and a toast asking them to contact the administrator. They can look, cannot operate, and can still sign out. Platform admins (`superadmin`, `platform_bd`, `expert`, `regional_expert`) bypass the lock. Product APIs return 403 `organization_sso_locked`. `/api/auth/me`, logout, refresh, session-status, and school-sso resume stay open.

## OAuth 2.0 school contract

MindGraph is the confidential client. The school is the authorization server.

1. Browser opens `https://www.mindspringedu.com/sso/{slug}` from our portal or the school platform.
2. MindGraph stores a one-time `state`, organization, client ID, optional local return path and PKCE verifier in Redis (`school_sso:oauth:`, 10 minutes) and redirects to the school's authorize URL with `response_type=code`, `client_id`, exact `redirect_uri`, `scope`, `state`, `code_challenge`, and `code_challenge_method=S256`. The return path never changes the registered callback.
3. The school redirects back to `https://www.mindspringedu.com/sso/{slug}/callback?code=&state=`.
4. MindGraph consumes `state`, POSTs the token endpoint with `grant_type=authorization_code`, `code`, `redirect_uri`, `client_id`, `client_secret`, and `code_verifier`.
5. MindGraph GETs userinfo with `Authorization: Bearer <access_token>`. The access token is not stored.
6. A stable subject (`sub`, or `userId` / `id`) provisions the local account and session cookies.

Register this exact redirect URI with the school:

```text
https://www.mindspringedu.com/sso/{slug}/callback
```

Userinfo must include a stable user id. OpenID Connect `sub` is preferred; `userId`, `user_id`, `userid`, `uid`, `id`, `accountId`, and `account_id` are also accepted. The display name is the first non-empty value among `name`, `nickname`, `preferred_username`, `realName`, `real_name`, `displayName`, `display_name`, `userName`, `username`, and `nickName`. Username and nickname are not stored as separate fields. A nested `data`, `result`, or `user` object is accepted.

## 雁南小学 client

Paste the school-issued values in 组织管理 → **SSO设置** for that organization: slug `gxzh`, authorize/token/userinfo URLs, client id, and client secret. The tab shows the login entry and callback URL to send back to the school. Do not reuse `BAYI_DECRYPTION_KEY`. Until the toggle is on and the client is complete, opening `/sso/gxzh` returns the teacher to 校外登录.

## Cookies

Successful SSO writes the usual access/refresh cookies plus `mg_school_sso` (`SCHOOL_SSO_COOKIE_DAYS`, default 30 days from interactive login). A resume checks the original device, current identity, membership, active subscription and school configuration. It does not renew the remembered-login deadline or replace other devices. Logout and a kicked refresh clear the cookie. Older cookies without a device ID require one fresh school login.

## Accounts

Each organization has one OAuth identity namespace (`org_<organization_id>`), independent of its public slug. Bayi uses `bayi`. The school user ID is `subject` (at most 128 characters, never truncated). New accounts use a synthetic `sso.<namespace>.<subject>` phone; existing phones and user IDs stay unchanged. The school access token is not stored.

For the `yannan` → `gxzh` transition, save the OAuth client on the **original organization**. The first login updates a unique legacy binding for the same organization and subject in place. Conflicting bindings require manual reconciliation. Never repoint an organization to a different identity provider without first reconciling its subject IDs.
