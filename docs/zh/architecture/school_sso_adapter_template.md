# 校外登录适配器模板

**中文** · [English](../../architecture/school_sso_adapter_template.md)

OAuth 2.0 学校在组织管理 → **SSO设置** 中配置。不要为这些学校新增适配器、环境变量前缀或 i18n 名称键。八一仍是 `/loginByXz` 的解密适配器。

## 添加一所 OAuth 学校

1. 在组织管理中创建或打开该组织。
2. 打开 **SSO设置**，打开开关，粘贴 slug 以及学校提供的授权、token、userinfo、`client_id` 和 `client_secret`。
3. 复制自动生成的登录入口和回调地址，发给学校登记。
4. 保存后，教师从学校平台打开 `/sso/{slug}`。校外登录只显示加入我们。

共享流程把回调地址生成为 `{origin}/sso/{slug}/callback`。`/sso/{slug}` 启动带 PKCE 的授权码流程。不要在 Vue 面板中硬编码新的 slug。

## Token 跳转学校

只有无法使用 OAuth 的学校才需要适配器。复制八一，文件保持在 80 行以内，并追加到 `registry.py` 的 `_ADAPTERS`。
