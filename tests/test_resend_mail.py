"""Resend share-mail configuration and HTTP send."""

from __future__ import annotations

import pytest

from services.infrastructure import resend_mail


def test_resend_mail_ready_requires_type_key_and_from(monkeypatch: pytest.MonkeyPatch) -> None:
    """Share mail stays off until Resend env is complete."""
    monkeypatch.delenv("MAIL_TYPE", raising=False)
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    monkeypatch.delenv("MAIL_DEFAULT_SEND_FROM", raising=False)
    assert resend_mail.resend_mail_ready() is False
    monkeypatch.setenv("MAIL_TYPE", "resend")
    monkeypatch.setenv("RESEND_API_KEY", "re_test")
    monkeypatch.setenv("MAIL_DEFAULT_SEND_FROM", "service@mindspringedu.com")
    assert resend_mail.resend_mail_ready() is True


@pytest.mark.asyncio
async def test_send_resend_email_posts_the_invite(monkeypatch: pytest.MonkeyPatch) -> None:
    """A successful Resend response counts as sent."""
    monkeypatch.setenv("MAIL_TYPE", "resend")
    monkeypatch.setenv("RESEND_API_KEY", "re_test")
    monkeypatch.setenv("MAIL_DEFAULT_SEND_FROM", "service@mindspringedu.com")
    monkeypatch.setenv("RESEND_API_URL", "https://api.resend.com")
    captured: dict[str, object] = {}

    class _Response:
        status_code = 200
        text = '{"id":"email_1"}'

    class _Client:
        async def post(self, url: str, json: dict[str, object], headers: dict[str, str]) -> _Response:
            """Record the Resend POST and return success."""
            captured["url"] = url
            captured["json"] = json
            captured["headers"] = headers
            return _Response()

        async def aclose(self) -> None:
            """No-op close for the fake client."""
            return None

    sent = await resend_mail.send_resend_email(
        to_email="teacher@example.com",
        subject="Invite",
        html="<p>Open</p>",
        text="Open",
        client=_Client(),
    )
    assert sent is True
    assert captured["url"] == "https://api.resend.com/emails"
    payload = captured["json"]
    assert isinstance(payload, dict)
    assert payload["to"] == ["teacher@example.com"]
    assert payload["from"] == "service@mindspringedu.com"
