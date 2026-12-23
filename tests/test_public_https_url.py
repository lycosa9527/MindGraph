"""Public media URLs use https. Ordinary http links and loopback stay put."""

import pytest

from utils.public_https_url import (
    normalize_external_base_url,
    public_background_base_url,
    strip_public_bind_port,
    upgrade_public_http_url,
    upgrade_public_media_urls_in_text,
)


def test_upgrade_strips_default_http_port() -> None:
    """Port 80 is not kept on the https URL."""
    got = upgrade_public_http_url("http://mg.mindspringedu.com:80/api/temp_images/a.png?sig=1")
    assert got == "https://mg.mindspringedu.com/api/temp_images/a.png?sig=1"


def test_upgrade_leaves_loopback_and_https() -> None:
    """Local dev and already-https links are unchanged."""
    local = "http://127.0.0.1:9527/api/temp_images/a.png"
    assert upgrade_public_http_url(local) == local
    secure = "https://mg.mindspringedu.com/api/temp_images/a.png"
    assert upgrade_public_http_url(secure) == secure


def test_normalize_external_base_url_rewrites_legacy_host() -> None:
    """A legacy mg EXTERNAL_BASE_URL is emitted as www."""
    assert normalize_external_base_url("https://mg.mindspringedu.com") == ("https://www.mindspringedu.com")
    assert normalize_external_base_url("http://mg.mindspringedu.com/api") == ("https://www.mindspringedu.com")


def test_background_base_prefers_external_base_url(monkeypatch: pytest.MonkeyPatch) -> None:
    """A background fetch URL uses the public HTTPS origin, not :9527."""
    monkeypatch.setenv("EXTERNAL_BASE_URL", "https://www.mindspringedu.com")
    monkeypatch.setenv("EXTERNAL_HOST", "www.mindspringedu.com")
    monkeypatch.setenv("PORT", "9527")
    assert public_background_base_url() == "https://www.mindspringedu.com"


def test_background_base_keeps_loopback_bind_port(monkeypatch: pytest.MonkeyPatch) -> None:
    """Local EXTERNAL_BASE_URL stays on localhost with the bind port."""
    monkeypatch.setenv("EXTERNAL_BASE_URL", "http://localhost:9527")
    monkeypatch.setenv("PORT", "9527")
    assert public_background_base_url() == "http://localhost:9527"


def test_background_base_external_host_omits_bind_port(monkeypatch: pytest.MonkeyPatch) -> None:
    """EXTERNAL_HOST alone is https on a public name and does not add :9527."""
    monkeypatch.delenv("EXTERNAL_BASE_URL", raising=False)
    monkeypatch.setenv("EXTERNAL_HOST", "www.mindspringedu.com")
    monkeypatch.setenv("PORT", "9527")
    assert public_background_base_url() == "https://www.mindspringedu.com"


def test_background_base_rewrites_legacy_host(monkeypatch: pytest.MonkeyPatch) -> None:
    """A legacy mg EXTERNAL_HOST is emitted as www."""
    monkeypatch.delenv("EXTERNAL_BASE_URL", raising=False)
    monkeypatch.setenv("EXTERNAL_HOST", "mg.mindspringedu.com")
    monkeypatch.setenv("PORT", "9527")
    assert public_background_base_url() == "https://www.mindspringedu.com"


def test_background_base_strips_public_bind_port(monkeypatch: pytest.MonkeyPatch) -> None:
    """A public EXTERNAL_BASE_URL that still names :9527 is emitted without it."""
    monkeypatch.setenv("EXTERNAL_BASE_URL", "https://www.mindspringedu.com:9527")
    monkeypatch.setenv("PORT", "9527")
    assert public_background_base_url() == "https://www.mindspringedu.com"


def test_strip_public_bind_port_keeps_loopback(monkeypatch: pytest.MonkeyPatch) -> None:
    """Local fetch URLs still need the bind port."""
    monkeypatch.setenv("PORT", "9527")
    assert strip_public_bind_port("http://localhost:9527") == "http://localhost:9527"
    assert strip_public_bind_port("https://www.mindspringedu.com:9527") == ("https://www.mindspringedu.com")


def test_markdown_upgrades_media_and_leaves_other_links() -> None:
    """Only temp-image and Zhihui asset links inside markdown change scheme."""
    text = (
        "see http://example.com/docs\n"
        "![](http://mg.mindspringedu.com/api/temp_images/a.png?sig=1)\n"
        "[asset](http://mg.mindspringedu.com/api/zhihui/assets/k.png?sig=2)"
    )
    got = upgrade_public_media_urls_in_text(text)
    assert "http://example.com/docs" in got
    assert "https://www.mindspringedu.com/api/temp_images/a.png?sig=1" in got
    assert "https://www.mindspringedu.com/api/zhihui/assets/k.png?sig=2" in got
