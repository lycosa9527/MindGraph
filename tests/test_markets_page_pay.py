"""Unit tests for Alipay PC page-pay contract (open-v3 电脑网站支付)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import pytest

from services.markets.alipay_common import (
    PAGE_PAY_PRODUCT_CODE,
    markets_return_url,
    minor_to_yuan_str,
    page_pay_subject,
    verify_notify_amount,
    yuan_str_to_minor,
)
from services.markets.alipay_page_pay import build_page_pay_form_html
from services.markets.alipay_settings import (
    ALIPAY_GATEWAY_PRODUCTION,
    ALIPAY_GATEWAY_SANDBOX,
    AlipayEnvConfig,
)
from services.markets.alipay_trade_query import alipay_trade_state, query_paid_trade_fields


def _cfg(*, sandbox: bool = False) -> AlipayEnvConfig:
    """Minimal Alipay env for unit tests."""
    return AlipayEnvConfig(
        app_id="2021000000000000",
        app_private_key="private",
        alipay_public_key="public",
        sandbox=sandbox,
        notify_base_url="https://example.com",
        sign_scene="INDUSTRY|DIGITAL_MEDIA",
        personal_product_code="CYCLE_PAY_AUTH_P",
    )


def test_gateway_urls_match_current_alipay_hosts() -> None:
    """Test gateway urls match current alipay hosts."""
    assert _cfg(sandbox=False).server_url == ALIPAY_GATEWAY_PRODUCTION
    assert _cfg(sandbox=True).server_url == ALIPAY_GATEWAY_SANDBOX
    assert ALIPAY_GATEWAY_SANDBOX == "https://openapi-sandbox.dl.alipaydev.com/gateway.do"


def test_page_pay_subject_strips_forbidden_chars() -> None:
    """Test page pay subject strips forbidden chars."""
    assert page_pay_subject("  A/B = C & D  ") == "A B C D"
    assert len(page_pay_subject("x" * 300)) == 256


def test_markets_return_url_includes_order_id() -> None:
    """Test markets return url includes order id."""
    assert markets_return_url("https://mg.example.com/") == (
        "https://mg.example.com/thinking-coins/upgrade?alipay=return"
    )
    assert markets_return_url("https://mg.example.com", order_id=42) == (
        "https://mg.example.com/thinking-coins/upgrade?alipay=return&order_id=42"
    )
    assert markets_return_url("https://mg.example.com", return_path="/mindgraph", order_id=42) == (
        "https://mg.example.com/mindgraph?alipay=return&order_id=42"
    )
    assert markets_return_url("") is None


def test_build_page_pay_form_sets_v3_required_fields(monkeypatch: Any) -> None:
    """Test build page pay form sets v3 required fields."""
    captured: dict[str, Any] = {}

    class FakeClient:
        """Capture page_execute arguments."""

        def page_execute(self, request: Any, http_method: str = "POST") -> str:
            """Record the request and return a stub form."""
            captured["http_method"] = http_method
            captured["notify_url"] = request.notify_url
            captured["return_url"] = request.return_url
            captured["model"] = request.biz_model
            return "<form id='alipaysubmit'></form>"

    monkeypatch.setattr(
        "services.markets.alipay_page_pay.build_alipay_client",
        lambda cfg: FakeClient(),
    )
    html = build_page_pay_form_html(
        cfg=_cfg(),
        out_trade_no="MG1abc",
        total_amount_yuan="19.90",
        subject="模板/测试&标题",
        notify_url="https://example.com/api/markets/payments/alipay/notify",
        return_url="https://example.com/thinking-coins/upgrade?alipay=return&order_id=9",
        expires_at=datetime(2027, 1, 1, 20, 30),
    )
    assert "<form" in html
    assert captured["http_method"] == "POST"
    model = captured["model"]
    assert model.out_trade_no == "MG1abc"
    assert model.total_amount == "19.90"
    assert model.product_code == PAGE_PAY_PRODUCT_CODE
    assert model.product_code == "FAST_INSTANT_TRADE_PAY"
    assert model.time_expire == "2027-01-02 04:30:00"
    assert model.timeout_express is None
    assert model.subject == "模板 测试 标题"
    assert model.integration_type == "PCWEB"
    assert captured["notify_url"].endswith("/api/markets/payments/alipay/notify")
    assert "order_id=9" in captured["return_url"]


def test_integer_fen_formatting_and_exact_payment_parsing() -> None:
    """Whole yuan and one decimal place are valid. Formatting never uses floats."""
    assert minor_to_yuan_str(9007199254740993) == "90071992547409.93"
    assert minor_to_yuan_str(1) == "0.01"
    assert yuan_str_to_minor("20") == 2000
    assert yuan_str_to_minor("19.9") == 1990
    assert not verify_notify_amount("0.00", 0)


@pytest.mark.parametrize(
    "amount", ["19.901", "19.900", "1.99e1", "NaN", "Infinity", "-19.90", "1_9.90", "９", "9" * 5000]
)
def test_reject_invalid_gateway_prices(amount: str) -> None:
    """Do not round non-payment input into an order amount."""
    assert yuan_str_to_minor(amount) is None
    assert not verify_notify_amount(amount, 1990)


def test_query_paid_trade_fields() -> None:
    """Test query paid trade fields."""
    paid = query_paid_trade_fields(
        {
            "code": "10000",
            "trade_status": "TRADE_SUCCESS",
            "trade_no": "2026082922001",
            "total_amount": "19.90",
        }
    )
    assert paid == ("2026082922001", "19.90")
    assert query_paid_trade_fields({"code": "10000", "trade_status": "WAIT_BUYER_PAY"}) is None
    assert query_paid_trade_fields({"code": "40004"}) is None


def test_alipay_trade_state_matches_buyer_outcomes() -> None:
    """Query statuses map to waiting, pending, paid, closed, and failed."""
    assert alipay_trade_state(None) is None
    assert alipay_trade_state({"code": "40004", "sub_code": "ACQ.TRADE_NOT_EXIST"}) == "waiting"
    assert alipay_trade_state({"code": "10000", "trade_status": "WAIT_BUYER_PAY"}) == "pending"
    assert alipay_trade_state({"code": "10000", "trade_status": "TRADE_SUCCESS"}) == "paid"
    assert alipay_trade_state({"code": "10000", "trade_status": "TRADE_FINISHED"}) == "paid"
    assert alipay_trade_state({"code": "10000", "trade_status": "TRADE_CLOSED"}) == "closed"
    assert alipay_trade_state({"code": "40004", "sub_code": "ACQ.SYSTEM_ERROR"}) is None
    assert alipay_trade_state({"code": "40004", "sub_code": "ACQ.INVALID_PARAMETER"}) == "failed"
