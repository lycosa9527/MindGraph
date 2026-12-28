# School SSO adapter template

**English** · [中文](../zh/architecture/school_sso_adapter_template.md)

OAuth 2.0 schools are configured in 组织管理 → **SSO设置**. Do not add a new adapter, env prefix, or i18n name key for those schools. Bayi stays the decrypt adapter for `/loginByXz`.

## Add an OAuth school

1. Create or open the organization in 组织管理.
2. Open **SSO设置**, turn the toggle on, and paste the slug plus the school's authorize, token, userinfo, `client_id`, and `client_secret`.
3. Copy the generated login entry and callback URL and send them to the school to register.
4. After save, teachers enter from the school platform at `/sso/{slug}`. 校外登录 only shows 加入我们.

The shared flow builds the redirect URI as `{origin}/sso/{slug}/callback`. `/sso/{slug}` starts authorization code with PKCE. Do not hardcode the new slug in the Vue panel.

## Token-jump schools

Only a school that cannot speak OAuth needs an adapter. Copy Bayi, keep the file under 80 lines, and append it to `_ADAPTERS` in `registry.py`.
