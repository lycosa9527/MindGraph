"""CSP host-sources and SPA document CSP handling for Showcase COS uploads."""

from __future__ import annotations

from pathlib import Path

from services.infrastructure.utils.spa_handler import (
    inject_csp_nonce,
    stamp_vod_csp_marker,
    strip_document_csp_meta,
)
from services.utils import tencent_cos_client as cos_mod


def test_cos_browser_csp_sources_exact_when_bucket_region_set(monkeypatch) -> None:
    """Exact COS host-sources when bucket and region are configured."""
    monkeypatch.setattr(cos_mod, "COS_BUCKET", "mindgraph-1400000000")
    monkeypatch.setattr(cos_mod, "COS_REGION", "ap-beijing")
    monkeypatch.setattr(cos_mod, "COS_DOMAIN", "")
    assert cos_mod.cos_browser_csp_sources() == (
        "https://mindgraph-1400000000.cos.ap-beijing.myqcloud.com "
        "https://mindgraph-1400000000.cos.ap-beijing.tencentcos.cn"
    )


def test_cos_browser_csp_sources_include_custom_domain(monkeypatch) -> None:
    """A bound custom domain is allowed beside the default virtual host."""
    monkeypatch.setattr(cos_mod, "COS_BUCKET", "mindgraph-1400000000")
    monkeypatch.setattr(cos_mod, "COS_REGION", "ap-beijing")
    monkeypatch.setattr(cos_mod, "COS_DOMAIN", "https://cosbucket.mindspringedu.com/")
    assert cos_mod.cos_browser_csp_sources() == (
        "https://cosbucket.mindspringedu.com "
        "https://mindgraph-1400000000.cos.ap-beijing.myqcloud.com "
        "https://mindgraph-1400000000.cos.ap-beijing.tencentcos.cn"
    )


def test_cos_browser_csp_sources_wildcard_fallback(monkeypatch) -> None:
    """Wildcard COS host-sources when bucket is unset."""
    monkeypatch.setattr(cos_mod, "COS_BUCKET", "")
    monkeypatch.setattr(cos_mod, "COS_REGION", "ap-beijing")
    monkeypatch.setattr(cos_mod, "COS_DOMAIN", "")
    assert cos_mod.cos_browser_csp_sources() == ("https://*.myqcloud.com https://*.tencentcos.cn")


def test_vite_shell_names_the_custom_cos_host() -> None:
    """Local Vite CSP must name the bound host. A myqcloud wildcard does not match it."""
    html = (Path(__file__).resolve().parents[1] / "frontend" / "index.html").read_text(encoding="utf-8")
    host = "https://cosbucket.mindspringedu.com"
    assert html.count(host) == 2


def test_strip_document_csp_meta_removes_multiline_tag() -> None:
    """Strip multiline CSP meta tags from SPA HTML."""
    html = (
        "<!doctype html><head>"
        '<meta charset="UTF-8" />'
        "<meta\n"
        '      http-equiv="Content-Security-Policy"\n'
        "      content=\"default-src 'self'; "
        "connect-src 'self' https://*.myqcloud.com;\" />\n"
        "<title>x</title></head><body></body>"
    )
    stripped = strip_document_csp_meta(html)
    assert "Content-Security-Policy" not in stripped
    assert 'charset="UTF-8"' in stripped
    assert "<title>x</title>" in stripped


def test_inject_nonce_then_strip_meta_keeps_script_nonce() -> None:
    """Nonce injection survives CSP meta strip for script tags."""
    html = (
        "<!doctype html><head>"
        '<meta http-equiv="Content-Security-Policy" '
        "content=\"script-src 'self' 'unsafe-inline'; connect-src 'self';\" />"
        "<script>window.__MG__=1</script>"
        "</head><body></body>"
    )
    stamped = inject_csp_nonce(html, "abcNonce")
    final = strip_document_csp_meta(stamped)
    assert 'nonce="abcNonce"' in final
    assert "Content-Security-Policy" not in final
    assert "window.__MG__=1" in final


def test_stamp_vod_csp_marker_sets_html_attribute_once() -> None:
    """The shell marker is present only when this response allows TCPlayer hosts."""
    html = '<!doctype html><html lang="en"><head></head></html>'
    marked = stamp_vod_csp_marker(html, True)
    assert marked.startswith('<!doctype html><html data-mg-csp-vod="1" lang="en">')
    assert stamp_vod_csp_marker(marked, True) == marked
    assert stamp_vod_csp_marker(html, False) == html
