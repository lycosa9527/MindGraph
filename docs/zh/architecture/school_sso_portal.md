# 校外登录门户

**中文** · [English](../../architecture/school_sso_portal.md)

`/auth` 卡片在学生登录旁有一个 **校外登录** 页签。每所学校是一个适配器，拥有自己的跳转约定、门户文案和账号策略。首次成功跳转后，MindGraph 会存储 `mg_school_sso`，以便之后访问无需再次学校登录即可重新打开会话。

现有小致链接继续使用 `/loginByXz?token=`。

发给下一所学校的对接文案：[school_sso_partner_template.md](school_sso_partner_template.md)。可复制粘贴的适配器：[school_sso_adapter_template.md](school_sso_adapter_template.md)。

微信和钉钉扫码登录仍是独立系统。见 [oauth_qr_login.md](oauth_qr_login.md)。校外登录不复用 `/api/auth/oauth` 或 `oauth:state:` Redis 键。

## 添加一所学校

1. 发送对接模板，等待对方提供 OAuth 2.0 授权、token 和 userinfo 端点，以及他们签发给 MindGraph 的 `client_id` 和 `client_secret`。
2. 将 [`school_sso_adapter_template.md`](school_sso_adapter_template.md) 复制到 `services/auth/school_sso/<slug>_adapter.py`。
3. 在 [`oauth_config.py`](../../../services/auth/school_sso/oauth_config.py) 中登记该学校的 OAuth 设置。
4. 将该适配器追加到 [`registry.py`](../../../services/auth/school_sso/registry.py) 的 `_ADAPTERS`。
5. 先在 zh、再在 en 中添加 `auth.schoolSso.<slug>Name`。仅当该学校需要特殊门户文案时，才添加 toast/hint 键。
6. 添加该学校的环境变量。
7. 核验一次真实的授权往返。

每个适配器拥有跳转别名、门户 toast/hint、就绪状态、token 解析、旧账号查找，以及缺失姓名是否必须保存。OAuth 学校设置 `oauth_start=True`。共享客户端随后运行带 PKCE S256 的授权码、一次性 Redis `state`、精确 `redirect_uri`，以及服务端 token 交换。

门户列表、跳转路由、恢复 Cookie 以及前端 toast/hint 都从适配器读取。不要在 Vue 面板中硬编码新的 slug。

第三个门户选项是 **加入我们**。它不是学校适配器。点击后打开瑞士玻璃弹窗，显示已加载的登录入口模板、回调模板和联系二维码。`GET /api/auth/school-sso/schools` 返回公开的 `origin`、每所学校的 `jump_url`、`callback_url` 和 `login_mode`，以及一个 `join` 块（`jump_url_template`、`callback_url_template`，可选 `wecom_qr_url` / `mp_qr_url`）。空的二维码环境变量回退到打包的联系图片。登录页签显示这些 URL，以便学校复制 OAuth 起始和回调地址。

## 门户

| 学校 | 起始 URL | 适配器策略 |
|--------|-----------|----------------|
| 北京八一学校 | `/sso/bayi?token=` 或 `/loginByXz?token=` | 用 `BAYI_DECRYPTION_KEY` 解密小致 AES 载荷（`from`、`timestamp`、`userId`）。门户点击显示钉钉 toast。缺失姓名使用 `八一用户`，并请教师保存真实姓名。旧的 UUID 手机号仍映射到旧的八一账号。 |
| 雁南小学 | `/sso/yannan` | OAuth 2.0 授权码 + PKCE。回调 `/sso/yannan/callback`。登录页签显示登录入口和回调 URL。客户端配置完成后，**前往该校授权页** 开始授权重定向。在设置 OAuth 环境变量之前，该学校仍列为未就绪。 |

`GET /api/auth/school-sso/schools` 列出学校，包括每个适配器的 `pick_toast_key`、`pick_hint_key` 和 `login_mode`。`GET /api/auth/school-sso/resume` 从 Cookie 恢复登录。

## OAuth 2.0 学校约定

MindGraph 是机密客户端。学校是授权服务器。

1. 浏览器从我们的门户或学校平台打开 `https://www.mindspringedu.com/sso/{slug}`。
2. MindGraph 在 Redis 中存储一次性 `state` 和 PKCE verifier（`school_sso:oauth:`，10 分钟），并重定向到学校授权 URL，带上 `response_type=code`、`client_id`、精确 `redirect_uri`、`scope`、`state`、`code_challenge` 和 `code_challenge_method=S256`。
3. 学校重定向回 `https://www.mindspringedu.com/sso/{slug}/callback?code=&state=`。
4. MindGraph 消费 `state`，向 token 端点 POST `grant_type=authorization_code`、`code`、`redirect_uri`、`client_id`、`client_secret` 和 `code_verifier`。
5. MindGraph 用 `Authorization: Bearer <access_token>` GET userinfo。access token 不存储。
6. 稳定主体（`sub`，或 `userId` / `id`）开通本地账号和会话 Cookie。

向学校登记这个精确的重定向 URI：

```text
https://www.mindspringedu.com/sso/{slug}/callback
```

Userinfo 必须包含稳定的用户 id。优先 OpenID Connect `sub`；也接受 `userId`、`user_id`、`userid`、`uid`、`id`、`accountId` 和 `account_id`。显示名是 `name`、`nickname`、`preferred_username`、`realName`、`real_name`、`displayName`、`display_name`、`userName`、`username` 和 `nickName` 中第一个非空值。用户名和昵称不作为独立字段存储。接受嵌套的 `data`、`result` 或 `user` 对象。

## 雁南小学环境变量

```text
YANNAN_OAUTH_CLIENT_ID
YANNAN_OAUTH_CLIENT_SECRET
YANNAN_OAUTH_AUTHORIZE_URL
YANNAN_OAUTH_TOKEN_URL
YANNAN_OAUTH_USERINFO_URL
YANNAN_OAUTH_SCOPE=openid profile
```

学校签发 client id 和 secret。不要复用 `BAYI_DECRYPTION_KEY`。在设置这些值之前，雁南小学仍列出并显示为未就绪。

## Cookie

成功的 SSO 写入通常的 access/refresh Cookie，外加 `mg_school_sso`（`SCHOOL_SSO_COOKIE_DAYS`，默认 30）。登出和会话踢出会清除该 Cookie。

## 账号

每个学校主体通过 `school_sso_identities` 映射。学校用户 id 存储为 `subject`。选定的显示名存储在 `users.name` 和 `school_sso_identities.display_name`。新用户加入学校组织（`BAYI_DEFAULT_ORG_CODE` / `YANNAN_DEFAULT_ORG_CODE`），并在 `users.phone` 中存储合成值 `sso.<school>.<subject>`。学校 access token 不存储。
