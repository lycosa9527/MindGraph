"""School SSO portal adapters, cookies, and user-info parsing."""

from __future__ import annotations

import base64
import hashlib
import json
import time
from urllib.parse import quote

import pytest
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad

from services.auth.school_sso.cookie import (
    mint_school_sso_cookie_value,
    parse_school_sso_cookie_value,
)
from services.auth.school_sso.display_name import user_needs_display_name
from services.auth.school_sso.identity import is_school_sso_phone, school_sso_phone
from services.auth.school_sso.oauth_config import SchoolOAuthSettings
from services.auth.school_sso.oauth_profile import profile_from_userinfo
from services.auth.school_sso.portal import school_sso_portal_payload
from services.auth.school_sso.registry import get_school_sso_adapter, list_school_sso_schools
from utils.auth.bayi_mode import decrypt_bayi_token, validate_bayi_token_body

_YANNAN_SETTINGS = SchoolOAuthSettings(
    slug="gxzh",  # gxzh is 雁南小学 (yannan)
    client_id="mg-yannan",
    client_secret="school-secret",
    authorize_url="https://school.example/oauth/authorize",
    token_url="https://school.example/oauth/token",
    userinfo_url="https://school.example/oauth/userinfo",
    scope="openid profile",
    org_code="YANNAN-001",
    org_name="雁南小学",
)

_XIAOZHI_KEY = "unit-test-xiaozhi-token-key"


def _encrypt_xiaozhi_token(body: dict, key: str) -> str:
    """Mint a CryptoJS-compatible AES-ECB token: SHA256(key), PKCS7, Base64."""
    secret = hashlib.sha256(key.encode("utf-8")).digest()
    cipher = AES.new(secret, AES.MODE_ECB)
    raw = pad(json.dumps(body, separators=(",", ":")).encode("utf-8"), AES.block_size)
    return base64.b64encode(cipher.encrypt(raw)).decode("ascii")


def test_school_sso_phone_stays_within_column_limit() -> None:
    """Synthetic phones fit users.phone and stay unique per school subject."""
    short = school_sso_phone("gxzh", "stu-1")
    assert short == "sso.gxzh.stu-1"
    assert is_school_sso_phone(short)
    long_subject = "x" * 80
    hashed = school_sso_phone("gxzh", long_subject)
    assert hashed.startswith("sso.gxzh.")
    assert len(hashed) <= 64
    assert hashed != school_sso_phone("bayi", long_subject)


def test_yannan_userinfo_reads_nested_payload() -> None:
    """雁南小学 may wrap the profile in a data object."""
    profile = profile_from_userinfo(
        _YANNAN_SETTINGS,
        {"code": 0, "data": {"userId": "yn-42", "realName": "李老师"}},
    )
    assert profile is not None
    assert profile.school == "gxzh"
    assert profile.subject == "yn-42"
    assert profile.display_name == "李老师"


def test_yannan_userinfo_requires_stable_id() -> None:
    """A payload without a user id cannot open an account."""
    assert profile_from_userinfo(_YANNAN_SETTINGS, {"data": {"realName": "李老师"}}) is None


def test_school_sso_cookie_round_trip(monkeypatch: pytest.MonkeyPatch) -> None:
    """A minted resume cookie parses back to the same user and school."""
    monkeypatch.setattr(
        "services.auth.school_sso.cookie.get_jwt_secret",
        lambda: "unit-test-school-sso-secret",
    )
    raw = mint_school_sso_cookie_value(17, "gxzh", now=1_700_000_000)
    parsed = parse_school_sso_cookie_value(raw, now=1_700_000_000)
    assert parsed == (17, "gxzh")
    bayi = mint_school_sso_cookie_value(17, "bayi", now=1_700_000_000)
    assert parse_school_sso_cookie_value(bayi, now=1_700_000_000) == (17, "bayi")
    unknown = mint_school_sso_cookie_value(17, "Not A Slug", now=1_700_000_000)
    assert parse_school_sso_cookie_value(unknown, now=1_700_000_000) is None


