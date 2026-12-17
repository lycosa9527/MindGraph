"""Member Gemini adapter (official generateContent)."""

from __future__ import annotations

import json
import logging
from typing import Any, AsyncGenerator, Dict, List, Optional

import httpx2

from services.infrastructure.http.error_handler import LLMProviderError, LLMTimeoutError
from services.llm.error_parsers.org_custom_llm_error_parser import (
    parse_error_json,
    raise_org_custom_llm_http_error,
)
from services.llm.org_custom_llm_constants import API_TYPE_GEMINI
from services.llm.vision_content import gemini_parts
from services.llm.org_custom_llm_urls import gemini_action_url
from services.utils.error_types import BACKGROUND_INFRA_ERRORS

logger = logging.getLogger(__name__)

_PROVIDER = API_TYPE_GEMINI


def _gemini_body(messages: List[Dict], temperature: float, max_tokens: int) -> Dict[str, Any]:
    system: List[str] = []
    contents: List[Dict[str, Any]] = []
    for message in messages:
        if not isinstance(message, dict):
            continue
        role = str(message.get("role") or "user")
        parts = gemini_parts(message.get("content"))
        text = "".join(part["text"] for part in parts if isinstance(part.get("text"), str))
        if role == "system":
            if text:
                system.append(text)
            continue
        if not parts:
            parts = [{"text": " "}]
        contents.append(
            {
                "role": "model" if role == "assistant" else "user",
                "parts": parts,
            }
        )
    if not contents:
        contents.append({"role": "user", "parts": [{"text": "ping"}]})
    body: Dict[str, Any] = {
        "contents": contents,
        "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens},
    }
    if system:
        body["systemInstruction"] = {"parts": [{"text": "\n".join(system)}]}
    return body


def _candidate_text(payload: Dict[str, Any]) -> str:
    candidates = payload.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        return ""
    content = candidates[0].get("content") if isinstance(candidates[0], dict) else None
    parts = content.get("parts") if isinstance(content, dict) else None
    if not isinstance(parts, list):
        return ""
    chunks: List[str] = []
    for part in parts:
        if isinstance(part, dict) and isinstance(part.get("text"), str):
            chunks.append(part["text"])
    return "".join(chunks)


class OrgGeminiClient:
    """Official Gemini client parameterized by the member's key and model."""

    def __init__(self, api_key: str, base_url: str, model: str) -> None:
        self.model_name = model
        self._api_key = api_key
        self._base_url = base_url
        self.default_temperature = 0.7

    def _headers(self) -> Dict[str, str]:
        return {"x-goog-api-key": self._api_key, "Content-Type": "application/json"}

    async def _raise_for_status(self, response: httpx2.Response) -> None:
        if response.status_code < 400:
            return
        raw = response.text
        raise_org_custom_llm_http_error(
            response.status_code,
            raw,
            provider=_PROVIDER,
            error_data=parse_error_json(raw) or None,
        )

    async def chat_completion(
        self,
        messages: List[Dict],
        temperature: Optional[float] = None,
        max_tokens: int = 1000,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """POST generateContent and return {content, usage}."""
        del kwargs
        heat = self.default_temperature if temperature is None else temperature
        url = gemini_action_url(self._base_url, self.model_name, stream=False)
        body = _gemini_body(messages, heat, max_tokens)
        try:
            async with httpx2.AsyncClient(timeout=60.0) as client:
                response = await client.post(url, headers=self._headers(), json=body)
        except BACKGROUND_INFRA_ERRORS as exc:
            raise LLMTimeoutError(str(exc)) from exc
        await self._raise_for_status(response)
        payload = response.json()
        content = _candidate_text(payload if isinstance(payload, dict) else {})
        if not content:
            raise LLMProviderError(
                "Gemini returned empty content",
                provider=_PROVIDER,
                error_code="empty_content",
            )
        return {"content": content, "usage": {}}

    async def probe(self) -> None:
        """One short generateContent. HTTP success is enough."""
        url = gemini_action_url(self._base_url, self.model_name, stream=False)
        body = _gemini_body([{"role": "user", "content": "ping"}], 0, 1)
        try:
            async with httpx2.AsyncClient(timeout=60.0) as client:
                response = await client.post(url, headers=self._headers(), json=body)
        except BACKGROUND_INFRA_ERRORS as exc:
            raise LLMTimeoutError(str(exc)) from exc
        await self._raise_for_status(response)

    async def async_stream_chat_completion(
        self,
        messages: List[Dict],
        temperature: Optional[float] = None,
        max_tokens: int = 1000,
        enable_thinking: bool = False,
        **kwargs: Any,
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """Stream generateContent tokens."""
        del enable_thinking, kwargs
        heat = self.default_temperature if temperature is None else temperature
        url = gemini_action_url(self._base_url, self.model_name, stream=True)
        try:
            async with httpx2.AsyncClient(timeout=120.0) as client:
                async with client.stream(
                    "POST",
                    url,
                    headers=self._headers(),
                    json=_gemini_body(messages, heat, max_tokens),
                ) as response:
                    if response.status_code >= 400:
                        raw = (await response.aread()).decode("utf-8", errors="replace")
                        raise_org_custom_llm_http_error(
                            response.status_code,
                            raw,
                            provider=_PROVIDER,
                            error_data=parse_error_json(raw) or None,
                        )
                    async for line in response.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if not data:
                            continue
                        try:
                            payload = json.loads(data)
                        except json.JSONDecodeError:
                            continue
                        if isinstance(payload, dict):
                            text = _candidate_text(payload)
                            if text:
                                yield {"type": "token", "content": text}
        except BACKGROUND_INFRA_ERRORS as exc:
            raise LLMTimeoutError(str(exc)) from exc
