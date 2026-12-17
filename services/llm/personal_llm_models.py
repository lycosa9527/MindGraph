"""List model ids from a member's own endpoint."""

from __future__ import annotations

import json
from typing import Any

import httpx2

from services.infrastructure.http.error_handler import LLMProviderError, LLMTimeoutError
from services.llm.error_parsers.org_custom_llm_error_parser import (
    parse_error_json,
    raise_org_custom_llm_http_error,
)
from services.llm.org_custom_llm_constants import (
    ANTHROPIC_VERSION,
    API_TYPE_ANTHROPIC,
    API_TYPE_GEMINI,
)
from services.llm.org_custom_llm_urls import gemini_root, validated_api_root
from services.utils.error_types import BACKGROUND_INFRA_ERRORS

_MODEL_LIMIT = 2000


def _models_url(api_type: str, root: str) -> str:
    if api_type == API_TYPE_GEMINI:
        return f"{gemini_root(root)}/models"
    if api_type == API_TYPE_ANTHROPIC:
        if root.endswith("/v1"):
            return f"{root}/models"
        return f"{root}/v1/models"
    return f"{root}/models"


def _headers(api_type: str, api_key: str) -> dict[str, str]:
    if api_type == API_TYPE_ANTHROPIC:
        return {"x-api-key": api_key, "anthropic-version": ANTHROPIC_VERSION}
    if api_type == API_TYPE_GEMINI:
        return {"x-goog-api-key": api_key}
    return {"Authorization": f"Bearer {api_key}"}


def catalog_model_ids(payload: Any) -> list[str]:
    """Read model ids from an OpenAI, Anthropic, or Gemini catalog body."""
    rows: Any = []
    if isinstance(payload, dict):
        rows = payload.get("data") or payload.get("models") or []
    if not isinstance(rows, list):
        return []
    found: list[str] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        raw = row.get("id") or row.get("name") or ""
        text = str(raw).strip()
        if text.startswith("models/"):
            text = text.split("/", 1)[1]
        if text and text not in found:
            found.append(text)
        if len(found) >= _MODEL_LIMIT:
            break
    return found


async def list_personal_llm_models(api_type: str, base_url: str, api_key: str) -> list[str]:
    """GET the provider's model catalog. The URL must already be a safe API root."""
    root = gemini_root(base_url) if api_type == API_TYPE_GEMINI else validated_api_root(base_url)
    if not root or not api_key.strip():
        raise LLMProviderError("Missing model catalog credentials", provider=api_type, error_code="incomplete")
    url = _models_url(api_type, root)
    try:
        async with httpx2.AsyncClient(timeout=20.0) as client:
            response = await client.get(url, headers=_headers(api_type, api_key.strip()))
    except BACKGROUND_INFRA_ERRORS as exc:
        raise LLMTimeoutError(str(exc)) from exc
    if response.status_code >= 400:
        raw = response.text
        raise_org_custom_llm_http_error(
            response.status_code,
            raw,
            provider=api_type,
            error_data=parse_error_json(raw) or None,
        )
    try:
        payload = response.json()
    except json.JSONDecodeError as exc:
        raise LLMProviderError(
            "Model catalog was not JSON",
            provider=api_type,
            error_code="invalid_catalog",
        ) from exc
    return catalog_model_ids(payload)
