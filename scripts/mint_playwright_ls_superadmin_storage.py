"""Reset local superadmin password (mint only), then mint Playwright storage via captcha login."""

from __future__ import annotations

import base64
import json
import re
import sys
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import config.database  # noqa: F401
from sqlalchemy import select

from models.domain.auth import User
from utils.auth.password import hash_password
from utils.db.rls_context import RlsContext, rls_sync_session

BASE = "http://127.0.0.1:9527"
OUT = ROOT / "frontend" / "e2e" / ".auth" / "superadmin.json"
PHONE = "15717217249"
PASSWORD = "ScreenshotTemp1!"


def reset_password() -> None:
    with rls_sync_session(RlsContext.system_bootstrap()) as db:
        user = db.execute(select(User).where(User.phone == PHONE).limit(1)).scalar_one_or_none()
        if user is None:
            raise SystemExit(f"no user with phone {PHONE}")
        user.password_hash = hash_password(PASSWORD)
        db.commit()
        print("RESET_PASSWORD", user.id, user.phone)


def mint_storage() -> None:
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
        print("ME", resp.status, me.get("id"), me.get("phone"), me.get("name"), me.get("role"))

    cookie_names = {"access_token", "csrf_token", "refresh_token", "mg_device"}
    cookies = []
    for domain in ("127.0.0.1", "localhost"):
        for cookie in jar:
            if cookie.name not in cookie_names:
                continue
            cookies.append(
                {
                    "name": cookie.name,
                    "value": cookie.value,
                    "domain": domain,
                    "path": cookie.path or "/",
                    "expires": -1,
                    "httpOnly": cookie.name in {"access_token", "refresh_token", "mg_device"},
                    "secure": False,
                    "sameSite": "Lax",
                }
            )
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"cookies": cookies, "origins": []}, indent=2), encoding="utf-8")
    print("wrote", OUT, "cookies", sorted({c["name"] for c in cookies}))


def main() -> None:
    reset_password()
    mint_storage()


if __name__ == "__main__":
    main()