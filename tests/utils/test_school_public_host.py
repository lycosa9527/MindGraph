"""School hostname slug rules."""

from __future__ import annotations

import re

import pytest

from utils.auth.school_public_host import (
    is_school_public_hostname,
    normalize_school_subdomain,
    school_cors_origin_regex,
    school_origin_from_request_host,
    school_public_hostname,
    school_trusted_host_pattern,
    subdomain_from_request_host,
    this_process_serves_school_hosts,
)


def test_normalize_accepts_a_simple_slug() -> None:
    """A lowercase prefix is stored as itself."""
    assert normalize_school_subdomain("Yannan") == "yannan"
    assert normalize_school_subdomain("  yannan.mindspringedu.com ") == "yannan"
    assert school_public_hostname("yannan") == "yannan.mindspringedu.com"


def test_normalize_rejects_reserved_and_invalid_names() -> None:
    """System hosts and dotted names are not school slugs."""
    with pytest.raises(ValueError, match="reserved"):
        normalize_school_subdomain("www")
    with pytest.raises(ValueError, match="reserved"):
        normalize_school_subdomain("dify")
    with pytest.raises(ValueError, match="invalid"):
        normalize_school_subdomain("bad_name")
    assert normalize_school_subdomain("") is None
    assert normalize_school_subdomain(None) is None


def test_request_host_extracts_only_school_labels(monkeypatch: pytest.MonkeyPatch) -> None:
    """Reserved and unrelated hosts do not become school slugs."""
    monkeypatch.setenv("SCHOOL_PUBLIC_DOMAIN", "mindspringedu.com")
    assert subdomain_from_request_host("yannan.mindspringedu.com") == "yannan"
    assert subdomain_from_request_host("Yannan.MindSpringEdu.com:443") == "yannan"
    assert subdomain_from_request_host("www.mindspringedu.com") is None
    assert subdomain_from_request_host("dify.mindspringedu.com") is None
    assert subdomain_from_request_host("example.com") is None
    assert school_trusted_host_pattern() == "*.mindspringedu.com"
    assert school_origin_from_request_host("yannan.mindspringedu.com") == ("https://yannan.mindspringedu.com")
    assert is_school_public_hostname("test.mindspringedu.com") is False
    cors = school_cors_origin_regex()
    assert re.search(cors, "https://yannan.mindspringedu.com")
    assert re.search(cors, "https://www.mindspringedu.com") is None
    assert re.search(cors, "https://test.mindspringedu.com") is None


def test_production_process_serves_school_hosts(monkeypatch: pytest.MonkeyPatch) -> None:
    """Only the www app treats school CNAMEs as local disk."""
    monkeypatch.setenv("EXTERNAL_BASE_URL", "https://www.mindspringedu.com")
    assert this_process_serves_school_hosts() is True
    monkeypatch.setenv("EXTERNAL_BASE_URL", "https://test.mindspringedu.com")
    assert this_process_serves_school_hosts() is False
