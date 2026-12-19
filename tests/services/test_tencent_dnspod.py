"""DNSPod school-host helpers."""

from __future__ import annotations

import pytest

from services.infrastructure import tencent_dnspod


def test_build_dnspod_authorization_uses_tc3() -> None:
    """The header names the DNSPod service and the caller SecretId."""
    header = tencent_dnspod.build_dnspod_authorization(
        "AKIDexample",
        "secret",
        "CreateRecord",
        1_700_000_000,
        "{}",
    )
    assert header.startswith("TC3-HMAC-SHA256 Credential=AKIDexample/")
    assert "/dnspod/tc3_request" in header


@pytest.mark.asyncio
async def test_ensure_school_cname_creates_when_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    """A missing label becomes a CNAME owned by this organization."""
    calls: list[tuple[str, dict]] = []

    async def _fake_call(action: str, body: dict) -> dict:
        calls.append((action, body))
        if action == "DescribeRecordList":
            return {"RecordList": []}
        return {"RecordId": 1}

    monkeypatch.setattr(tencent_dnspod, "call_dnspod_api", _fake_call)
    await tencent_dnspod.ensure_school_cname(
        domain="mindspringedu.com",
        subdomain="yannan",
        target="www.mindspringedu.com.",
        org_id=7,
    )
    created = calls[-1]
    assert created[0] == "CreateRecord"
    assert created[1]["SubDomain"] == "yannan"
    assert created[1]["RecordType"] == "CNAME"
    assert created[1]["Remark"] == "mindgraph-org:7"


@pytest.mark.asyncio
async def test_ensure_school_cname_refuses_an_unrelated_record(monkeypatch: pytest.MonkeyPatch) -> None:
    """A hand-made DNS row is not overwritten."""

    async def _fake_call(action: str, body: dict) -> dict:
        assert action == "DescribeRecordList"
        assert body["Subdomain"] == "dify"
        return {"RecordList": [{"Type": "A", "Value": "1.2.3.4", "Remark": "", "RecordId": 9}]}

    monkeypatch.setattr(tencent_dnspod, "call_dnspod_api", _fake_call)
    with pytest.raises(tencent_dnspod.TencentDnspodApiError, match="record_exists"):
        await tencent_dnspod.ensure_school_cname(
            domain="mindspringedu.com",
            subdomain="dify",
            target="www.mindspringedu.com.",
            org_id=7,
        )


@pytest.mark.asyncio
async def test_ensure_school_cname_refuses_another_org(monkeypatch: pytest.MonkeyPatch) -> None:
    """A CNAME stamped for another school is not reused."""

    async def _fake_call(action: str, body: dict) -> dict:
        assert action == "DescribeRecordList"
        assert body["Subdomain"] == "yannan"
        return {
            "RecordList": [
                {
                    "Type": "CNAME",
                    "Value": "www.mindspringedu.com.",
                    "Remark": "mindgraph-org:8",
                    "RecordId": 11,
                }
            ]
        }

    monkeypatch.setattr(tencent_dnspod, "call_dnspod_api", _fake_call)
    with pytest.raises(tencent_dnspod.TencentDnspodApiError, match="record_owned_by_other_org"):
        await tencent_dnspod.ensure_school_cname(
            domain="mindspringedu.com",
            subdomain="yannan",
            target="www.mindspringedu.com.",
            org_id=7,
        )
