# 校外登录对接说明（发给学校技术）

**中文** · [English](../../en/architecture/school_sso_partner_template.md)

把下面「发给对方」整段复制给学校技术即可。把【学校全称】【学校简称】换成实际值。学校简称用小写英文，例如 `yannan`。当前对外域名固定用 `www.mindspringedu.com`。

北京八一学校继续走小致原有跳转，不要把这份说明发给八一。

---

## 发给对方

老师您好：

我们这边对接【学校全称】老师免登录进入 MindGraph，采用通行的 **OAuth 2.0 授权码模式**（Authorization Code），并启用 **PKCE（S256）**。

- 贵校是授权服务器（Authorization Server）
- 我们是客户端（Confidential Client）
- 老师在贵校完成登录和授权后，我们确认身份并打开本系统

请不要使用加密 token、固定密钥或把用户信息直接拼在跳转地址上。我们按下面的标准流程对接。

### 1. 请先登记这两个地址

请在贵校系统里登记，必须一字不差，不要加多余参数，不要改成 `http`：

| 用途 | 地址 |
|------|------|
| 登录入口 | `https://www.mindspringedu.com/sso/【学校简称】` |
| 回调地址 `redirect_uri` | `https://www.mindspringedu.com/sso/【学校简称】/callback` |

示例（雁南小学）：

- 登录入口：`https://www.mindspringedu.com/sso/yannan`
- 回调地址：`https://www.mindspringedu.com/sso/yannan/callback`

登录入口不需要拼接 token。老师可以从贵校平台直接打开登录入口。也可以打开我们登录页的「校外登录」，选择贵校后查看登录入口和回调地址；对接完成后，再点击「前往该校授权页」。

### 2. 请发给我们客户端编号和密钥

请为 MindGraph 单独发放一组客户端凭证：

- `client_id`
- `client_secret`

`client_secret` 只放在双方服务器上，不要放到浏览器、前端页面或跳转地址里。请不要复用其他系统的密钥。

默认申请的权限范围是：

```text
openid profile
```

如果贵校必须使用其他 `scope`，请在回复里写明。

### 3. 完整登录流程

1. 老师打开登录入口  
   `https://www.mindspringedu.com/sso/【学校简称】`
2. 我们生成一次性 `state` 和 PKCE `code_verifier`，然后把浏览器重定向到贵校授权地址。
3. 老师在贵校页面登录并同意授权。
4. 贵校把浏览器跳回我们的回调地址，并带上一次性授权码 `code` 和原样 `state`。
5. 我们的服务器用授权码向贵校令牌接口换取 `access_token`。
6. 我们的服务器再用这个 `access_token` 向贵校用户信息接口读取老师身份。
7. 确认身份后，老师进入 MindGraph。第一次成功后，这台电脑会记住登录。

整个过程中，浏览器只负责跳转。`client_secret`、授权码兑换和用户信息读取都在我们服务器完成。

### 4. 授权地址：我们会这样请求贵校

我们会把浏览器重定向到贵校提供的授权地址，并带上这些查询参数：

| 参数 | 值 | 说明 |
|------|----|------|
| `response_type` | `code` | 固定为授权码模式 |
| `client_id` | 贵校发给我们的客户端编号 | |
| `redirect_uri` | 上面登记的回调地址 | 必须完全一致 |
| `scope` | 默认 `openid profile` | |
| `state` | 一次性随机串 | 请原样带回 |
| `code_challenge` | PKCE 挑战值 | |
| `code_challenge_method` | `S256` | 请按 RFC 7636 校验 |

示例：

```text
https://【贵校授权地址】
  ?response_type=code
  &client_id=【client_id】
  &redirect_uri=https%3A%2F%2Fwww.mindspringedu.com%2Fsso%2F【学校简称】%2Fcallback
  &scope=openid%20profile
  &state=【一次性state】
  &code_challenge=【S256挑战值】
  &code_challenge_method=S256
```

请校验：

- `client_id` 有效
- `redirect_uri` 与登记值完全一致
- `response_type=code`
- `code_challenge_method=S256`
- `state` 原样保存，回调时原样返回

老师同意后，请跳回：

```text
https://www.mindspringedu.com/sso/【学校简称】/callback?code=【一次性授权码】&state=【原样state】
```

如果老师拒绝授权，或请求不合法，请跳回：

```text
https://www.mindspringedu.com/sso/【学校简称】/callback?error=access_denied&state=【原样state】
```

请不要在回调地址上附带用户 id、姓名或 access_token。

### 5. 令牌地址：我们服务器会这样换票

老师回到我们系统后，我们的服务器会立刻请求贵校令牌接口。

- 方法：`POST`
- `Content-Type: application/x-www-form-urlencoded`
- `Accept: application/json`

表单字段：

| 字段 | 值 |
|------|----|
| `grant_type` | `authorization_code` |
| `code` | 回调里的一次性授权码 |
| `redirect_uri` | 与授权请求相同的回调地址 |
| `client_id` | 贵校发给我们的客户端编号 |
| `client_secret` | 贵校发给我们的客户端密钥 |
| `code_verifier` | 本次登录的 PKCE 原文 |

