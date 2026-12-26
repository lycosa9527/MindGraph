"""
Volcengine LLM Clients

Client for the Volcengine ARK API.

``VolcengineClient`` calls endpoint ids and model ids (DeepSeek, GLM Flash, Doubao)
through the OpenAI-compatible API.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import logging
import re
from typing import Any, AsyncGenerator, Dict, List, Optional

from openai import APIConnectionError, APIStatusError, AsyncOpenAI, RateLimitError

from clients.llm.base import (
    as_openai_chat_messages,
    extract_usage_from_openai_completion,
    extract_usage_from_stream_chunk,
    raise_openai_transport_error,
)
from clients.llm.structured_output import apply_structured_output
from config.llm_config import CHAT_TIMEOUT_SECONDS
from config.settings import config
from services.infrastructure.http.error_handler import (
    LLMProviderError,
    LLMRateLimitError,
)
from services.infrastructure.utils.ark_thinking import volcengine_thinking_extra
from services.llm.error_parsers.doubao_error_parser import parse_and_raise_doubao_error
from services.llm.openai_chat_wire import chat_raw_result, take_openai_extras
from services.utils.error_types import BACKGROUND_INFRA_ERRORS

logger = logging.getLogger(__name__)


def _is_unsupported_structured_output_error(exc: BaseException) -> bool:
    """Return True when Volcengine rejects response_format / structured output."""
    message = str(exc).lower()
    needles = (
        "response_format",
        "structured output",
        "json_object",
        "json_schema",
        "text.format",
    )
    return any(needle in message for needle in needles)


class VolcengineClient:
    """
    Volcengine ARK client using endpoint IDs for higher RPM.

    Uses OpenAI-compatible API with endpoint IDs instead of model names
    to achieve higher request limits.

    Supports: ark-deepseek, ark-kimi, ark-doubao
    """

    # Endpoint mapping for higher RPM
    # Maps model aliases to environment variable names for error messages
    ENDPOINT_MAP = {
        "ark-qwen": "ARK_QWEN_ENDPOINT",
        "ark-deepseek": "ARK_DEEPSEEK_ENDPOINT",
        "ark-kimi": "GLM_FLASH_MODEL",
        "ark-doubao": "ARK_DOUBAO_ENDPOINT",
    }

    def __init__(self, model_alias: str):
        """
        Initialize Volcengine client.

        Args:
            model_alias: Model alias ('ark-deepseek', 'ark-kimi', 'ark-doubao')

        Raises:
            ValueError: If ARK_API_KEY is not configured
        """
        self.api_key = config.ARK_API_KEY
        self.base_url = config.ARK_BASE_URL
        self.model_alias = model_alias
        self.timeout = CHAT_TIMEOUT_SECONDS

        # Validate API key is configured
        if not self.api_key:
            raise ValueError(
                f"ARK_API_KEY not configured for {model_alias}. Please set ARK_API_KEY in your environment variables."
            )

        # Map alias to endpoint ID (higher RPM!)
        self.endpoint_id = self._get_endpoint_id(model_alias)

        # DIVERSITY FIX: Moderate temperature
        self.default_temperature = 0.8

        # Initialize AsyncOpenAI client
        self.client = AsyncOpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
            timeout=self.timeout,
            max_retries=0,
        )

        logger.debug(
            "[VolcengineClient] VolcengineClient initialized: %s → endpoint=%s",
            model_alias,
            self.endpoint_id,
        )

    def _get_endpoint_id(self, alias: str) -> str:
        """
        Map model alias to Volcengine endpoint ID.

        Endpoint IDs provide higher RPM than direct model names!

        Uses config properties for consistency with other configuration values.
        Endpoint IDs must be configured in environment variables (see env.example).
        """
        if alias == "ark-kimi":
            name = str(config.GLM_FLASH_MODEL or "").strip()
            if not name:
                raise ValueError("GLM_FLASH_MODEL is empty. Set a Volcengine model id or endpoint.")
            return name
        if alias == "ark-doubao21":
            # Canvas Doubao. Not the 1.5 pro endpoint in ARK_DOUBAO_ENDPOINT.
            name = str(config.DOUBAO_MODEL or "").strip()
            if not name:
                raise ValueError("DOUBAO_MODEL is empty. Set a Volcengine model id or endpoint.")
            return name

        endpoint_map = {
            "ark-deepseek": config.ARK_DEEPSEEK_ENDPOINT,
            "ark-doubao": config.ARK_DOUBAO_ENDPOINT,
        }

        # Get endpoint from config (reads from env var)
        endpoint = endpoint_map.get(alias)

        # Validate endpoint is configured (not empty and not dummy value)
        if not endpoint or endpoint == "ep-20250101000000-dummy":
            raise ValueError(
                f"ARK endpoint ID not configured for {alias}. "
                f"Please set {self.ENDPOINT_MAP.get(alias, 'ENDPOINT')} in your environment variables. "
                "See env.example for configuration details."
            )

        return endpoint

    async def async_chat_completion(
        self,
        messages: List[Dict],
        temperature: Optional[float] = None,
        max_tokens: int = 2000,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """
        Non-streaming chat completion using endpoint ID.

        Args:
            messages: List of message dictionaries
            temperature: Sampling temperature
            max_tokens: Maximum tokens
            **kwargs: Optional extras (e.g. response_format). Retries once without
                response_format when the endpoint rejects structured output.

        Returns:
            Dict with 'content' and 'usage' keys
        """
        extras = take_openai_extras(kwargs)
        response_format = kwargs.pop("response_format", None)
        enable_thinking = bool(kwargs.pop("enable_thinking", False))
        try:
            return await self._chat_completion_once(
                messages,
                temperature=temperature,
                max_tokens=max_tokens,
                response_format=response_format,
                enable_thinking=enable_thinking,
                extras=extras,
            )
        except LLMProviderError as exc:
            if response_format is None or not _is_unsupported_structured_output_error(exc):
                raise
            logger.warning(
                "Volcengine %s rejected response_format; retrying without structured output: %s",
                self.model_alias,
                exc,
            )
            return await self._chat_completion_once(
                messages,
                temperature=temperature,
                max_tokens=max_tokens,
                response_format=None,
                enable_thinking=enable_thinking,
                extras=extras,
            )

    async def _chat_completion_once(
        self,
        messages: List[Dict],
        *,
        temperature: Optional[float],
        max_tokens: int,
        response_format: Optional[Any],
        enable_thinking: bool,
        extras: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Single non-streaming Volcengine chat completion attempt."""
        try:
            if temperature is None:
                temperature = self.default_temperature

            endpoint_id = self._get_endpoint_id(self.model_alias)
            logger.debug("Volcengine %s request: endpoint=%s", self.model_alias, endpoint_id)

            create_kwargs: Dict[str, Any] = {
                "model": endpoint_id,
                "messages": as_openai_chat_messages(messages),
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
            if extras:
                create_kwargs.update(extras)
            thinking_extra = volcengine_thinking_extra(self.model_alias, enable_thinking)
            if thinking_extra:
                create_kwargs["extra_body"] = thinking_extra
            apply_structured_output(create_kwargs, response_format, model=endpoint_id)

            completion = await self.client.chat.completions.create(**create_kwargs)

            message = completion.choices[0].message if completion.choices else None
            return chat_raw_result(message, extract_usage_from_openai_completion(completion))

        except APIConnectionError as e:
            logger.error("Volcengine %s transport error: %s", self.model_alias, e)
            raise_openai_transport_error(e, provider="volcengine")

        except RateLimitError as e:
            logger.error("Volcengine %s rate limit: %s", self.model_alias, e)
            raise LLMRateLimitError(f"Volcengine rate limit: {e}") from e

        except APIStatusError as e:
            logger.error("Volcengine %s API error: %s", self.model_alias, e)
            # Use doubao error parser for Volcengine errors
            error_msg = str(e)
            status_code = getattr(e, "status_code", None)
            error_code = None

            if hasattr(e, "code"):
                error_code = e.code
            elif hasattr(e, "response") and hasattr(e.response, "json"):
                try:
                    error_data = e.response.json()
                    if "error" in error_data:
                        error_code = error_data["error"].get("code", "Unknown")
                        error_msg = error_data["error"].get("message", error_msg)
                    if status_code is None:
                        status_code = error_data.get("status_code")
                except (KeyError, TypeError, ValueError):
                    pass

            if not error_code:
                code_match = re.search(r"([A-Z][a-zA-Z0-9]+(?:\.[A-Z][a-zA-Z0-9]+)*)", error_msg)
                if code_match:
                    error_code = code_match.group(1)
                else:
                    error_code = "Unknown"

            try:
                parse_and_raise_doubao_error(error_code, error_msg, status_code=status_code)
                # If parse_and_raise_doubao_error doesn't raise, fallback to generic error
                raise LLMProviderError(
                    f"Volcengine API error ({error_code}): {error_msg}",
                    provider="volcengine",
                    error_code=error_code,
                ) from e
            except BACKGROUND_INFRA_ERRORS as exc:
                raise LLMProviderError(
                    f"Volcengine API error ({error_code}): {error_msg}",
                    provider="volcengine",
                    error_code=error_code,
                ) from exc

    async def async_stream_chat_completion(
        self,
        messages: List[Dict],
        temperature: Optional[float] = None,
        max_tokens: int = 2000,
        enable_thinking: bool = False,
        **kwargs: Any,
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """
        Streaming chat completion using endpoint ID.

        Args:
            messages: List of message dictionaries
            temperature: Sampling temperature
            max_tokens: Maximum tokens
            enable_thinking: Whether to enable thinking mode (for DeepSeek/Kimi via Volcengine)
            **kwargs: Optional extras (e.g. response_format)

        Yields:
            Dict with 'type' and 'content' keys:
            - {'type': 'thinking', 'content': '...'} - Reasoning content
            - {'type': 'token', 'content': '...'} - Response content
            - {'type': 'usage', 'usage': {...}} - Token usage stats
        """
        response_format = kwargs.pop("response_format", None)
        try:
            async for chunk in self._stream_chat_completion_once(
                messages,
                temperature=temperature,
                max_tokens=max_tokens,
                enable_thinking=enable_thinking,
                response_format=response_format,
            ):
                yield chunk
            return
        except LLMProviderError as exc:
            if response_format is None or not _is_unsupported_structured_output_error(exc):
                raise
            logger.warning(
                "Volcengine %s stream rejected response_format; retrying without: %s",
                self.model_alias,
                exc,
            )

        async for chunk in self._stream_chat_completion_once(
            messages,
            temperature=temperature,
            max_tokens=max_tokens,
            enable_thinking=enable_thinking,
            response_format=None,
        ):
            yield chunk

    async def _stream_chat_completion_once(
        self,
        messages: List[Dict],
        *,
        temperature: Optional[float],
        max_tokens: int,
        enable_thinking: bool,
        response_format: Optional[Any],
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """Single streaming Volcengine chat completion attempt."""
        try:
            if temperature is None:
                temperature = self.default_temperature

            endpoint_id = self._get_endpoint_id(self.model_alias)
            logger.debug("Volcengine %s stream: endpoint=%s", self.model_alias, endpoint_id)

            thinking_extra = volcengine_thinking_extra(self.model_alias, enable_thinking)

            create_kwargs: Dict[str, Any] = {
                "model": endpoint_id,
                "messages": as_openai_chat_messages(messages),
                "temperature": temperature,
                "max_tokens": max_tokens,
                "stream": True,
                "stream_options": {"include_usage": True},
                "extra_body": thinking_extra or None,
            }
            apply_structured_output(create_kwargs, response_format, model=endpoint_id)

            stream = await self.client.chat.completions.create(**create_kwargs)

            last_usage = None
            async for chunk in stream:
                # Check for usage data (usually in last chunk)
                usage_data = extract_usage_from_stream_chunk(chunk)
                if usage_data:
                    last_usage = usage_data

                if chunk.choices:
                    delta = chunk.choices[0].delta

                    # Check for thinking/reasoning content (DeepSeek R1, Kimi K2 via Volcengine)
                    reasoning_content = getattr(delta, "reasoning_content", None)
                    if reasoning_content:
                        yield {"type": "thinking", "content": reasoning_content}

                    # Check for regular content
                    if delta.content:
                        yield {"type": "token", "content": delta.content}

            # Yield usage data as final chunk
            if last_usage:
                yield {"type": "usage", "usage": last_usage}

        except APIConnectionError as e:
            logger.error("Volcengine %s stream transport error: %s", self.model_alias, e)
            raise_openai_transport_error(e, provider="volcengine")

        except RateLimitError as e:
            logger.error("Volcengine %s stream rate limit: %s", self.model_alias, e)
            raise LLMRateLimitError(f"Volcengine rate limit: {e}") from e

        except APIStatusError as e:
            error_msg = str(e)
            logger.error("Volcengine %s streaming API error: %s", self.model_alias, error_msg)

            status_code = getattr(e, "status_code", None)
            error_code = None

            if hasattr(e, "code"):
                error_code = e.code
            elif hasattr(e, "response") and hasattr(e.response, "json"):
                try:
                    error_data = e.response.json()
                    if "error" in error_data:
                        error_code = error_data["error"].get("code", "Unknown")
                        error_msg = error_data["error"].get("message", error_msg)
                    if status_code is None:
                        status_code = error_data.get("status_code")
                except (KeyError, TypeError, ValueError):
                    pass

            if not error_code:
                code_match = re.search(r"([A-Z][a-zA-Z0-9]+(?:\.[A-Z][a-zA-Z0-9]+)*)", error_msg)
                if code_match:
                    error_code = code_match.group(1)
                else:
                    error_code = "Unknown"

            try:
                parse_and_raise_doubao_error(error_code, error_msg, status_code=status_code)
            except BACKGROUND_INFRA_ERRORS as exc:
                raise LLMProviderError(
                    f"Volcengine stream error ({error_code}): {error_msg}",
                    provider="volcengine",
                    error_code=error_code,
                ) from exc

    # Alias for compatibility with agents that call chat_completion
    async def chat_completion(
        self,
        messages: List[Dict],
        temperature: Optional[float] = None,
        max_tokens: int = 2000,
        **kwargs: Any,
    ) -> str:
        """Alias for async_chat_completion for API consistency"""
        result = await self.async_chat_completion(
            messages,
            temperature,
            max_tokens,
            **kwargs,
        )
        return result.get("content", "") if isinstance(result, dict) else str(result)
