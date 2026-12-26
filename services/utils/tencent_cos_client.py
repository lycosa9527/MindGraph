"""
Tencent Cloud Object Storage (COS) client helpers.

Auth: reuses TENCENT_SMS_SECRET_ID / TENCENT_SMS_SECRET_KEY (same CAM key as SMS/SES).
Bucket/region: COS_BUCKET / COS_REGION. COS_DOMAIN, when set, is the custom
hostname bound to that bucket (presign, public URLs, and browser CSP). App
objects use ``{env}/{module}/...`` (see ``config.cos_env_prefix``). Optional
per-module ``COS_*_PREFIX`` overrides and ``COS_SYNC_KEY_PREFIX`` (shared sync)
stay outside that tree.

Used by backup scheduler, document summary, Showcase media, Learning Space images, and COS mirror sync.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import tempfile
import time
from collections.abc import Iterator
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Union
from urllib.parse import quote, urlparse

from config.cos_env_prefix import cos_feature_prefix
from services.utils.error_types import BACKGROUND_INFRA_ERRORS, COS_SDK_ERRORS

try:
    from qcloud_cos import CosConfig, CosS3Client
    from qcloud_cos.cos_exception import CosClientError, CosServiceError
    from urllib3.exceptions import HTTPError as StreamError
except ImportError:
    CosConfig = None
    CosS3Client = None
    CosClientError = None
    CosServiceError = None
    StreamError = OSError

logger = logging.getLogger(__name__)

COS_SECRET_ID = os.getenv("TENCENT_SMS_SECRET_ID", "").strip()
COS_SECRET_KEY = os.getenv("TENCENT_SMS_SECRET_KEY", "").strip()
COS_BUCKET = os.getenv("COS_BUCKET", "").strip()
COS_REGION = os.getenv("COS_REGION", "ap-beijing").strip()
COS_DOMAIN = os.getenv("COS_DOMAIN", "").strip()
COS_KEY_PREFIX = cos_feature_prefix("backups", os.getenv("COS_KEY_PREFIX", ""))

# Copied from env.example; treat as unset so local uploads use disk instead of NoSuchBucket.
_PLACEHOLDER_COS_BUCKETS = frozenset(
    {
        "your-bucket-name-appid",
        "your-bucket-name",
    }
)
_COS_HOST_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
_COS_HOST_RE = re.compile(rf"^(?:{_COS_HOST_LABEL}\.)+[a-z]{{2,63}}$")


def cos_exc_call(exc: Exception, method: str, default: str) -> str:
    """Call optional qcloud COS exception method; getattr avoids incomplete stubs."""
    bound = getattr(exc, method, None)
    if not callable(bound):
        return default
    try:
        val = bound()
    except (AttributeError, TypeError, ValueError, RuntimeError):
        return default
    return str(val) if val is not None else default


def cos_sdk_available() -> bool:
    """True when cos-python-sdk-v5 is importable."""
    return CosConfig is not None and CosS3Client is not None


def cos_bucket_configured(bucket: Optional[str] = None) -> bool:
    """True when COS_BUCKET is a real name (not blank or env.example placeholder)."""
    value = (COS_BUCKET if bucket is None else bucket).strip()
    if not value:
        return False
    return value.lower() not in _PLACEHOLDER_COS_BUCKETS


def cos_credentials_configured() -> bool:
    """True when secret id/key and a real bucket are set."""
    return bool(COS_SECRET_ID and COS_SECRET_KEY and COS_REGION and cos_bucket_configured())


class _CosDomainWarning:
    """Remember which invalid COS_DOMAIN value was already logged."""

    __slots__ = ("invalid_raw",)

    def __init__(self) -> None:
        self.invalid_raw: Optional[str] = None


_COS_DOMAIN_WARNING = _CosDomainWarning()


def cos_custom_domain() -> str:
    """Hostname from COS_DOMAIN, or empty when unset or not a single host."""
    raw = COS_DOMAIN.strip()
    if not raw:
        return ""
    host = raw
    if "://" in raw:
        parsed = urlparse(raw)
        bare_path = parsed.path in {"", "/"}
        if parsed.scheme not in {"https", "http"} or not bare_path or parsed.query or parsed.fragment:
            host = ""
        else:
            host = parsed.hostname or ""
    elif "/" in raw or "@" in raw or ":" in raw or any(char.isspace() for char in raw):
        host = ""
    host = host.lower().rstrip(".")
    if not host or not _COS_HOST_RE.fullmatch(host):
        if _COS_DOMAIN_WARNING.invalid_raw != raw:
            logger.warning("[COS] COS_DOMAIN is not a hostname; using the default COS host")
            _COS_DOMAIN_WARNING.invalid_raw = raw
        return ""
    return host


def cos_virtual_host() -> str:
    """Default ``{bucket}.cos.{region}.myqcloud.com`` host, or empty when unset."""
    bucket = COS_BUCKET.strip()
    region = COS_REGION.strip()
    if not bucket or not region:
        return ""
    return f"{bucket}.cos.{region}.myqcloud.com"


def cos_public_hosts() -> frozenset[str]:
    """Hosts that serve this bucket. Custom domain plus the default virtual host."""
    hosts: set[str] = set()
    custom = cos_custom_domain()
    if custom:
        hosts.add(custom)
    virtual = cos_virtual_host()
    if virtual:
        hosts.add(virtual)
    return frozenset(hosts)


def cos_public_host_matches(host: str) -> bool:
    """True when ``host`` is the custom domain or the default virtual host."""
    name = host.strip().lower().rstrip(".")
    if ":" in name:
        name = name.split(":", 1)[0]
    return bool(name) and name in cos_public_hosts()


def cos_public_object_url(object_key: str) -> Optional[str]:
    """HTTPS URL for a public object. Custom domain when COS_DOMAIN is set."""
    host = cos_custom_domain() or cos_virtual_host()
    if not host:
        return None
    encoded = quote(object_key.lstrip("/"), safe="/")
    return f"https://{host}/{encoded}"


def cos_browser_csp_sources() -> str:
    """
    CSP host-sources for browser→COS (connect-src / media-src).

    Prefer the custom domain and the exact virtual-hosted-style endpoints for
    the configured bucket and region. Fall back to suffix wildcards when
    bucket/region are unset (local Vite meta / incomplete env).
    """
    sources: List[str] = []
    custom = cos_custom_domain()
    if custom:
        sources.append(f"https://{custom}")
    bucket = COS_BUCKET.strip()
    region = COS_REGION.strip()
    if bucket and region:
        sources.append(f"https://{bucket}.cos.{region}.myqcloud.com")
        sources.append(f"https://{bucket}.cos.{region}.tencentcos.cn")
        return " ".join(sources)
    if sources:
        return " ".join(sources)
    return "https://*.myqcloud.com https://*.tencentcos.cn"


def normalized_cos_prefix(prefix: Optional[str] = None) -> str:
    """Normalize key prefix without trailing slash."""
    raw = (prefix if prefix is not None else COS_KEY_PREFIX).strip().rstrip("/")
    return raw


def cos_object_key(relative_key: str, prefix: Optional[str] = None) -> str:
    """Build full object key under prefix."""
    rel = relative_key.lstrip("/")
    base = normalized_cos_prefix(prefix)
    if not base:
        return rel
    return f"{base}/{rel}"


class _CosClientHolder:
    """Process-wide CosS3Client cache (avoids per-request pool setup)."""

    __slots__ = ("client", "signature")

    def __init__(self) -> None:
        self.client: Optional[Any] = None
        self.signature: str = ""


_COS_CLIENT_HOLDER = _CosClientHolder()


def build_cos_config() -> Optional[Any]:
    """CosConfig for the current env, or None when the SDK or credentials are missing."""
    if not cos_sdk_available() or CosConfig is None:
        return None
    if not cos_credentials_configured():
        return None
    domain = cos_custom_domain()
    if domain:
        return CosConfig(
            Region=COS_REGION,
            SecretId=COS_SECRET_ID,
            SecretKey=COS_SECRET_KEY,
            Scheme="https",
            Domain=domain,
        )
    return CosConfig(
        Region=COS_REGION,
        SecretId=COS_SECRET_ID,
        SecretKey=COS_SECRET_KEY,
        Scheme="https",
    )


def _cos_client_signature() -> str:
    """Cache key for the process-wide client. Secret key stays out of this string."""
    return "|".join((COS_REGION, COS_SECRET_ID, COS_BUCKET, cos_custom_domain()))


def get_cos_client() -> Optional[Any]:
    """Return configured CosS3Client or None if unavailable.

    Reuses one client per process — CosS3Client construction logs connection-pool
    setup at DEBUG and is unnecessary per showcase asset request.
    """
    signature = _cos_client_signature()
    if _COS_CLIENT_HOLDER.client is not None and _COS_CLIENT_HOLDER.signature == signature:
        return _COS_CLIENT_HOLDER.client
    config = build_cos_config()
    if config is None or CosS3Client is None:
        _COS_CLIENT_HOLDER.client = None
        _COS_CLIENT_HOLDER.signature = ""
        return None
    _COS_CLIENT_HOLDER.client = CosS3Client(config)
    _COS_CLIENT_HOLDER.signature = signature
    return _COS_CLIENT_HOLDER.client


_MISSING_OBJECT_CODES = frozenset({"NoSuchKey", "NoSuchResource"})


def _is_missing_cos_object(exc: Exception) -> bool:
    """True when COS reports the object is gone (expired temp image, deleted key)."""
    if CosServiceError is None or not isinstance(exc, CosServiceError):
        return False
    return cos_exc_call(exc, "get_error_code", "") in _MISSING_OBJECT_CODES


def _is_retryable_cos_error(exc: Exception) -> bool:
    if CosClientError is None or CosServiceError is None:
        return False
    if isinstance(exc, CosServiceError):
        status_code = cos_exc_call(exc, "get_status_code", "")
        error_code = cos_exc_call(exc, "get_error_code", "")
        if status_code and str(status_code).startswith("5"):
            return True
        return error_code in ("SlowDown", "RequestLimitExceeded")
    if isinstance(exc, CosClientError):
        return True
    return False


def _cos_fetch_errors() -> tuple[type[Exception], ...]:
    """Exception types raised by the Tencent COS SDK (plus infra errors)."""
    errors: list[type[Exception]] = list(BACKGROUND_INFRA_ERRORS)
    if CosServiceError is not None:
        errors.append(CosServiceError)
    if CosClientError is not None:
        errors.append(CosClientError)
    return tuple(errors)


def _retry_cos_call(operation: str, func: Any, max_retries: int = 3) -> Any:
    last_exc: Optional[Exception] = None
    cos_errors = _cos_fetch_errors()
    for attempt in range(max_retries):
        try:
            return func()
        except cos_errors as exc:
            last_exc = exc
            if not _is_retryable_cos_error(exc) or attempt == max_retries - 1:
                raise
            delay = min(5.0 * (2**attempt), 30.0)
            logger.warning(
                "[COS] %s attempt %s/%s failed: %s. Retrying in %.1fs...",
                operation,
                attempt + 1,
                max_retries,
                exc,
                delay,
            )
            time.sleep(delay)
    if last_exc is not None:
        raise last_exc
    raise RuntimeError(f"COS {operation} failed")


def upload_file(
    local_path: Path,
    object_key: str,
    *,
    max_retries: int = 3,
    log_prefix: str = "[COS]",
    content_type: Optional[str] = None,
    acl: Optional[str] = None,
) -> bool:
    """Upload a local file to COS."""
    client = get_cos_client()
    if client is None:
        logger.error("%s SDK missing or credentials not configured", log_prefix)
        return False
    if not local_path.is_file():
        logger.error("%s Local file does not exist: %s", log_prefix, local_path)
        return False
    size_mb = local_path.stat().st_size / (1024 * 1024)

    def _do_upload() -> dict:
        params: Dict[str, Any] = {
            "Bucket": COS_BUCKET,
            "LocalFilePath": str(local_path),
            "Key": object_key,
            "PartSize": 1,
            "MAXThread": 10,
            "EnableMD5": False,
        }
        if content_type:
            params["ContentType"] = content_type
        if acl:
            params["ACL"] = acl
        return client.upload_file(**params)

    try:
        logger.info(
            "%s Uploading bucket=%s key=%s size=%.2f MB",
            log_prefix,
            COS_BUCKET,
            object_key,
            size_mb,
        )
        _retry_cos_call("upload", _do_upload, max_retries=max_retries)
        return True
    except _cos_fetch_errors() as exc:
        logger.error("%s Upload failed key=%s: %s", log_prefix, object_key, exc, exc_info=True)
        return False


def upload_bytes(
    data: bytes,
    object_key: str,
    *,
    max_retries: int = 3,
    log_prefix: str = "[COS]",
    content_type: Optional[str] = None,
    acl: Optional[str] = None,
    forbid_overwrite: bool = False,
    if_match: Optional[str] = None,
) -> bool:
    """Upload raw bytes to COS.

    ``acl`` is optional (for example ``public-read``). Callers that omit it
    keep the bucket default.
    """
    try:
        client = get_cos_client()
    except BACKGROUND_INFRA_ERRORS as exc:
        logger.error("%s Client unavailable: %s", log_prefix, exc)
        return False
    if client is None:
        return False

    def _do_put() -> dict:
        params: Dict[str, Any] = {"Bucket": COS_BUCKET, "Body": data, "Key": object_key}
        if content_type:
            params["ContentType"] = content_type
        if acl:
            params["ACL"] = acl
        if forbid_overwrite:
            params["ForbidOverwrite"] = "true"
        if if_match:
            params["IfMatch"] = if_match
        return client.put_object(**params)

    try:
        _retry_cos_call("put_object", _do_put, max_retries=max_retries)
        return True
    except _cos_fetch_errors() as exc:
        logger.error("%s put_object failed key=%s: %s", log_prefix, object_key, exc)
        return False


def download_file(
    object_key: str,
    local_path: Path,
    *,
    max_retries: int = 3,
    log_prefix: str = "[COS]",
) -> bool:
    """Download COS object to a local file."""
    client = get_cos_client()
    if client is None:
        return False
    local_path.parent.mkdir(parents=True, exist_ok=True)
    # Keep multipart resume records in a user-writable dir (avoid root-owned
    # ~/.cos_download_tmp_file from older sudo downloads).
    resume_dir = Path(tempfile.gettempdir()) / "mindgraph-cos-resume"
    resume_dir.mkdir(parents=True, exist_ok=True)

    def _do_download() -> None:
        client.download_file(
            Bucket=COS_BUCKET,
            Key=object_key,
            DestFilePath=str(local_path),
            DumpRecordDir=str(resume_dir),
        )

    try:
        _retry_cos_call("download", _do_download, max_retries=max_retries)
        return True
    except _cos_fetch_errors() as exc:
        if _is_missing_cos_object(exc):
            logger.debug("%s object missing key=%s", log_prefix, object_key)
            return False
        logger.error("%s Download failed key=%s: %s", log_prefix, object_key, exc)
        return False


def get_object_bytes(
    object_key: str,
    *,
    max_retries: int = 3,
    log_prefix: str = "[COS]",
    max_bytes: Optional[int] = None,
    raise_on_error: bool = False,
) -> Optional[bytes]:
    """
    Fetch object body as bytes.

    When ``max_bytes`` is set, only the first N bytes are read (Range request)
    so large Showcase objects are not pulled through the API process.
    With ``raise_on_error``, only a confirmed missing object returns None.
    Best-effort readers retain the historical None-on-error behavior.
    """
    client = get_cos_client()
    if client is None:
        if raise_on_error:
            raise OSError("COS client unavailable")
        return None

    fetch_errors = _cos_fetch_errors()
    last_error: Optional[Exception] = None
    for attempt in range(max_retries):
        try:
            params: Dict[str, Any] = {"Bucket": COS_BUCKET, "Key": object_key}
            if max_bytes is not None and max_bytes > 0:
                params["Range"] = f"bytes=0-{max_bytes - 1}"
            response = client.get_object(**params)
            with closing(response["Body"].get_raw_stream()) as stream:
                data = stream.read(max_bytes) if max_bytes and max_bytes > 0 else stream.read()
            if raise_on_error and not isinstance(data, bytes):
                raise OSError("Invalid COS response body")
            expected = response.get("Content-Length")
            if raise_on_error and expected is not None:
                want = int(expected)
                if max_bytes is not None and max_bytes > 0:
                    want = min(want, max_bytes)
                if len(data) != want:
                    raise OSError("Incomplete COS response body")
            if max_bytes is not None and len(data) > max_bytes:
                return data[:max_bytes]
            return data
        except (*fetch_errors, StreamError, KeyError) as exc:
            last_error = exc
            if _is_missing_cos_object(exc):
                logger.debug("%s object missing key=%s", log_prefix, object_key)
                return None
            if not _is_retryable_cos_error(exc) or attempt + 1 >= max_retries:
                break
            delay = min(5.0 * (2**attempt), 30.0)
            time.sleep(delay)

    if last_error is not None:
        logger.debug("%s get_object failed key=%s: %s", log_prefix, object_key, last_error)
    if raise_on_error:
        raise OSError("COS object read failed") from last_error
    return None


def open_object_stream(
    object_key: str,
    *,
    log_prefix: str = "[COS]",
) -> Optional[Any]:
    """
    Open a readable body stream for a COS object.

    Caller must ``close()`` the returned stream. Prefer chunked reads over
    ``get_object_bytes`` for large Showcase proxy responses.
    """
    client = get_cos_client()
    if client is None:
        return None
    try:
        response = client.get_object(Bucket=COS_BUCKET, Key=object_key)
        body = response.get("Body")
        if body is None:
            return None
        stream = body.get_raw_stream()
        if stream is None:
            return None
        return stream
    except _cos_fetch_errors() as exc:
        if _is_missing_cos_object(exc):
            logger.debug("%s object missing key=%s", log_prefix, object_key)
            return None
        logger.debug("%s open_object_stream failed key=%s: %s", log_prefix, object_key, exc)
        return None


def head_object(object_key: str) -> Optional[Dict[str, Any]]:
    """Return COS head_object metadata or None."""
    client = get_cos_client()
    if client is None:
        return None
    try:
        return client.head_object(Bucket=COS_BUCKET, Key=object_key)
    except _cos_fetch_errors():
        return None


def object_exists(object_key: str) -> bool:
    """True if object exists in bucket."""
    return head_object(object_key) is not None


def get_json(object_key: str) -> Optional[Dict[str, Any]]:
    """Download and parse JSON object."""
    raw = get_object_bytes(object_key)
    if raw is None:
        return None
    try:
        parsed = json.loads(raw.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None
    if isinstance(parsed, dict):
        return parsed
    return None


def put_json(object_key: str, payload: Dict[str, Any], *, acl: Optional[str] = None) -> bool:
    """Upload dict as JSON."""
    data = json.dumps(payload, indent=2).encode("utf-8")
    if acl:
        return upload_bytes(data, object_key, content_type="application/json", acl=acl)
    return upload_bytes(data, object_key)


def delete_object(object_key: str) -> bool:
    """Delete a single COS object."""
    client = get_cos_client()
    if client is None:
        return False
    try:
        client.delete_object(Bucket=COS_BUCKET, Key=object_key)
        return True
    except _cos_fetch_errors() as exc:
        logger.warning("[COS] delete_object failed key=%s: %s", object_key, exc)
        return False


def generate_presigned_put_url(
    object_key: str,
    *,
    expired: int = 900,
    content_type: Optional[str] = None,
    headers: Optional[Dict[str, str]] = None,
) -> Optional[str]:
    """
    Short-lived presigned PUT URL for browser→COS uploads (private bucket).

    ``Content-Type`` is signed via Headers (not query Params) so browser PUTs that
    send the same header match the signature. ``expired`` is TTL in seconds.
    Callers must not embed durable COS URLs in API JSON.
    """
    client = get_cos_client()
    if client is None:
        return None
    signed_headers: Dict[str, str] = {}
    if headers:
        signed_headers.update(headers)
    if content_type:
        signed_headers.setdefault("Content-Type", content_type)
    try:
        return client.get_presigned_url(
            Method="PUT",
            Bucket=COS_BUCKET,
            Key=object_key,
            Expired=expired,
            Headers=signed_headers or None,
        )
    except BACKGROUND_INFRA_ERRORS as exc:
        logger.error("[COS] presigned PUT failed key=%s: %s", object_key, exc)
        return None


def generate_presigned_get_url(
    object_key: str,
    *,
    expired: int = 300,
    response_content_disposition: Optional[str] = None,
) -> Optional[str]:
    """
    Short-lived presigned GET URL for authenticated downloads (private bucket).

    Prefer returning this only as a redirect Location, never as a durable API field.
    """
    client = get_cos_client()
    if client is None:
        return None
    params: Dict[str, Any] = {}
    if response_content_disposition:
        params["response-content-disposition"] = response_content_disposition
    try:
        return client.get_presigned_url(
            Method="GET",
            Bucket=COS_BUCKET,
            Key=object_key,
            Expired=expired,
            Params=params or None,
        )
    except BACKGROUND_INFRA_ERRORS as exc:
        logger.error("[COS] presigned GET failed key=%s: %s", object_key, exc)
        return None


def _prefix_objects(prefix: str) -> Iterator[dict]:
    """Read all pages or raise. Never return a partial inventory as complete."""
    client = get_cos_client()
    if client is None:
        raise OSError("COS client unavailable")
    marker = ""
    seen: set[str] = set()
    while True:
        page = client.list_objects(Bucket=COS_BUCKET, Prefix=prefix, Marker=marker)
        for obj in page.get("Contents", []):
            if obj["Key"].startswith(prefix):
                yield obj
        truncated = str(page["IsTruncated"]).lower()
        if truncated == "false":
            return
        marker = page.get("NextMarker")
        if truncated != "true" or not isinstance(marker, str) or not marker or marker in seen:
            raise OSError("Incomplete COS listing")
        seen.add(marker)


def list_prefix(
    prefix: str,
    *,
    suffix_filter: Optional[str] = None,
    contains_filter: Optional[str] = None,
    raise_on_error: bool = False,
) -> List[Dict[str, Any]]:
    """
    List objects under prefix.

    Returns list of {key, size, last_modified, filename}. Strict callers
    retain the exact prefix (including any directory boundary) and get an
    error instead of an empty inventory if any page cannot be read.
    """
    normalized = prefix if raise_on_error else prefix.rstrip("/")
    results: List[Dict[str, Any]] = []
    try:
        for obj in _prefix_objects(normalized):
            key = obj["Key"]
            if suffix_filter and not key.endswith(suffix_filter):
                continue
            if contains_filter and contains_filter not in key:
                continue
            results.append(
                {
                    "key": key,
                    "size": int(obj.get("Size", 0)),
                    "last_modified": obj.get("LastModified"),
                    "filename": key.rsplit("/", 1)[-1],
                }
            )
    except (*BACKGROUND_INFRA_ERRORS, *COS_SDK_ERRORS, KeyError) as exc:
        if raise_on_error:
            raise OSError("COS listing failed") from exc
        logger.error("[COS] list_objects failed prefix=%s: %s", normalized, exc)
        return []

    return results


def parse_cos_timestamp(value: Union[str, datetime, None]) -> Optional[datetime]:
    """Parse COS LastModified into datetime."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        timestamp_str = value.replace("Z", "")
        try:
            if "." in timestamp_str:
                return datetime.strptime(timestamp_str, "%Y-%m-%dT%H:%M:%S.%f")
            return datetime.strptime(timestamp_str, "%Y-%m-%dT%H:%M:%S")
        except ValueError:
            try:
                return datetime.fromisoformat(timestamp_str)
            except ValueError:
                return None
    return None


def sha256_hex(data: bytes) -> str:
    """SHA-256 hex digest."""
    return hashlib.sha256(data).hexdigest()


def test_cos_connection() -> Dict[str, Any]:
    """
    Probe COS connectivity.

    Returns {ok, configured, sdk_available, error}.
    """
    result: Dict[str, Any] = {
        "ok": False,
        "configured": cos_credentials_configured(),
        "sdk_available": cos_sdk_available(),
        "bucket": COS_BUCKET or None,
        "region": COS_REGION or None,
        "key_prefix": normalized_cos_prefix(),
        "error": None,
    }
    if not result["sdk_available"]:
        result["error"] = "cos_sdk_missing"
        return result
    if not result["configured"]:
        result["error"] = "cos_not_configured"
        return result
    client = get_cos_client()
    if client is None:
        result["error"] = "client_init_failed"
        return result
    try:
        prefix = normalized_cos_prefix()
        client.list_objects(Bucket=COS_BUCKET, Prefix=prefix, MaxKeys=1)
        result["ok"] = True
    except BACKGROUND_INFRA_ERRORS as exc:
        result["error"] = str(exc)
    return result
