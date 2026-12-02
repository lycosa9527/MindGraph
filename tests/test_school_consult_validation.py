"""Tests for school consultation payload validation."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from routers.auth.thinking_coins import SchoolConsultationBody
from services.auth.thinking_coin.school_consult_validation import (
    format_consult_topics_for_notify,
    validate_consult_topics,
)


def test_valid_body_passes() -> None:
    """Normal inquiry payload is accepted."""
    body = SchoolConsultationBody(
        name="张三",
        phone="13800000000",
        organization="测试中学",
        note="需要私有化部署",
        topics=["school_private"],
    )
    assert body.name == "张三"
    assert body.phone == "13800000000"
    assert body.topics == ["school_private"]


def test_phone_rejects_letters() -> None:
    """Phone must not contain arbitrary text."""
    with pytest.raises(ValidationError):
        SchoolConsultationBody(
            name="张三",
            phone="not-a-phone",
            organization="测试中学",
            topics=["school_private"],
        )


def test_name_strips_fake_mention() -> None:
    """User-supplied <@userid> in fields is stripped before WeCom send."""
    body = SchoolConsultationBody(
        name="张三 <@evil>",
        phone="13800000000",
        organization="测试中学",
        topics=["school_private"],
    )
    assert "<@" not in body.name


def test_note_allows_multiline() -> None:
    """Note may contain short multiline text."""
    body = SchoolConsultationBody(
        name="张三",
        phone="021-12345678",
        organization="测试中学",
        note="第一行\n第二行",
        topics=["school_private"],
    )
    assert "第一行" in body.note
    assert "第二行" in body.note


def test_landline_phone_accepted() -> None:
    """Landline-style numbers with punctuation are allowed."""
    body = SchoolConsultationBody(
        name="李四",
        phone="(021) 1234-5678",
        organization="测试小学",
        topics=["school_private"],
    )
    assert body.phone == "(021) 1234-5678"


def test_topics_required() -> None:
    """At least one topic is required."""
    with pytest.raises(ValidationError):
        SchoolConsultationBody(
            name="张三",
            phone="13800000000",
            organization="测试中学",
            topics=[],
        )


def test_invalid_topic_rejected() -> None:
    """Unknown topic ids are rejected."""
    with pytest.raises(ValidationError):
        SchoolConsultationBody(
            name="张三",
            phone="13800000000",
            organization="测试中学",
            topics=["not_a_real_topic"],
        )


def test_org_optional_without_school_topic() -> None:
    """Organization may be empty for non-school topics."""
    body = SchoolConsultationBody(
        name="张三",
        phone="13800000000",
        organization="",
        topics=["personal_membership"],
    )
    assert body.organization == ""


def test_org_required_for_school_topic() -> None:
    """School/private deploy requires organization."""
    with pytest.raises(ValidationError):
        SchoolConsultationBody(
            name="张三",
            phone="13800000000",
            organization="",
            topics=["school_private"],
        )


def test_note_required_for_other_topic() -> None:
    """Topic 'other' requires a free-text note."""
    with pytest.raises(ValidationError):
        SchoolConsultationBody(
            name="张三",
            phone="13800000000",
            organization="",
            note="",
            topics=["other"],
        )


def test_validate_consult_topics_dedupes() -> None:
    """Duplicate topic ids are collapsed while preserving order."""
    assert validate_consult_topics(["product_demo", "product_demo", "tech_support"]) == [
        "product_demo",
        "tech_support",
    ]


def test_format_consult_topics_for_notify() -> None:
    """Notify helper renders zh labels."""
    text = format_consult_topics_for_notify(["school_private", "other"])
    assert "学校合作" in text
    assert "其他" in text
