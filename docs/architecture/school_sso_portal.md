# School SSO portal (校外登录)

The `/auth` card has a **校外登录** tab next to student login. Each school is an adapter with its own jump contract, portal copy, and account policy. After the first successful jump, MindGraph stores `mg_school_sso` so a later visit can reopen the session without another school token.

Existing 小致 links keep using `/loginByXz?token=`.

Partner-facing copy for the next school: [school_sso_partner_template.md](school_sso_partner_template.md). Copy-paste adapter: [school_sso_adapter_template.md](school_sso_adapter_template.md).

## Add a school

1. Send the partner template and wait for their jump URL, user-info API, token transport, and a test token.
2. Copy [`school_sso_adapter_template.md`](school_sso_adapter_template.md) into `services/auth/school_sso/<slug>_adapter.py`.
3. Append that adapter to `_ADAPTERS` in [`registry.py`](../../services/auth/school_sso/registry.py).
4. Add `auth.schoolSso.<slug>Name` in zh, then en. Add a toast/hint key only when that school needs special portal copy.
5. Add the school's env knobs if the adapter needs a URL, secret, or org code.
6. Verify one real jump.

Each adapter owns jump aliases, portal toast/hint, readiness, token resolve, legacy-account lookup, and whether a missing name must be saved.

The portal list, jump route, resume cookie, and frontend toast/hint all read from the adapter. Do not hardcode a new slug in the Vue panel.

The third portal option is **加入我们**. It is not a school adapter. Clicking it opens a Swiss glass modal with the loaded jump URL template and contact QRs. `GET /api/auth/school-sso/schools` returns the public `origin`, each school's `jump_url`, and a `join` block (`jump_url_template`, optional `wecom_qr_url` / `mp_qr_url`). Empty QR env vars fall back to the bundled contact images.

## Portal

| School | Jump URL | Adapter policy |
|--------|----------|----------------|
| 北京八一学校 | `/sso/bayi?token=` or `/loginByXz?token=` | Decrypt the 小致 AES payload (`from`, `timestamp`, `userId`) with `BAYI_DECRYPTION_KEY`. Portal click shows a DingTalk toast. Missing names use `八一用户` and the teacher is asked to save a real name. Legacy UUID phones still map to the old Bayi accounts. |
| 雁南小学 | `/sso/yannan?token=` | Call `YANNAN_USERINFO_URL` with that token and read a stable user id plus name/nickname. No portal toast. Until the URL is set, the school stays listed as not ready. |

`GET /api/auth/school-sso/schools` lists the schools, including each adapter's `pick_toast_key` and `pick_hint_key`. `GET /api/auth/school-sso/resume` restores login from the cookie.

## 雁南小学 contract

The school platform redirects the browser to:

```text
https://<mindgraph-host>/sso/yannan?token=<their-token>
```

MindGraph then requests user info. Default is `GET` with `Authorization: Bearer <token>`. Set `YANNAN_USERINFO_METHOD` to `POST`, or `YANNAN_USERINFO_TOKEN_MODE` to `query` or `header`, if their API expects another shape.

The JSON must include a stable user id in one of: `userId`, `user_id`, `userid`, `uid`, `id`, `accountId`. A nested `data`, `result`, or `user` object is accepted. Name fields: `name`, `realName`, `displayName`, `userName`, `nickName`.

Until `YANNAN_USERINFO_URL` is set, 雁南小学 stays listed and shows as not ready.

## Cookies

Successful SSO writes the usual access/refresh cookies plus `mg_school_sso` (`SCHOOL_SSO_COOKIE_DAYS`, default 30). Logout and session kick clear that cookie.

## Accounts

Each school subject maps through `school_sso_identities`. New users join the school organization (`BAYI_DEFAULT_ORG_CODE` / `YANNAN_DEFAULT_ORG_CODE`) and store a synthetic `sso.<school>.<subject>` value in `users.phone`.
