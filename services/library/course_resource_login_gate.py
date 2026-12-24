"""Login gate, share denial, and course-host handoff pages.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from html import escape
from urllib.parse import quote

from fastapi import Request
from fastapi.responses import HTMLResponse

from utils.auth.course_resource_host import (
    allowed_app_origin,
    app_public_origin,
    is_course_resource_host_header,
)
from utils.auth.request_helpers import is_https

_ZH = {
    "title": "请先登录",
    "toast": "请登录后查看这份互动网页。",
    "login": "登录",
}
_EN = {
    "title": "Sign in required",
    "toast": "Sign in to view this interactive page.",
    "login": "Sign in",
}
_EXPIRED_ZH = {
    "title": "链接已过期",
    "toast": "这份互动网页的分享链接已过期。",
}
_EXPIRED_EN = {
    "title": "Link expired",
    "toast": "This interactive page link has expired.",
}
_FULL_ZH = {
    "title": "查看人数已满",
    "toast": "这份互动网页的可查看人数已满。",
}
_FULL_EN = {
    "title": "Viewer limit reached",
    "toast": "This interactive page has reached its viewer limit.",
}
_HANDOFF_ZH = {
    "title": "正在打开互动网页",
    "continue": "继续",
}
_HANDOFF_EN = {
    "title": "Opening interactive page",
    "continue": "Continue",
}


def course_login_href(token: str, request: Request) -> str:
    """App-host login URL that returns to the share link."""
    origin = app_public_origin()
    host = (request.headers.get("host") or "").strip()
    if host and not is_course_resource_host_header(host):
        scheme = "https" if is_https(request) else "http"
        origin = allowed_app_origin(scheme, host) or origin
    redirect = quote(f"/c/{token}", safe="")
    return f"{origin.rstrip('/')}/auth?redirect={redirect}"


def _copy_for(request: Request) -> dict[str, str]:
    header = (request.headers.get("accept-language") or "").lower()
    if header.startswith("en") and "zh" not in header.split(",", 1)[0]:
        return _EN
    return _ZH


def _english(request: Request) -> bool:
    return _copy_for(request) is _EN


def _gate_html(title: str, toast: str, lang: str, action_html: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>{title}</title>
<style>
html,body{{margin:0;height:100%;background:#f5f5f4;color:#1c1917;font-family:system-ui,sans-serif}}
.gate{{position:fixed;inset:0;background:rgb(28 25 23 / 80%);pointer-events:none}}
.toast{{position:fixed;top:16px;right:16px;z-index:2;display:flex;align-items:center;gap:12px;
max-width:min(360px,calc(100vw - 32px));padding:12px 14px;border:1px solid #e7e5e4;border-radius:10px;
background:#fff;box-shadow:0 4px 6px -1px rgb(0 0 0 / .07),0 2px 4px -2px rgb(0 0 0 / .05);
font-size:13px;font-weight:500;color:#44403c}}
.toast a{{flex-shrink:0;color:#1c1917;font-weight:600;text-decoration:none}}
</style>
</head>
<body>
<div class="gate" aria-hidden="true"></div>
<div class="toast" role="status">{toast}{action_html}</div>
</body>
</html>
"""


def _gate_response(html: str) -> HTMLResponse:
    return HTMLResponse(
        content=html,
        headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
    )


def course_login_gate_response(token: str, request: Request) -> HTMLResponse:
    """Full-page grey gate with a toast that stays until the visitor signs in."""
    copy = _copy_for(request)
    login_href = escape(course_login_href(token, request), quote=True)
    title = escape(copy["title"])
    toast = escape(copy["toast"])
    login = escape(copy["login"])
    lang = "en" if copy is _EN else "zh-CN"
    action = f'<a href="{login_href}">{login}</a>'
    return _gate_response(_gate_html(title, toast, lang, action))


def course_share_denied_response(request: Request, reason: str) -> HTMLResponse:
    """Full-page grey gate when a share link is expired or the viewer cap is full."""
    english = _english(request)
    if reason == "expired":
        copy = _EXPIRED_EN if english else _EXPIRED_ZH
    else:
        copy = _FULL_EN if english else _FULL_ZH
    lang = "en" if english else "zh-CN"
    return _gate_response(_gate_html(escape(copy["title"]), escape(copy["toast"]), lang, ""))


def course_handoff_form_response(
    request: Request,
    *,
    action: str,
    ticket: str,
    token: str,
) -> HTMLResponse:
    """POST the one-time ticket to the course host so it never enters a URL."""
    copy = _HANDOFF_EN if _english(request) else _HANDOFF_ZH
    lang = "en" if copy is _HANDOFF_EN else "zh-CN"
    html = f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>{escape(copy["title"])}</title>
</head>
<body>
<form method="post" action="{escape(action, quote=True)}">
<input type="hidden" name="ticket" value="{escape(ticket, quote=True)}"/>
<input type="hidden" name="token" value="{escape(token, quote=True)}"/>
<button type="submit">{escape(copy["continue"])}</button>
</form>
<script>document.forms[0].submit()</script>
</body>
</html>
"""
    return HTMLResponse(
        content=html,
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Referrer-Policy": "strict-origin-when-cross-origin",
        },
    )


def course_handoff_content_security_policy(course_origin: str) -> str:
    """CSP for the app-host page that POSTs the course-host ticket."""
    origin = (course_origin or "").strip().rstrip("/")
    form_action = "'none'" if not origin else origin
    return (
        "default-src 'none'; "
        "style-src 'unsafe-inline'; "
        "script-src 'unsafe-inline'; "
        f"form-action {form_action}; "
        "base-uri 'none'; "
        "frame-ancestors 'none';"
    )
