# School SSO partner notes (send to school IT) (校外登录对接说明（发给学校技术）)

**English** · [中文](../../architecture/school_sso_partner_template.md)

Copy the entire “Send to the school” section below to school IT. Replace [School full name] and [school slug] with the real values. The school slug is lowercase English, for example `yannan`. The public domain currently used is `www.mindspringedu.com`.

Beijing Bayi School (北京八一学校) continues to use the existing 小致 jump. Do not send this letter to Bayi.

---

## Send to the school

Hello:

We are connecting [School full name] teachers so they can enter MindGraph without a separate login. We use the standard **OAuth 2.0 authorization-code flow** (Authorization Code), with **PKCE (S256)** enabled.

- Your school is the authorization server (Authorization Server)
- We are the client (Confidential Client)
- After a teacher signs in and grants consent on your side, we confirm identity and open this system

Please do not use an encrypted token, a fixed secret, or user information concatenated onto the jump URL. We integrate with the standard flow below.

### 1. Please register these two URLs first

Please register them in your school system. They must match character for character. Do not add extra parameters, and do not change them to `http`:

| Purpose | URL |
|------|------|
| Login entry | `https://www.mindspringedu.com/sso/[school slug]` |
| Callback URL `redirect_uri` | `https://www.mindspringedu.com/sso/[school slug]/callback` |

Example (Yannan Primary School, 雁南小学):

- Login entry: `https://www.mindspringedu.com/sso/yannan`
- Callback URL: `https://www.mindspringedu.com/sso/yannan/callback`

The login entry does not need a token appended. Teachers can open the login entry directly from your school platform. They can also open “School portal” (校外登录) on our login page, choose your school, and view the login entry and callback URL. After the connection is complete, they click “Open school authorization page” (前往该校授权页).

### 2. Please send us a client id and secret

Please issue a dedicated client credential pair for MindGraph:

- `client_id`
- `client_secret`

Keep `client_secret` only on both servers. Do not put it in the browser, a frontend page, or a jump URL. Please do not reuse another system’s secret.

The default requested scope is:

```text
openid profile
```

If your school must use a different `scope`, please state it in your reply.

### 3. Full login flow

1. The teacher opens the login entry  
   `https://www.mindspringedu.com/sso/[school slug]`
2. We generate a one-time `state` and a PKCE `code_verifier`, then redirect the browser to your school’s authorize URL.
3. The teacher signs in on your school’s page and grants consent.
4. Your school redirects the browser back to our callback URL, with a one-time authorization code `code` and the original `state`.
5. Our server exchanges the authorization code at your school’s token endpoint for an `access_token`.
6. Our server then uses that `access_token` to read the teacher’s identity from your school’s userinfo endpoint.
7. After identity is confirmed, the teacher enters MindGraph. After the first success, this computer remembers the login.

Throughout this process, the browser only handles redirects. `client_secret`, the authorization-code exchange, and the userinfo read all happen on our server.

### 4. Authorize URL: how we will request your school

We will redirect the browser to the authorize URL your school provides, with these query parameters:

| Parameter | Value | Notes |
|------|----|------|
| `response_type` | `code` | Fixed to the authorization-code flow |
| `client_id` | The client id your school issues to us | |
| `redirect_uri` | The callback URL registered above | Must match exactly |
| `scope` | Default `openid profile` | |
| `state` | One-time random string | Please return it unchanged |
| `code_challenge` | PKCE challenge | |
| `code_challenge_method` | `S256` | Please verify per RFC 7636 |

Example:

```text
https://[school authorize URL]
  ?response_type=code
  &client_id=[client_id]
  &redirect_uri=https%3A%2F%2Fwww.mindspringedu.com%2Fsso%2F[school slug]%2Fcallback
  &scope=openid%20profile
  &state=[one-time state]
  &code_challenge=[S256 challenge]
  &code_challenge_method=S256
```

Please verify:

- `client_id` is valid
- `redirect_uri` matches the registered value exactly
- `response_type=code`
- `code_challenge_method=S256`
- `state` is stored unchanged and returned unchanged on the callback

After the teacher consents, please redirect back to:

```text
https://www.mindspringedu.com/sso/[school slug]/callback?code=[one-time authorization code]&state=[original state]
```

If the teacher denies consent, or the request is invalid, please redirect back to:

```text
https://www.mindspringedu.com/sso/[school slug]/callback?error=access_denied&state=[original state]
```

Please do not attach a user id, name, or access_token on the callback URL.

### 5. Token URL: how our server will exchange the code

After the teacher returns to our system, our server immediately requests your school’s token endpoint.

- Method: `POST`
- `Content-Type: application/x-www-form-urlencoded`
- `Accept: application/json`

Form fields:

| Field | Value |
|------|----|
| `grant_type` | `authorization_code` |
| `code` | The one-time authorization code from the callback |
| `redirect_uri` | The same callback URL as in the authorize request |
| `client_id` | The client id your school issues to us |
| `client_secret` | The client secret your school issues to us |
| `code_verifier` | The PKCE original for this login |

