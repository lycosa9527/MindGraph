# 校外登录适配器模板

**中文** · [English](../../architecture/school_sso_adapter_template.md)

当下所学校是 OAuth 2.0 授权服务器时复制本文。八一仍是特殊的解密适配器；不要复制八一，也不要新增不透明的 `?token=` 学校。

替换每一个 `NEWSCHOOL` / `newschool` / `NEW SCHOOL` 标记。适配器文件保持在 80 行以内。授权、token、userinfo、PKCE 和 state 步骤位于共享 OAuth 客户端。

## 1. 适配器

创建 `services/auth/school_sso/newschool_adapter.py`：

```python
"""NEW SCHOOL adapter: OAuth 2.0 authorization code with PKCE."""

from __future__ import annotations

from services.auth.school_sso.oauth_config import oauth_settings_ready, school_oauth_settings
from services.auth.school_sso.types import SchoolSsoAdapter

SCHOOL_SSO_NEWSCHOOL = "newschool"


def newschool_adapter_ready() -> bool:
    """True when the school's OAuth client registration is complete."""
    settings = school_oauth_settings(SCHOOL_SSO_NEWSCHOOL)
    return settings is not None and oauth_settings_ready(settings)


NEWSCHOOL_ADAPTER = SchoolSsoAdapter(
    slug=SCHOOL_SSO_NEWSCHOOL,
    name_key="auth.schoolSso.newschoolName",
    pick_hint_key="auth.schoolSso.oauthHint",
    ready=newschool_adapter_ready,
    oauth_start=True,
)
```

门户文案、跳转别名、旧账号查找以及姓名保存提示都位于 `SchoolSsoAdapter`。除非该学校需要，否则不要打开可选字段。

## 2. OAuth 设置

在 `services/auth/school_sso/oauth_config.py` 中添加一行 `_OAUTH_SCHOOLS`：

```python
"newschool": ("NEWSCHOOL", "NEWSCHOOL-001", "新学校"),
```

这会加载：

```text
NEWSCHOOL_OAUTH_CLIENT_ID
NEWSCHOOL_OAUTH_CLIENT_SECRET
NEWSCHOOL_OAUTH_AUTHORIZE_URL
NEWSCHOOL_OAUTH_TOKEN_URL
NEWSCHOOL_OAUTH_USERINFO_URL
NEWSCHOOL_OAUTH_SCOPE
NEWSCHOOL_DEFAULT_ORG_CODE
NEWSCHOOL_ORG_DISPLAY_NAME
```

共享流程将重定向 URI 构建为 `{origin}/sso/newschool/callback`。

## 3. 登记

在 `services/auth/school_sso/registry.py` 中导入 `NEWSCHOOL_ADAPTER` 并将其追加到 `_ADAPTERS`。

若需要命名常量，在 `models/domain/school_sso.py` 中添加 `SCHOOL_SSO_NEWSCHOOL = "newschool"`。门户使用的是适配器上的 slug 字符串。

## 4. 环境变量

OAuth 设置从环境实时读取。将开关添加到 `models/domain/env_settings.py` 和 `env.example`。生产守卫已经检查 `_OAUTH_SCHOOLS` 中的每个 slug。

```bash
NEWSCHOOL_DEFAULT_ORG_CODE=NEWSCHOOL-001
NEWSCHOOL_ORG_DISPLAY_NAME=新学校
NEWSCHOOL_OAUTH_CLIENT_ID=
NEWSCHOOL_OAUTH_CLIENT_SECRET=
NEWSCHOOL_OAUTH_AUTHORIZE_URL=
NEWSCHOOL_OAUTH_TOKEN_URL=
NEWSCHOOL_OAUTH_USERINFO_URL=
NEWSCHOOL_OAUTH_SCOPE=openid profile
```

学校签发 `client_id` 和 `client_secret`。在设置这些值以及三个 HTTPS URL 之前，该学校仍列为未就绪。

## 5. 文案

先在 `zh/auth.ts`、再在 `en` 中添加 `auth.schoolSso.newschoolName`。其他语言仅填充缺失的键。对 zh-tw 运行 `npm run i18n:build-zhtw`。

## 6. 跳转

对接方登记 `https://<host>/sso/newschool/callback`，并在 `https://<host>/sso/newschool` 开始登录。现有 `/sso/{school}` 路由从登记表选取适配器。不要在 Vue 面板中硬编码新的 slug。
