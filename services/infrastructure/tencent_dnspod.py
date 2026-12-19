"""Async Tencent DNSPod Cloud API (2021-03-23) via TC3-HMAC-SHA256.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import time
from datetime import datetime, timezone
from typing import Any, Optional

import httpx2

from services.utils.error_types import JSON_PARSE_ERRORS

logger = logging.getLogger(__name__)

DNSPOD_HOST = "dnspod.tencentcloudapi.com"
DNSPOD_SERVICE = "dnspod"
DNSPOD_VERSION = "2021-03-23"
REQUEST_TIMEOUT_SECONDS = 15.0
SCHOOL_DNS_REMARK_PREFIX = "mindgraph-org:"


class TencentDnspodApiError(Exception):
    """Cloud API transport or Error payload."""


def dnspod_secret_id() -> str:
    """CAM SecretId for DNSPod. Falls back to the shared SMS pair."""
    return os.getenv("DNSPOD_SECRET_ID", "").strip() or os.getenv("TENCENT_SMS_SECRET_ID", "").strip()


def dnspod_secret_key() -> str:
    """CAM SecretKey for DNSPod. Falls back to the shared SMS pair."""
    return os.getenv("DNSPOD_SECRET_KEY", "").strip() or os.getenv("TENCENT_SMS_SECRET_KEY", "").strip()


def dnspod_credentials_configured() -> bool:
    """True when both CAM values are present."""
    return bool(dnspod_secret_id() and dnspod_secret_key())


def school_dns_remark(org_id: int) -> str:
    """Remark stored on records this app owns."""
    return f"{SCHOOL_DNS_REMARK_PREFIX}{org_id}"


def _sign(key: bytes, msg: str) -> bytes:
    """HMAC-SHA256 digest for one TC3 signing step."""
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def build_dnspod_authorization(
    secret_id: str,
    secret_key: str,
    action: str,
    timestamp: int,
    payload: str,
) -> str:
    """Build the TC3 Authorization header for a DNSPod action."""
    date = datetime.fromtimestamp(timestamp, tz=timezone.utc).strftime("%Y-%m-%d")
    content_type = "application/json"
    canonical_headers = f"content-type:{content_type}\nhost:{DNSPOD_HOST}\nx-tc-action:{action.lower()}\n"
    signed_headers = "content-type;host;x-tc-action"
    hashed_payload = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    canonical_request = f"POST\n/\n\n{canonical_headers}\n{signed_headers}\n{hashed_payload}"
    algorithm = "TC3-HMAC-SHA256"
    credential_scope = f"{date}/{DNSPOD_SERVICE}/tc3_request"
    hashed_canonical = hashlib.sha256(canonical_request.encode("utf-8")).hexdigest()
    string_to_sign = f"{algorithm}\n{timestamp}\n{credential_scope}\n{hashed_canonical}"
    secret_date = _sign(f"TC3{secret_key}".encode("utf-8"), date)
    secret_service = _sign(secret_date, DNSPOD_SERVICE)
    secret_signing = _sign(secret_service, "tc3_request")
    signature = hmac.new(secret_signing, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()
    return (
        f"{algorithm} Credential={secret_id}/{credential_scope}, SignedHeaders={signed_headers}, Signature={signature}"
    )


async def call_dnspod_api(
    action: str,
    body: dict[str, Any],
    client: Optional[httpx2.AsyncClient] = None,
) -> dict[str, Any]:
    """POST one DNSPod action and return the Response object."""
    secret_id = dnspod_secret_id()
    secret_key = dnspod_secret_key()
    if not secret_id or not secret_key:
        raise TencentDnspodApiError("missing_credentials")
    payload = json.dumps(body, separators=(",", ":"), ensure_ascii=False)
    timestamp = int(time.time())
    headers = {
        "Authorization": build_dnspod_authorization(secret_id, secret_key, action, timestamp, payload),
        "Content-Type": "application/json",
        "Host": DNSPOD_HOST,
        "X-TC-Action": action,
        "X-TC-Timestamp": str(timestamp),
        "X-TC-Version": DNSPOD_VERSION,
    }
    owns_client = client is None
    http_client = client or httpx2.AsyncClient(timeout=httpx2.Timeout(REQUEST_TIMEOUT_SECONDS))
    try:
        response = await http_client.post(f"https://{DNSPOD_HOST}", content=payload, headers=headers)
    except httpx2.TimeoutException as exc:
        logger.error("DNSPod %s timeout", action)
        raise TencentDnspodApiError("timeout") from exc
    except httpx2.HTTPError as exc:
        logger.error("DNSPod %s HTTP error: %s", action, exc)
        raise TencentDnspodApiError("http_error") from exc
    finally:
        if owns_client:
            await http_client.aclose()

    if response.status_code != 200:
        logger.error("DNSPod %s non-200: %s %s", action, response.status_code, response.text[:200])
        raise TencentDnspodApiError("http_status")

    try:
        result = response.json()
    except JSON_PARSE_ERRORS as exc:
        logger.error("DNSPod %s JSON parse error: %s", action, exc)
        raise TencentDnspodApiError("invalid_json") from exc

    resp_data = result.get("Response")
    if not isinstance(resp_data, dict):
        raise TencentDnspodApiError("invalid_response")

    error = resp_data.get("Error")
    if isinstance(error, dict):
        error_code = str(error.get("Code", "Unknown"))
        logger.error(
            "DNSPod Cloud API error: action=%s code=%s msg=%s request_id=%s",
            action,
            error_code,
            error.get("Message", ""),
            resp_data.get("RequestId"),
        )
        raise TencentDnspodApiError(error_code)

    return resp_data


def _normalize_record_value(value: str) -> str:
    """Compare CNAME values with or without a trailing dot."""
    return value.strip().lower().rstrip(".")


async def list_subdomain_records(domain: str, subdomain: str) -> list[dict[str, Any]]:
    """Return DNSPod records for one host label."""
    try:
        payload = await call_dnspod_api(
            "DescribeRecordList",
            {"Domain": domain, "Subdomain": subdomain, "Offset": 0, "Limit": 100},
        )
    except TencentDnspodApiError as exc:
        if str(exc) in {"ResourceNotFound.NoDataOfRecord", "InvalidParameter.DomainRecordNotExist"}:
            return []
        raise
    rows = payload.get("RecordList") or []
    return [row for row in rows if isinstance(row, dict)]


def _cname_value(target: str) -> str:
    """DNSPod CNAME values keep a trailing dot."""
    return target if target.endswith(".") else f"{target}."


async def _modify_school_cname(
    *,
    domain: str,
    subdomain: str,
    record_id: int,
    target: str,
    remark: str,
) -> None:
    """Point an owned record at the school CNAME target and stamp the remark."""
    await call_dnspod_api(
        "ModifyRecord",
        {
            "Domain": domain,
            "RecordId": record_id,
            "SubDomain": subdomain,
            "RecordType": "CNAME",
            "RecordLine": "默认",
            "Value": _cname_value(target),
            "Remark": remark,
        },
    )


async def ensure_school_cname(
    *,
    domain: str,
    subdomain: str,
    target: str,
    org_id: int,
) -> None:
    """Create or reuse the school CNAME. Refuse records this app does not own."""
    remark = school_dns_remark(org_id)
    wanted = _normalize_record_value(target)
    existing = await list_subdomain_records(domain, subdomain)
    owned = None
    for row in existing:
        record_type = str(row.get("Type") or "").upper()
        value = _normalize_record_value(str(row.get("Value") or ""))
        row_remark = str(row.get("Remark") or "")
        if row_remark.startswith(SCHOOL_DNS_REMARK_PREFIX) and row_remark != remark:
            raise TencentDnspodApiError("record_owned_by_other_org")
        if row_remark and row_remark != remark:
            raise TencentDnspodApiError("record_exists")
        if not row_remark and not (record_type == "CNAME" and value == wanted):
            raise TencentDnspodApiError("record_exists")
        owned = row
    if owned is not None:
        record_id = int(owned.get("RecordId") or 0)
        current_value = _normalize_record_value(str(owned.get("Value") or ""))
        current_type = str(owned.get("Type") or "").upper()
        current_remark = str(owned.get("Remark") or "")
        needs_modify = current_type != "CNAME" or current_value != wanted or current_remark != remark
        if record_id and needs_modify:
            await _modify_school_cname(
                domain=domain,
                subdomain=subdomain,
                record_id=record_id,
                target=target,
                remark=remark,
            )
        return
    await call_dnspod_api(
        "CreateRecord",
        {
            "Domain": domain,
            "SubDomain": subdomain,
            "RecordType": "CNAME",
            "RecordLine": "默认",
            "Value": _cname_value(target),
            "TTL": 600,
            "Remark": remark,
        },
    )


async def delete_school_cname(*, domain: str, subdomain: str, org_id: int) -> None:
    """Delete the school CNAME when this app owns it."""
    remark = school_dns_remark(org_id)
    existing = await list_subdomain_records(domain, subdomain)
    for row in existing:
        row_remark = str(row.get("Remark") or "")
        record_id = int(row.get("RecordId") or 0)
        if record_id and row_remark == remark:
            await call_dnspod_api("DeleteRecord", {"Domain": domain, "RecordId": record_id})