Please verify:

- The authorization code exists, is unexpired, and has not been used
- The authorization code belongs to this `client_id`
- `redirect_uri` matches the original authorize request
- `code_verifier` after S256 equals the original `code_challenge`
- `client_secret` is correct

On success, please return JSON that includes at least:

```json
{
  "access_token": "one-time access token",
  "token_type": "Bearer",
  "expires_in": 300
}
```

On failure, please return standard OAuth error JSON, for example:

```json
{
  "error": "invalid_grant",
  "error_description": "authorization code is invalid or expired"
}
```

Please do not return failure content with HTTP 200. Authorization codes should be short-lived and become invalid after one use. A lifetime of no more than 5 minutes is recommended.

### 6. Userinfo URL: how our server will read the teacher’s identity

After a successful token exchange, our server requests your school’s userinfo endpoint.

- Method: `GET`
- Request headers:

```text
Accept: application/json
Authorization: Bearer [access_token]
```

Please verify the access_token. If it is invalid, expired, or does not belong to the current client, please return 401 and do not return user information.

On success, please return JSON that includes at least:

- **Stable user id**: the same for the same person every time. For OpenID Connect, please use `sub`. `userId`, `user_id`, `userid`, `uid`, `id`, `accountId`, and `account_id` are also accepted.
- **Name or nickname**: used for display. We store only one display name, taking the first non-empty value in this order: `name`, `nickname`, `preferred_username`, `realName`, `real_name`, `displayName`, `display_name`, `userName`, `username`, `nickName`. If both a name and a nickname are returned, `name` is preferred.

Recommended example:

```json
{
  "sub": "12345",
  "name": "张老师"
}
```

Also acceptable:

```json
{
  "userId": "12345",
  "realName": "张老师"
}
```

A nested `data`, `result`, or `user` wrapper is also acceptable:

```json
{
  "code": 0,
  "data": {
    "userId": "12345",
    "realName": "张老师"
  }
}
```

Please do not use a changing nickname, the last four digits of a phone number, or a temporary session id as the user id. Without a stable user id, we cannot create a reliable account.

### 7. Security requirements

Please also do all of the following:

1. All three endpoints use HTTPS.
2. The callback URL must match exactly. Prefix matching or freely appended parameters are not accepted.
3. Return `state` unchanged, to prevent forged callbacks.
4. PKCE S256 must be verified.
5. Authorization codes are single-use.
6. `client_secret` is used only for server-to-server token requests.
7. The access_token is used only to read the currently authorized teacher’s information.
8. The userinfo endpoint returns only the teacher that corresponds to the current token. Do not look up other people arbitrarily by user id.

We will not store your school’s access_token. We store only the stable user id and one display name, so we can recognize which teacher is signing in again. Username and nickname are not stored as two separate fields.

### 8. Please reply with these items

Please send us, in one reply:

1. The full HTTPS URL of the authorize endpoint `authorize`
2. The full HTTPS URL of the token endpoint `token`
3. The full HTTPS URL of the userinfo endpoint `userinfo`
4. The `client_id` issued to MindGraph
5. The `client_secret` issued to MindGraph
6. The `scope` actually used (if it is not `openid profile`)
7. A userinfo JSON example, or field notes
8. A test account, so both sides can complete one authorization
9. Technical contact name, phone, or WeChat

After we receive this, we will configure the login entry and run one full integration test with your school.

### 9. Please confirm these together during integration

1. Your school has registered the login entry and the callback URL.
2. After opening the login entry, the browser can reach your school’s authorization page.
3. After the teacher signs in and consents, they can return to our callback URL.
4. Our server can exchange for an `access_token`.
5. The userinfo endpoint can return a stable user id and a name.
6. When the same teacher enters a second time, they are still recognized as the same person.
7. A wrong `redirect_uri`, an expired authorization code, and a wrong secret are all rejected by your school.

After the first successful authorization, we remember this computer. Later, when the teacher opens the site again, they generally do not need to sign in again.

If the only option is a jump from your school, and you cannot provide an authorize URL, a token URL, and a userinfo endpoint, we cannot confirm which teacher is currently signed in, and we cannot provide reliable login-free access.

If field names or scope do not match the text above exactly, please send the API notes first. We will integrate against what your school actually returns.

---

## What we do after we receive the reply

1. Copy the adapter in [`school_sso_adapter_template.md`](../../architecture/school_sso_adapter_template.md), and fill in that school’s slug and name.
2. Register that school’s OAuth settings in `oauth_config.py`, and append it to `_ADAPTERS` in `registry.py`.
3. Add the school name in `zh/auth.ts`; add a toast/hint key only when special copy is needed.
4. Write that school’s `client_id`, `client_secret`, three HTTPS URLs, and organization code into `.env`.
5. Ask the other side to register the callback `https://www.mindspringedu.com/sso/[school slug]/callback`, then run one full authorization from `/sso/[school slug]`.
