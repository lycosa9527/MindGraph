# School SSO adapter template

**English** · [中文](../zh/architecture/school_sso_adapter_template.md)

Copy this when the next school is an OAuth 2.0 authorization server. Bayi stays a special decrypt adapter; do not copy Bayi, and do not add a new opaque `?token=` school.

Replace every `NEWSCHOOL` / `newschool` / `NEW SCHOOL` marker. Keep the adapter file under 80 lines. The authorize, token, userinfo, PKCE, and state steps live in the shared OAuth client.

## 1. Adapter

Create `services/auth/school_sso/newschool_adapter.py`:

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

Portal copy, jump aliases, legacy-account lookup, and the name-save prompt all live on `SchoolSsoAdapter`. Leave the optional fields off unless that school needs them.

## 2. OAuth settings

In `services/auth/school_sso/oauth_config.py`, add one `_OAUTH_SCHOOLS` row:

```python
"newschool": ("NEWSCHOOL", "NEWSCHOOL-001", "新学校"),
```

That loads:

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

The shared flow builds the redirect URI as `{origin}/sso/newschool/callback`.

## 3. Register

In `services/auth/school_sso/registry.py`, import `NEWSCHOOL_ADAPTER` and append it to `_ADAPTERS`.

Add `SCHOOL_SSO_NEWSCHOOL = "newschool"` in `models/domain/school_sso.py` if you want a named constant. The slug string on the adapter is what the portal uses.

## 4. Env

OAuth settings are read live from the environment. Add the knobs to `models/domain/env_settings.py` and `env.example`. The production guard already checks every slug in `_OAUTH_SCHOOLS`.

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

The school issues `client_id` and `client_secret`. Until those values and the three HTTPS URLs are set, the school stays listed as not ready.

## 5. Copy

Add `auth.schoolSso.newschoolName` in `zh/auth.ts`, then `en`. Fill other locales only for the missing key. Run `npm run i18n:build-zhtw` for zh-tw.

## 6. Jump

The partner registers `https://<host>/sso/newschool/callback` and starts login at `https://<host>/sso/newschool`. Existing `/sso/{school}` routing picks the adapter up from the registry. Do not hardcode the new slug in the Vue panel.