请校验：

- 授权码存在、未过期、未使用过
- 授权码属于这个 `client_id`
- `redirect_uri` 与当初授权请求一致
- `code_verifier` 经过 S256 后等于当初的 `code_challenge`
- `client_secret` 正确

成功时请返回 JSON，至少包含：

```json
{
  "access_token": "一次性访问令牌",
  "token_type": "Bearer",
  "expires_in": 300
}
```

失败时请返回标准 OAuth 错误 JSON，例如：

```json
{
  "error": "invalid_grant",
  "error_description": "authorization code is invalid or expired"
}
```

请不要用 HTTP 200 返回失败内容。授权码请短时有效，并且用一次就失效。建议有效期不超过 5 分钟。

### 6. 用户信息地址：我们服务器会这样读取老师身份

换票成功后，我们的服务器会请求贵校用户信息接口。

- 方法：`GET`
- 请求头：

```text
Accept: application/json
Authorization: Bearer 【access_token】
```

请校验 access_token。无效、过期或不属于当前客户端时，请返回 401，不要返回用户信息。

成功时请返回 JSON，至少包含：

- **稳定用户 id**：同一个人每次都一样。OpenID Connect 请用 `sub`。也可以用 `userId`、`user_id`、`userid`、`uid`、`id`、`accountId`、`account_id`。
- **姓名或昵称**：用于显示。我们只保存一个显示名，按这个顺序取第一个非空值：`name`、`nickname`、`preferred_username`、`realName`、`real_name`、`displayName`、`display_name`、`userName`、`username`、`nickName`。如果同时返回姓名和昵称，会优先使用 `name`。

推荐示例：

```json
{
  "sub": "12345",
  "name": "张老师"
}
```

也可以：

```json
{
  "userId": "12345",
  "realName": "张老师"
}
```

如果外面再包一层 `data`、`result` 或 `user` 也可以：

```json
{
  "code": 0,
  "data": {
    "userId": "12345",
    "realName": "张老师"
  }
}
```

请不要用会变化的昵称、手机号后四位或临时会话号当作用户 id。没有稳定用户 id 时，我们无法建立可靠账号。

### 7. 安全要求

请同时做到：

1. 三个接口都使用 HTTPS。
2. 回调地址必须精确匹配，不接受前缀匹配或随意追加参数。
3. `state` 原样返回，用于防止伪造回调。
4. 必须校验 PKCE S256。
5. 授权码一次性使用。
6. `client_secret` 只用于服务器之间的令牌请求。
7. access_token 只用于读取当前授权老师的信息。
8. 用户信息接口只返回当前 token 对应的老师，不要凭用户 id 任意查询其他人。

我们这边不会保存贵校的 access_token。我们只保存稳定用户 id 和一个显示姓名，用来识别是哪位老师再次登录。用户名和昵称不会分成两个字段分别保存。

### 8. 请回复我们这些内容

请一次性发给我们：

1. 授权地址 `authorize` 的完整 HTTPS URL
2. 令牌地址 `token` 的完整 HTTPS URL
3. 用户信息地址 `userinfo` 的完整 HTTPS URL
4. 发给 MindGraph 的 `client_id`
5. 发给 MindGraph 的 `client_secret`
6. 实际使用的 `scope`（如果不是 `openid profile`）
7. 用户信息 JSON 示例，或字段说明
8. 一个测试账号，方便双方走通一次授权
9. 技术联系人姓名、电话或微信

收到后，我们会配置登录入口，并和贵校一起做一次完整联调。

### 9. 联调时请一起确认

1. 贵校已登记登录入口和回调地址。
2. 打开登录入口后，浏览器能进入贵校授权页。
3. 老师登录并同意后，能回到我们的回调地址。
4. 我们服务器能换到 `access_token`。
5. 用户信息接口能返回稳定用户 id 和姓名。
6. 同一位老师第二次进入时，仍识别为同一个人。
7. 错误的 `redirect_uri`、过期授权码、错误密钥都会被贵校拒绝。

第一次授权成功后，我们会记住这台电脑。之后老师再打开，一般不用重新登录。

如果只能从贵校跳转过来，但不能提供授权地址、令牌地址和用户信息接口，我们无法确认当前登录的是哪位老师，也就做不到可靠免登录。

如有字段名或 scope 与上文不完全一致，请先发接口说明，我们按贵校实际返回联调。

---

## 我们这边收到回复后要做的事

1. 复制 [`school_sso_adapter_template.md`](school_sso_adapter_template.md) 里的 adapter，填该校 slug 和名称。
2. 在 `oauth_config.py` 登记该校 OAuth 配置，并追加到 `registry.py` 的 `_ADAPTERS`。
3. 在 `zh/auth.ts` 增加学校名称；需要特殊提示时再加 toast/hint key。
4. 在 `.env` 写入该校 `client_id`、`client_secret`、三个 HTTPS 地址和组织代码。
5. 请对方登记回调 `https://www.mindspringedu.com/sso/【学校简称】/callback`，然后从 `/sso/【学校简称】` 走一次完整授权。
