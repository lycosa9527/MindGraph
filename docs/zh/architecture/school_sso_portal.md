# 校外登录门户

**中文** · [English](../../architecture/school_sso_portal.md)

`/auth` 卡片在学生登录旁有一个 **校外登录** 页签。八一是 token 跳转适配器。OAuth 学校保存在组织管理 → SSO设置。教师从学校平台进入，该页签只显示加入我们。首次成功跳转后，MindGraph 会存储 `mg_school_sso`，以便之后访问无需再次学校登录即可重新打开会话。

现有小致链接继续使用 `/loginByXz?token=`。

发给下一所学校的对接文案：[school_sso_partner_template.md](school_sso_partner_template.md)。配置说明：[school_sso_adapter_template.md](school_sso_adapter_template.md)。

微信和钉钉扫码登录仍是独立系统。见 [oauth_qr_login.md](oauth_qr_login.md)。校外登录不复用 `/api/auth/oauth` 或 `oauth:state:` Redis 键。

## 添加一所学校

1. 发送对接模板，等待对方提供 OAuth 2.0 授权、token 和 userinfo 端点，以及他们签发给 MindGraph 的 `client_id` 和 `client_secret`。
2. 打开该学校的组织管理，进入 **SSO设置**，打开开关，粘贴 slug 以及学校提供的授权、token、userinfo、`client_id` 和 `client_secret`。
3. 从该页签复制自动生成的登录入口和回调地址，发给学校登记。
4. 核验一次真实的授权往返。

只有非 OAuth 学校（例如八一）才需要遗留适配器。OAuth 客户端保存在组织 SSO 记录中，不写在 `.env`。

八一拥有跳转别名、就绪状态、token 解析、旧账号查找，以及缺失姓名提示。OAuth 学校走共享客户端：带 PKCE S256 的授权码、一次性 Redis `state`、精确 `redirect_uri`，以及服务端 token 交换。

门户不列出八一适配器和已打开 SSO 的组织。教师从学校平台进入。不要在 Vue 面板中硬编码新的 slug。

组织管理 → SSO设置 打开后，登录入口和回调地址留在该管理页。校外登录只显示加入我们。

剩下的门户选项是 **加入我们**。它不是学校适配器。点击后打开瑞士玻璃弹窗，显示已加载的登录入口模板、回调模板和联系二维码。`GET /api/auth/school-sso/schools` 返回公开的 `origin`、空的 `schools` 列表，以及一个 `join` 块（`jump_url_template`、`callback_url_template`，可选 `wecom_qr_url` / `mp_qr_url`）。空的二维码环境变量回退到打包的联系图片。加入我们弹窗显示这些 URL 模板，以便学校复制 OAuth 起始和回调地址。

## 门户

| 学校 | 起始 URL | 适配器策略 |
|--------|-----------|----------------|
| 北京八一学校 | `/sso/bayi?token=` 或 `/loginByXz?token=` | 用 `BAYI_DECRYPTION_KEY` 解密小致 AES 载荷（`from`、`timestamp`、`userId`）。缺失姓名使用 `八一用户`，并请教师保存真实姓名。旧的 UUID 手机号仍映射到旧的八一账号。 |
| 雁南小学 | `/sso/gxzh` | OAuth 2.0 授权码 + PKCE。公开 slug `gxzh` 即雁南小学（yannan），学校按该路径登记。回调 `/sso/gxzh/callback`。校外登录不列出这所学校。客户端配齐后，打开 `/sso/gxzh` 开始授权重定向。 |

`GET /api/auth/school-sso/schools` 返回空的 `schools` 列表和 `join` 块。`POST /api/auth/school-sso/resume` 从 Cookie 恢复登录。校外登录失败时返回校外登录页签，不自动恢复旧账号。

## SSO 锁定

组织管理 → **SSO设置** 在启用开关下方有 **SSO锁定**。锁定记在 `organizations.sso_locked`，因此八一即使没有 OAuth 记录也可以锁定。登录和学校跳转仍然成功。会话建立后，该校成员会看到半透明灰色遮罩和提示，请联系管理员开通。可以查看，不能操作，仍可退出登录。平台管理员（`superadmin`、`platform_bd`、`expert`、`regional_expert`）不受锁定。产品接口返回 403 `organization_sso_locked`。`/api/auth/me`、登出、刷新、session-status 和 school-sso resume 保持开放。

## OAuth 2.0 学校约定

MindGraph 是机密客户端。学校是授权服务器。

1. 浏览器从我们的门户或学校平台打开 `https://www.mindspringedu.com/sso/{slug}`。
2. MindGraph 在 Redis 中存储一次性 `state`、组织、客户端编号、可选的站内返回路径和 PKCE verifier（`school_sso:oauth:`，10 分钟），并重定向到学校授权 URL，带上 `response_type=code`、`client_id`、精确 `redirect_uri`、`scope`、`state`、`code_challenge` 和 `code_challenge_method=S256`。站内返回路径不改变登记的回调地址。
3. 学校重定向回 `https://www.mindspringedu.com/sso/{slug}/callback?code=&state=`。
4. MindGraph 消费 `state`，向 token 端点 POST `grant_type=authorization_code`、`code`、`redirect_uri`、`client_id`、`client_secret` 和 `code_verifier`。
5. MindGraph 用 `Authorization: Bearer <access_token>` GET userinfo。access token 不存储。
6. 稳定主体（`sub`，或 `userId` / `id`）开通本地账号和会话 Cookie。

向学校登记这个精确的重定向 URI：

```text
https://www.mindspringedu.com/sso/{slug}/callback
```

Userinfo 必须包含稳定的用户 id。优先 OpenID Connect `sub`；也接受 `userId`、`user_id`、`userid`、`uid`、`id`、`accountId` 和 `account_id`。显示名是 `name`、`nickname`、`preferred_username`、`realName`、`real_name`、`displayName`、`display_name`、`userName`、`username` 和 `nickName` 中第一个非空值。用户名和昵称不作为独立字段存储。接受嵌套的 `data`、`result` 或 `user` 对象。

## 雁南小学客户端

在该组织的组织管理 → **SSO设置** 中粘贴学校签发的值：slug `gxzh`、授权/token/userinfo 地址、client id 和 client secret。页签会显示登录入口和回调地址，发给学校登记。不要复用 `BAYI_DECRYPTION_KEY`。开关打开且客户端配齐之前，打开 `/sso/gxzh` 会把教师送回校外登录。

## Cookie

成功的 SSO 写入通常的 access/refresh Cookie，外加 `mg_school_sso`（`SCHOOL_SSO_COOKIE_DAYS`，默认从主动登录起 30 天）。恢复登录时核对原设备、身份绑定、组织归属、组织状态、订阅和学校配置，不延长记住登录的期限，也不替换其他设备的会话。登出和被踢后的刷新请求会清除该 Cookie。不含设备编号的旧 Cookie 需要重新登录一次。

## 账号

每个组织的 OAuth 身份使用固定的 `org_<组织编号>` 标识，不依赖公开 slug。八一仍使用 `bayi`。学校用户编号存为 `subject`（最长 128 个字符，不截断）。新账号在 `users.phone` 中存储合成值 `sso.<标识>.<subject>`，已有账号保留原手机号字段和用户编号。学校 access token 不存储。

雁南小学从 `yannan` 改为 `gxzh` 时，请将 OAuth 客户端保存到**原组织**。首次登录时，系统原地更新该组织内同一用户编号唯一对应的旧绑定；多个绑定冲突时需要人工核对。更换身份提供方前，必须先核对用户编号映射。
