"""Login gate, share denial, and course-host handoff pages.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

from html import escape
from urllib.parse import quote, unquote

from fastapi import Request
from fastapi.responses import HTMLResponse

from utils.auth.course_resource_host import (
    allowed_app_origin,
    app_public_origin,
    is_course_resource_host_header,
)
from utils.auth.request_helpers import is_https

_LANGUAGE_COOKIE = "mg_ui_language"
_GATE_OVERLAY = "rgba(245,245,244,.5)"
_INFO_ICON = (
    '<svg class="toast-icon" viewBox="0 0 20 20" width="20" height="20" '
    'aria-hidden="true" focusable="false">'
    '<circle cx="10" cy="10" r="9" fill="none" stroke="currentColor" stroke-width="1.6"/>'
    '<path d="M10 9v5" fill="none" stroke="currentColor" stroke-width="1.6" '
    'stroke-linecap="round"/>'
    '<circle cx="10" cy="6.2" r="1" fill="currentColor"/>'
    "</svg>"
)
_ZH = {
    "title": "请先登录",
    "toast": "请登录后查看这份互动网页。",
    "login": "登录",
}
_ZH_TW = {
    "title": "請先登入",
    "toast": "請登入後查看這份互動網頁。",
    "login": "登入",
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
_EXPIRED_ZH_TW = {
    "title": "連結已過期",
    "toast": "這份互動網頁的分享連結已過期。",
}
_EXPIRED_EN = {
    "title": "Link expired",
    "toast": "This interactive page link has expired.",
}
_FULL_ZH = {
    "title": "查看人数已满",
    "toast": "这份互动网页的可查看人数已满。",
}
_FULL_ZH_TW = {
    "title": "查看人數已滿",
    "toast": "這份互動網頁的可查看人數已滿。",
}
_FULL_EN = {
    "title": "Viewer limit reached",
    "toast": "This interactive page has reached its viewer limit.",
}
_HANDOFF_ZH = {
    "title": "正在打开互动网页",
    "continue": "继续",
}
_HANDOFF_ZH_TW = {
    "title": "正在開啟互動網頁",
    "continue": "繼續",
}
_HANDOFF_EN = {
    "title": "Opening interactive page",
    "continue": "Continue",
}
_LOGIN_COPY = {"zh": _ZH, "zh-tw": _ZH_TW, "en": _EN}
_EXPIRED_COPY = {"zh": _EXPIRED_ZH, "zh-tw": _EXPIRED_ZH_TW, "en": _EXPIRED_EN}
_FULL_COPY = {"zh": _FULL_ZH, "zh-tw": _FULL_ZH_TW, "en": _FULL_EN}
_HANDOFF_COPY = {"zh": _HANDOFF_ZH, "zh-tw": _HANDOFF_ZH_TW, "en": _HANDOFF_EN}
_HTML_LANG = {"zh": "zh-CN", "zh-tw": "zh-TW", "en": "en"}


def course_login_href(token: str, request: Request) -> str:
    """App-host login URL that returns to the share link."""
    origin = app_public_origin()
    host = (request.headers.get("host") or "").strip()
    if host and not is_course_resource_host_header(host):
        scheme = "https" if is_https(request) else "http"
        origin = allowed_app_origin(scheme, host) or origin
    redirect = quote(f"/c/{token}", safe="")
    return f"{origin.rstrip('/')}/auth?redirect={redirect}"


def _gate_locale(request: Request) -> str:
    raw = unquote(request.cookies.get(_LANGUAGE_COOKIE) or "").strip().lower().replace("_", "-")
    if raw in {"zh-tw", "zh-hk", "zh-hant"}:
        return "zh-tw"
    if raw == "en" or raw.startswith("en-"):
        return "en"
    return "zh"


def _gate_html(title: str, toast: str, lang: str, action_html: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>{title}</title>
<style>
html,body{{margin:0;height:100%;background:transparent;color:#1c1917;
font-family:system-ui,-apple-system,"Segoe UI",sans-serif}}
.gate{{position:fixed;inset:0;background:{_GATE_OVERLAY};pointer-events:none}}
@property --toast-ring-angle{{syntax:"<angle>";inherits:false;initial-value:0deg}}
.toast-wrap{{position:fixed;top:16px;right:16px;z-index:2;
animation:toast-jump 1.4s ease-in-out infinite}}
.toast-ring{{position:absolute;inset:-4px;border-radius:12px;padding:3px;pointer-events:none;
background:conic-gradient(from var(--toast-ring-angle) at 50% 50%,
#3f3f46 0deg,#3f3f46 200deg,#60a5fa 255deg,#eff6ff 300deg,#3f3f46 360deg);
mask:linear-gradient(#fff 0 0) content-box,linear-gradient(#fff 0 0);
-webkit-mask:linear-gradient(#fff 0 0) content-box,linear-gradient(#fff 0 0);
mask-composite:exclude;-webkit-mask-composite:xor;
animation:toast-ring-travel 2.2s linear infinite}}
.toast{{position:relative;display:flex;align-items:flex-start;gap:12px;
width:max-content;max-width:min(380px,calc(100vw - 32px));
padding:16px 18px;border:1px solid #3a3a3c;border-radius:8px;
background:#1c1c1e;box-shadow:0 8px 24px rgba(0,0,0,.4);color:#f5f5f7}}
.toast-icon{{flex-shrink:0;margin-top:1px;color:#60a5fa}}
.toast-body{{display:flex;flex:1;align-items:center;justify-content:space-between;gap:12px;min-width:0}}
.toast-text{{margin:0;font-size:14px;font-weight:500;line-height:1.4;color:#e5e5e7}}
.toast a{{flex-shrink:0;padding:5px 10px;border-radius:6px;background:#f5f5f7;color:#1c1c1e;
font-size:13px;font-weight:600;line-height:1.2;text-decoration:none}}
.toast a:hover{{background:#fff}}
@keyframes toast-jump{{
0%,100%{{transform:translateY(0)}}
35%{{transform:translateY(-10px)}}
55%{{transform:translateY(-10px)}}
70%{{transform:translateY(0)}}
}}
@keyframes toast-ring-travel{{to{{--toast-ring-angle:360deg}}}}
@media (prefers-reduced-motion:reduce){{
.toast-wrap,.toast-ring{{animation:none}}
}}
</style>
</head>
<body>
<div class="gate" aria-hidden="true"></div>
<div class="toast-wrap">
<div class="toast-ring" aria-hidden="true"></div>
<div class="toast" role="status">{_INFO_ICON}<div class="toast-body">
<p class="toast-text">{toast}</p>{action_html}</div></div>
</div>
</body>
</html>
"""


