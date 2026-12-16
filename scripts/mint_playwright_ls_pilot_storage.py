"""Mint Playwright storage state for pilot teacher (SVG captcha via text extract)."""

from __future__ import annotations

import base64
import json
import re
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:9527"
OUT = ROOT / "frontend" / "e2e" / ".auth" / "pilot-teacher.json"
PHONE = "13800138099"
PASSWORD = "PilotTest123"


def main() -> None:
    jar = CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))

    with opener.open(urllib.request.Request(f"{BASE}/api/auth/captcha/generate"), timeout=15) as resp:
        capt = json.loads(resp.read().decode())
    svg = base64.b64decode(capt["captcha_image"].split(",", 1)[1]).decode()
    code = "".join(re.findall(r">([^<])</text>", svg))
    body = json.dumps(
        {
            "phone": PHONE,
            "password": PASSWORD,
            "captcha_id": capt["captcha_id"],
            "captcha": code,
        }
    ).encode()
    login_req = urllib.request.Request(
        f"{BASE}/api/auth/login",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    with opener.open(login_req, timeout=20) as resp:
        print("LOGIN", resp.status)

    for cookie in jar:
        cookie.secure = False

    with opener.open(urllib.request.Request(f"{BASE}/api/auth/me"), timeout=15) as resp:
        me = json.loads(resp.read().decode())
        print("ME", resp.status, me.get("id"), me.get("phone"), me.get("name"))

    cookies = []
    for cookie in jar:
        # Omit show_ai_disclaimer — it can trigger an AI notice overlay in some builds.
        if cookie.name not in {
            "access_token",
            "csrf_token",
            "refresh_token",
            "mg_device",
        }:
            continue
        cookies.append(
            {
                "name": cookie.name,
                "value": cookie.value,
                "domain": "127.0.0.1",
                "path": cookie.path or "/",
                # Playwright: -1 = session cookie; 0 is treated as already expired.
                "expires": -1,
                "httpOnly": cookie.name
                in {"access_token", "refresh_token", "mg_device"},
                "secure": False,
                "sameSite": "Lax",
            }
        )
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"cookies": cookies, "origins": []}, indent=2), encoding="utf-8")
    print("wrote", OUT, "cookies", [c["name"] for c in cookies])


if __name__ == "__main__":
    main()
