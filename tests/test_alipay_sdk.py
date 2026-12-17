"""Offline contract checks with real SDK serialization, generated keys and a stub transport."""

import base64
import json
from dataclasses import replace
from datetime import UTC, datetime
from html import unescape
from unittest.mock import Mock
from urllib.parse import parse_qs

import httpx2
import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from services.markets.alipay_certs import pkcs1_one_line, public_key_one_line
from services.markets.alipay_common import trade_notify_url
from services.markets.alipay_notify import verify_async_notify
from services.markets.alipay_page_pay import build_page_pay_form_html
from services.markets.alipay_settings import AlipayEnvConfig
from services.markets.alipay_trade_query import alipay_trade_state, query_trade_by_out_trade_no


@pytest.fixture(scope="module", name="gateway_key")
def _gateway_key() -> rsa.RSAPrivateKey:
    """Local signing key for simulated Alipay messages."""
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture(scope="module", name="cfg")
def _cfg(gateway_key: rsa.RSAPrivateKey) -> AlipayEnvConfig:
    """The sandbox SDK client is never allowed to make a real payment request."""
    app_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return AlipayEnvConfig(
        app_id="9021000000000000",
        app_private_key=pkcs1_one_line(app_key),
        alipay_public_key=public_key_one_line(gateway_key.public_key()),
        sandbox=True,
        notify_base_url="https://pay.example.com",
        sign_scene="INDUSTRY|DIGITAL_MEDIA",
        personal_product_code="CYCLE_PAY_AUTH_P",
        seller_id="2088000000000001",
        app_cert_sn="app-cert-sn",
        alipay_root_cert_sn="root-cert-sn",
    )


def _signature(key: rsa.RSAPrivateKey, text: str) -> str:
    signature = key.sign(text.encode("utf-8"), padding.PKCS1v15(), hashes.SHA256())
    return base64.b64encode(signature).decode("ascii")


@pytest.mark.parametrize("deadline", [datetime(2027, 1, 1, 20, 30), datetime(2027, 1, 1, 20, 30, tzinfo=UTC)])
def test_sdk_form_uses_absolute_china_deadline(cfg: AlipayEnvConfig, deadline: datetime) -> None:
    """Reopening a UTC order cannot reset the relative cashier timer."""
    form = build_page_pay_form_html(
        cfg=cfg,
        out_trade_no="MG1",
        total_amount_yuan="19.90",
        subject="思维币 20",
        notify_url=trade_notify_url(cfg),
        return_url=None,
        expires_at=deadline,
    )
    assert cfg.server_url in form
    assert "method=alipay.trade.page.pay" in form and "sign_type=RSA2" in form
    assert 'name="app_cert_sn" value="app-cert-sn"' in form
    assert 'name="alipay_root_cert_sn" value="root-cert-sn"' in form
    assert '"time_expire":"2027-01-02 04:30:00"' in unescape(form)
    assert "timeout_express" not in form


@pytest.mark.parametrize("certificate", [False, True])
def test_sdk_trade_query_signed_response(
    cfg: AlipayEnvConfig, gateway_key: rsa.RSAPrivateKey, monkeypatch: pytest.MonkeyPatch, certificate: bool
) -> None:
    """Both gateway modes sign the original inner object, including its whitespace."""
    if not certificate:
        cfg = replace(cfg, app_cert_sn="", alipay_root_cert_sn="")
    body = (
        '{"code": "10000", "trade_status":"TRADE_SUCCESS", "subject":"思维币",'
        '"out_trade_no":"MG1","trade_no":"T1","total_amount":19.90,"buyer_user_id":"buyer"}'
    )
    metadata = '"alipay_cert_sn":"cert",' if certificate else ""
    envelope = f'{{"alipay_trade_query_response":{body},{metadata}"sign":"{_signature(gateway_key, body)}"}}'
    response = httpx2.Response(200, content=envelope.encode(), request=httpx2.Request("POST", cfg.server_url))
    post = Mock(return_value=response)
    monkeypatch.setattr(httpx2, "post", post)
    result = query_trade_by_out_trade_no(cfg, "MG1")
    assert result is not None and alipay_trade_state(result) == "paid"
    assert result["total_amount"] == "19.90"
    assert "seller_id" not in result
    post.assert_called_once()
    assert post.call_args.args == (cfg.server_url,)
    timeout = post.call_args.kwargs["timeout"]
    assert timeout.connect == 3 and timeout.read == timeout.write == 5
    params = parse_qs(post.call_args.kwargs["content"])
    assert params["sign"] and params["app_id"] == [cfg.app_id]
    assert params["method"] == ["alipay.trade.query"]
    assert ("app_cert_sn" in params) == certificate
    assert json.loads(params["biz_content"][0]) == {"out_trade_no": "MG1"}
    assert query_trade_by_out_trade_no(cfg, "MG2") is None


def test_sdk_query_waiting_and_unavailable(
    cfg: AlipayEnvConfig, gateway_key: rsa.RSAPrivateKey, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An unavailable gateway is distinct from a not-yet-created cashier trade."""
    body = '{"code":"40004","sub_code":"ACQ.TRADE_NOT_EXIST"}'
    sign = _signature(gateway_key, body)
    envelope = f'{{"alipay_trade_query_response":{body},"alipay_cert_sn":"cert","sign":"{sign}"}}'
    response = httpx2.Response(200, content=envelope.encode(), request=httpx2.Request("POST", cfg.server_url))
    post = Mock(side_effect=[response, httpx2.ReadTimeout("offline fixture")])
    monkeypatch.setattr(httpx2, "post", post)
    assert alipay_trade_state(query_trade_by_out_trade_no(cfg, "MG1")) == "waiting"
    assert query_trade_by_out_trade_no(cfg, "MG1") is None


def test_sdk_notify_decoded_form(cfg: AlipayEnvConfig, gateway_key: rsa.RSAPrivateKey) -> None:
    """Alipay signs decoded UTF-8 fields in lexical order without sign or sign_type."""
    fields = {
        "subject": "思维币 20",
        "seller_id": cfg.seller_id,
        "app_id": cfg.app_id,
        "sign_type": "RSA2",
        "trade_status": "TRADE_SUCCESS",
    }
    message = f"app_id={cfg.app_id}&seller_id={cfg.seller_id}&subject=思维币 20&trade_status=TRADE_SUCCESS"
    fields["sign"] = _signature(gateway_key, message)
    assert verify_async_notify(fields, cfg.alipay_public_key)
