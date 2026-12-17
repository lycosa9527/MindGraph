"""Tests for Dify user key parsing."""

import pytest

from utils.dify_user_key import parse_mg_user_id, parse_mindbot_dify_key


def test_parse_mg_user_id() -> None:
    """mg_user_* keys parse to positive integer user ids."""
    assert parse_mg_user_id("mg_user_42") == 42
    assert parse_mg_user_id("mg_user_0") is None
    assert parse_mg_user_id("other") is None


def test_parse_mg_user_id_accepts_only_this_install_prefix(monkeypatch: pytest.MonkeyPatch) -> None:
    """A neighbor install's prefix must not resolve to a local user pk."""
    monkeypatch.setattr("utils.dify_user_key.AUTH_MODE", "standard")
    monkeypatch.setenv("MINDMATE_DIFY_USER_PREFIX", "dev_roy")
    assert parse_mg_user_id("dev_roy_mg_user_42") == 42
    assert parse_mg_user_id("mg_user_42") == 42
    assert parse_mg_user_id("other_mg_user_42") is None
    assert parse_mg_user_id("bayi_mg_user_42") is None


def test_bayi_install_parses_namespaced_id_production_does_not(monkeypatch: pytest.MonkeyPatch) -> None:
    """``bayi_mg_user_1`` is Bayi user 1 and not production user 1."""
    monkeypatch.setenv("MINDMATE_DIFY_USER_PREFIX", "prod")
    monkeypatch.setattr("utils.dify_user_key.AUTH_MODE", "standard")
    assert parse_mg_user_id("prod_mg_user_1") == 1
    assert parse_mg_user_id("bayi_mg_user_1") is None
    monkeypatch.setattr("utils.dify_user_key.AUTH_MODE", "bayi")
    assert parse_mg_user_id("bayi_mg_user_1") == 1
    assert parse_mg_user_id("prod_mg_user_1") == 1


def test_parse_mindbot_dify_key_with_underscore_staff() -> None:
    """MindBot dify keys preserve underscores in staff ids."""
    org, staff = parse_mindbot_dify_key("mindbot_5_manager7439")
    assert org == 5
    assert staff == "manager7439"

    org2, staff2 = parse_mindbot_dify_key("mindbot_5_a_b_c")
    assert org2 == 5
    assert staff2 == "a_b_c"