def test_school_sso_cookie_rejects_tamper_and_expiry(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tampered or expired cookies do not resume a session."""
    monkeypatch.setattr(
        "services.auth.school_sso.cookie.get_jwt_secret",
        lambda: "unit-test-school-sso-secret",
    )
    raw = mint_school_sso_cookie_value(17, "bayi", now=1_700_000_000)
    tampered = raw[:-1] + ("0" if raw[-1] != "0" else "1")
    assert parse_school_sso_cookie_value(tampered, now=1_700_000_000) is None
    assert parse_school_sso_cookie_value(raw, now=1_700_000_000 + 40 * 24 * 3600) is None


def test_portal_lists_bayi_adapter() -> None:
    """The 校外登录 adapter list keeps Bayi. OAuth schools come from org SSO rows."""
    rows = {row.slug: row for row in list_school_sso_schools()}
    assert list(rows) == ["bayi"]
    assert rows["bayi"].pick_toast_key == "auth.schoolSso.bayiDingTalkHint"
    assert rows["bayi"].pick_hint_key == "auth.schoolSso.bayiDingTalkHint"
    assert rows["bayi"].oauth_start is False


def test_login_by_xz_alias_resolves_to_bayi() -> None:
    """Existing 小致 links keep using the Bayi adapter through the jump alias."""
    adapter = get_school_sso_adapter("loginByXz")
    assert adapter is not None
    assert adapter.slug == "bayi"


def test_yannan_slug_is_not_registered() -> None:
    """雁南小学 uses gxzh from org SSO. Neither yannan nor gxzh is a token adapter."""
    assert get_school_sso_adapter("yannan") is None
    assert get_school_sso_adapter("gxzh") is None


def test_only_bayi_prompts_for_a_missing_display_name() -> None:
    """Bayi still asks for a real name. 雁南小学 uses the nickname from their API."""
    bayi = get_school_sso_adapter("bayi")
    assert bayi is not None
    assert user_needs_display_name(bayi.placeholder_display_name, "sso.bayi.teacher-1") is True
    assert user_needs_display_name("王老师", "sso.bayi.teacher-1") is False
    assert user_needs_display_name(bayi.placeholder_display_name, "a1b2c3d4-e5f6-4789-a012-3456789abcde") is True
    assert user_needs_display_name("雁南小学", "sso.gxzh.stu-1") is False
    assert user_needs_display_name("李老师", "sso.gxzh.stu-1") is False


@pytest.mark.asyncio
async def test_portal_payload_loads_jump_urls_and_join_option(monkeypatch: pytest.MonkeyPatch) -> None:
    """校外登录 lists jump URLs from the public origin and a 加入我们 block."""
    monkeypatch.setenv("EXTERNAL_BASE_URL", "https://www.mindspringedu.com")
    monkeypatch.setattr(
        "services.auth.school_sso.portal.SCHOOL_SSO_JOIN_WECOM_QR_URL",
        "https://cdn.example/wecom.png",
    )

    async def fake_oauth_schools() -> list[dict[str, object]]:
        return [
            {
                "slug": "gxzh",
                "name": "雁南小学实操培训",
                "name_key": "",
                "ready": True,
                "oauth_start": True,
            }
        ]

    monkeypatch.setattr("services.auth.school_sso.portal.list_portal_oauth_schools", fake_oauth_schools)
    payload = await school_sso_portal_payload("http://localhost:9527/")
    assert payload["origin"] == "https://www.mindspringedu.com"
    jumps = {row["slug"]: row["jump_url"] for row in payload["schools"]}
    callbacks = {row["slug"]: row["callback_url"] for row in payload["schools"]}
    names = {row["slug"]: row["name"] for row in payload["schools"]}
    assert jumps["bayi"] == "https://www.mindspringedu.com/sso/bayi?token="
    assert jumps["gxzh"] == "https://www.mindspringedu.com/sso/gxzh"
    assert callbacks["bayi"] == ""
    assert callbacks["gxzh"] == "https://www.mindspringedu.com/sso/gxzh/callback"
    assert names["gxzh"] == "雁南小学实操培训"
    assert payload["join"]["name_key"] == "auth.schoolSso.joinUs"
    assert payload["join"]["jump_url_template"] == "https://www.mindspringedu.com/sso/{slug}"
    assert payload["join"]["callback_url_template"] == "https://www.mindspringedu.com/sso/{slug}/callback"
    assert payload["join"]["wecom_qr_url"] == "https://cdn.example/wecom.png"


@pytest.mark.asyncio
async def test_portal_lists_enabled_org_sso_with_display_name(monkeypatch: pytest.MonkeyPatch) -> None:
    """An organization with SSO turned on appears on 校外登录 under its display name."""
    monkeypatch.setenv("EXTERNAL_BASE_URL", "https://www.mindspringedu.com")

    async def fake_oauth_schools() -> list[dict[str, object]]:
        return [
            {
                "slug": "gxzh",
                "name": "雁南小学实操培训",
                "name_key": "",
                "ready": True,
                "oauth_start": True,
            }
        ]

    monkeypatch.setattr("services.auth.school_sso.portal.list_portal_oauth_schools", fake_oauth_schools)
    payload = await school_sso_portal_payload("http://localhost:9527/")
    rows = {row["slug"]: row for row in payload["schools"]}
    assert rows["gxzh"]["name"] == "雁南小学实操培训"
    assert rows["gxzh"]["name_key"] == ""
    assert rows["gxzh"]["jump_url"] == "https://www.mindspringedu.com/sso/gxzh"
    assert rows["gxzh"]["callback_url"] == "https://www.mindspringedu.com/sso/gxzh/callback"
    assert "bayi" in rows


@pytest.mark.asyncio
async def test_portal_hides_org_sso_when_toggle_is_off(monkeypatch: pytest.MonkeyPatch) -> None:
    """A saved SSO row with the toggle off stays off 校外登录."""
    monkeypatch.setenv("EXTERNAL_BASE_URL", "https://www.mindspringedu.com")

    async def fake_oauth_schools() -> list[dict[str, object]]:
        return []

    monkeypatch.setattr("services.auth.school_sso.portal.list_portal_oauth_schools", fake_oauth_schools)
    payload = await school_sso_portal_payload("http://localhost:9527/")
    slugs = {row["slug"] for row in payload["schools"]}
    assert "gxzh" not in slugs
    assert "bayi" in slugs


def test_xiaozhi_token_decrypts_with_the_vendor_contract() -> None:
    """``/loginByXz`` still uses SHA256 + AES-ECB, ``from=bayi``, and a 5-minute stamp."""
    body = {
        "from": "bayi",
        "timestamp": int(time.time()),
        "userId": "a1b2c3d4-e5f6-4789-a012-3456789abcde",
    }
    token = _encrypt_xiaozhi_token(body, _XIAOZHI_KEY)
    decrypted = decrypt_bayi_token(quote(token), _XIAOZHI_KEY)
    assert decrypted["from"] == "bayi"
    assert decrypted["userId"] == body["userId"]
    assert validate_bayi_token_body(decrypted) is True


def test_bayi_versioned_token_round_trip() -> None:
    """The versioned format uses the same object and timestamp contract."""
    body = {"from": "bayi", "timestamp": str(int(time.time())), "userId": "test-subject"}
    key = "unit-test-versioned-token"
    nonce = b"test-nonce12"
    cipher = AES.new(hashlib.sha256(key.encode()).digest(), AES.MODE_GCM, nonce=nonce)
    ciphertext, tag = cipher.encrypt_and_digest(json.dumps(body).encode())
    token = "gcm1." + base64.b64encode(nonce + ciphertext + tag).decode("ascii")

    decoded = decrypt_bayi_token(quote(token), key)
    assert decoded == body
    assert validate_bayi_token_body(decoded) is True


def test_bayi_decode_errors_keep_input_out_of_logs(caplog: pytest.LogCaptureFixture) -> None:
    """Neither the decoder nor the error logged by the adapter may echo input."""
    marker = "private-test-value"
    key = "unit-test-log-redaction"
    cipher = AES.new(hashlib.sha256(key.encode()).digest(), AES.MODE_ECB)
    invalid_json = cipher.encrypt(pad(marker.encode(), AES.block_size))
    for token in (f"{marker}!", base64.b64encode(invalid_json).decode("ascii")):
        with pytest.raises(ValueError, match="^Invalid Bayi token$"):
            decrypt_bayi_token(token, key)
    assert marker not in caplog.text


@pytest.mark.parametrize("timestamp", [10**30, "invalid-test-timestamp"])
def test_bayi_invalid_timestamp_is_rejected(timestamp: int | str, caplog: pytest.LogCaptureFixture) -> None:
    """Unrepresentable dates are invalid, and their values stay out of logs."""
    assert not validate_bayi_token_body({"from": "bayi", "timestamp": timestamp, "userId": "test"})
    assert str(timestamp) not in caplog.text


def test_xiaozhi_token_rejects_stale_or_foreign_payload() -> None:
    """A token older than five minutes, or not from bayi, cannot open a session."""
    stale = {
        "from": "bayi",
        "timestamp": int(time.time()) - 301,
        "userId": "a1b2c3d4-e5f6-4789-a012-3456789abcde",
    }
    foreign = {
        "from": "other",
        "timestamp": int(time.time()),
        "userId": "a1b2c3d4-e5f6-4789-a012-3456789abcde",
    }
    assert validate_bayi_token_body(stale) is False
    assert validate_bayi_token_body(foreign) is False