def _gate_response(html: str) -> HTMLResponse:
    return HTMLResponse(
        content=html,
        headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
    )


def course_login_gate_response(token: str, request: Request) -> HTMLResponse:
    """Full-page gate with a toast that stays until the visitor signs in."""
    locale = _gate_locale(request)
    copy = _LOGIN_COPY[locale]
    login_href = escape(course_login_href(token, request), quote=True)
    title = escape(copy["title"])
    toast = escape(copy["toast"])
    login = escape(copy["login"])
    action = f'<a href="{login_href}">{login}</a>'
    return _gate_response(_gate_html(title, toast, _HTML_LANG[locale], action))


def course_share_denied_response(request: Request, reason: str) -> HTMLResponse:
    """Full-page gate when a share link is expired or the viewer cap is full."""
    locale = _gate_locale(request)
    copy = _EXPIRED_COPY[locale] if reason == "expired" else _FULL_COPY[locale]
    return _gate_response(_gate_html(escape(copy["title"]), escape(copy["toast"]), _HTML_LANG[locale], ""))


def course_handoff_form_response(
    request: Request,
    *,
    action: str,
    ticket: str,
    token: str,
) -> HTMLResponse:
    """POST the one-time ticket to the course host so it never enters a URL."""
    locale = _gate_locale(request)
    copy = _HANDOFF_COPY[locale]
    html = f"""<!DOCTYPE html>
<html lang="{_HTML_LANG[locale]}">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>{escape(copy["title"])}</title>
<style>
html,body{{margin:0;height:100%;background:transparent;color:#1c1917;
font-family:system-ui,-apple-system,"Segoe UI",sans-serif}}
body{{display:flex;align-items:center;justify-content:center}}
button{{padding:8px 14px;border:0;border-radius:8px;background:#1c1c1e;color:#f5f5f7;
font-size:14px;font-weight:600}}
</style>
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
