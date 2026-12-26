"""
LLM Utilities
=============

Utility functions for LLM service.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import asyncio
import logging
from typing import Any, Optional

from config.llm_config import CHAT_TIMEOUT_SECONDS
from config.settings import config
from services.infrastructure.http.error_handler import LLMTimeoutError
from services.infrastructure.rate_limiting.dashscope_model_limiters import (
    qwen38_rate_limiter,
    qwen_rate_limiter,
)

logger = logging.getLogger(__name__)


class LLMUtils:
    """Utility functions for LLM service."""

    @staticmethod
    def stream_enable_thinking(model: str) -> bool:
        """
        Return whether streaming calls should set the provider's thinking/reasoning mode.

        DashScope Qwen3 is kept off app-wide (latency, structured flows). Kimi streams
        without thinking per existing behavior. Other models (e.g. DeepSeek) may
        still stream reasoning when True.
        """
        ml = (model or "").strip().lower()
        if not ml:
            return False
        if ml in ("kimi", "glm", "express"):
            return False
        # qwen, qwen-plus, qwen3.7-flash/plus, etc. — keep thinking off app-wide.
        if ml == "qwen" or ml.startswith("qwen-") or ml.startswith("qwen3"):
            return False
        return True

    @staticmethod
    def get_default_timeout(model: str) -> float:
        """All models now use the same per-attempt deadline."""
        del model
        return CHAT_TIMEOUT_SECONDS

    @staticmethod
    def is_no_retry_model(model: str, actual_model: str) -> bool:
        """Doubao routes: single attempt, fail fast (no with_retry)."""
        if model in ("doubao", "doubao21"):
            return True
        return actual_model in ("ark-doubao", "ark-doubao21")

    @staticmethod
    def format_request_failure(exc: BaseException) -> str:
        """
        Human-readable failure text for logs and LLMServiceError.

        asyncio.TimeoutError has an empty str(); several provider errors may be blank.
        """
        if isinstance(exc, asyncio.TimeoutError):
            return "Request timed out (asyncio.TimeoutError)"
        if isinstance(exc, LLMTimeoutError):
            text = str(exc).strip()
            return text if text else "LLM request timed out"
        text = str(exc).strip()
        if text:
            return text
        return type(exc).__name__

    @staticmethod
    def get_rate_limiter(
        model: str,
        actual_model: str,
        provider: Optional[str],
        rate_limiter: Optional[Any],
        load_balancer_rate_limiter: Optional[Any],
        kimi_rate_limiter: Optional[Any],
        doubao_rate_limiter: Optional[Any],
    ) -> Optional[Any]:
        """
        Get the appropriate rate limiter for a model request.

        Args:
            model: Logical model name (e.g., 'deepseek', 'qwen')
            actual_model: Physical model name after load balancing
            provider: Provider name if known ('dashscope' or 'volcengine')
            rate_limiter: Shared Dashscope rate limiter
            load_balancer_rate_limiter: Load balancer rate limiter
            kimi_rate_limiter: Kimi-specific rate limiter
            doubao_rate_limiter: Doubao-specific rate limiter

        Returns:
            Rate limiter instance or None
        """
        # For DeepSeek with load balancing, select appropriate rate limiter
        if model == "deepseek":
            if provider == "volcengine" or actual_model == "ark-deepseek":
                # DeepSeek Volcengine route → use load balancer Volcengine limiter
                if load_balancer_rate_limiter and load_balancer_rate_limiter.enabled:
                    return load_balancer_rate_limiter.get_limiter("volcengine")
            elif provider == "dashscope" or actual_model == "deepseek":
                # DeepSeek Dashscope route → use shared Dashscope limiter
                return rate_limiter

        # For Kimi: use Volcengine endpoint-specific rate limiter
        if model in ("kimi", "glm") or actual_model == "ark-kimi":
            if kimi_rate_limiter and kimi_rate_limiter.enabled:
                return kimi_rate_limiter

        # For Doubao: use Volcengine endpoint-specific rate limiter
        if model in ("doubao", "doubao21") or actual_model in ("ark-doubao", "ark-doubao21"):
            if doubao_rate_limiter and doubao_rate_limiter.enabled:
                return doubao_rate_limiter

        # Pinned Qwen 3.8 Flash, and a renamed node-explain id, stay on the qwen38 window.
        node_explain = config.QWEN_MODEL_NODE_EXPLAIN
        if actual_model == "qwen3.8-flash" or (node_explain and actual_model == node_explain):
            qwen38_limiter = qwen38_rate_limiter()
            if qwen38_limiter is not None and qwen38_limiter.enabled:
                return qwen38_limiter

        # qwen3.6-flash has a 30,000 RPM quota, separate from deepseek-v4.1-flash.
        if model == "qwen" or actual_model.startswith("qwen"):
            qwen_limiter = qwen_rate_limiter()
            if qwen_limiter is not None and qwen_limiter.enabled:
                return qwen_limiter

        # Express and the logical deepseek DashScope leg share deepseek-v4.1-flash.
        return rate_limiter


def stream_enable_thinking(model: str) -> bool:
    """Whether streaming should use provider thinking mode; delegates to LLMUtils."""
    return LLMUtils.stream_enable_thinking(model)
