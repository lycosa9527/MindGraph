"""
LLM Service Layer
=================

Centralized service for all LLM operations in MindGraph.
Provides unified API, error handling, and performance tracking.

@author lycosa9527
@made_by MindSpring Team

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import logging
import time
from typing import Any, AsyncGenerator, Dict, List, NoReturn, Optional, Tuple

from clients.llm.structured_output import bind_llm_call, llm_failed_message, llm_finished_message
from services.infrastructure.http.error_handler import (
    LLMContentFilterError,
    LLMServiceError,
    LLMTimeoutError,
    is_llm_content_filter_text,
)
from services.infrastructure.http.llm_http_errors import is_passthrough_llm_error
from services.monitoring.error_reporting import record_failure
from services.infrastructure.utils.client_manager import client_manager
from services.llm.llm_health import LLMHealthChecker
from services.llm.llm_load_balancer_helper import LLMLoadBalancerHelper
from services.llm.llm_message_builder import LLMMessageBuilder
from services.llm.llm_metrics_tracker import LLMMetricsTracker
from services.llm.llm_multi_service import LLMMultiService
from services.llm.llm_request_executor import LLMRequestExecutor
from services.llm.llm_service_init import LLMServiceInitializer
from services.llm.llm_utils import LLMUtils
from services.llm.org_custom_client import resolve_chat_routing, usage_model_name
from services.monitoring.performance_tracker import performance_tracker
from services.utils.error_types import LLM_CALL_FAILURES
from services.utils.prompt_manager import prompt_manager
from services.auth.thinking_coin.usage_wire import (
    assert_llm_usage_budget,
    is_batch_inner_thinking_coin_mode,
    pop_thinking_coin_mode,
    thinking_coin_post_llm_success,
    thinking_coins_apply_to_user,
)
from services.auth.thinking_coin.token_usage_link import build_token_usage_snapshot

logger = logging.getLogger(__name__)


class LLMService:
    """
    Centralized LLM service for all MindGraph agents.

    Usage:
        from services.llm import llm_service

        # Simple chat
        response = await llm_service.chat("Hello", model='qwen')
    """

    def __init__(self):
        """Initialize LLM Service."""
        self.client_manager = client_manager
        self.prompt_manager = prompt_manager
        self.performance_tracker = performance_tracker

        # Initialize helper components
        self.message_builder = LLMMessageBuilder()
        self.request_executor = LLMRequestExecutor()
        self.metrics_tracker = LLMMetricsTracker()
        self.load_balancer_helper = LLMLoadBalancerHelper()
        self.initializer = LLMServiceInitializer()
        self.multi_service = None  # Initialized after self is ready
        self.health_checker = None  # Initialized after self is ready

        # Rate limiters and load balancer (initialized in initialize())
        self.rate_limiter = None
        self.load_balancer = None
        self.load_balancer_rate_limiter = None
        self.kimi_rate_limiter = None
        self.doubao_rate_limiter = None

        logger.info("[LLMService] Initialized")

    async def _route_chat_client(
        self,
        organization_id: Optional[int],
        model: str,
        skip_load_balancing: bool,
        user_id: Optional[int] = None,
    ) -> Tuple[Any, str, Optional[str], bool]:
        """Resolve member, then school, then the platform client."""
        return await resolve_chat_routing(
            organization_id=organization_id,
            user_id=user_id,
            model=model,
            skip_load_balancing=skip_load_balancing,
            client_manager=self.client_manager,
            load_balancer_helper=self.load_balancer_helper,
            load_balancer=self.load_balancer,
        )

    @staticmethod
    def _record_chat_failure(
        *,
        detail: str,
        exc: BaseException,
        model: str,
        provider: str | None,
        request_type: str = "",
        organization_id: int | None = None,
        user_id: int | None = None,
        endpoint_path: str | None = None,
        request_id: str | None = None,
    ) -> None:
        if isinstance(exc, LLMContentFilterError) or is_llm_content_filter_text(detail):
            return
        record_failure(
            source="llm",
            component="LLMService",
            message=detail,
            severity="error",
            exception_type=type(exc).__name__,
            tags={
                "model": model,
                "provider": provider or "",
                "request_type": request_type,
                "organization_id": organization_id,
            },
            user_id=user_id,
            http_path=endpoint_path,
            request_id=request_id,
        )

    def _raise_chat_pipeline_error(
        self,
        model: str,
        detail: str,
        exc: BaseException,
        *,
        stream: bool = False,
    ) -> NoReturn:
        """Re-raise pipeline failures; preserve timeouts as LLMTimeoutError."""
        kind = "Chat stream failed" if stream else "Chat failed"
        message = f"{kind} for model {model}: {detail}"
        if isinstance(exc, LLMContentFilterError):
            raise exc
        if isinstance(exc, LLMTimeoutError):
            raise LLMTimeoutError(message) from exc
        if isinstance(exc, TimeoutError):
            raise LLMTimeoutError(message) from exc
        if isinstance(exc, LLMServiceError):
            raise exc
        raise LLMServiceError(message) from exc

    def initialize(self) -> None:
        """Initialize LLM Service (called at app startup)."""
        logger.info("[LLMService] Initializing...")

        # Initialize components using initializer
        init_result = self.initializer.initialize(
            client_manager=self.client_manager, prompt_manager=self.prompt_manager
        )

        # Set rate limiters and load balancer from initializer
        self.rate_limiter = init_result["rate_limiter"]
        self.load_balancer = init_result["load_balancer"]
        self.load_balancer_rate_limiter = init_result["load_balancer_rate_limiter"]
        self.kimi_rate_limiter = init_result["kimi_rate_limiter"]
        self.doubao_rate_limiter = init_result["doubao_rate_limiter"]

        # Initialize multi-service and health checker (need self reference)
        self.multi_service = LLMMultiService(self)
        self.health_checker = LLMHealthChecker(self)

        logger.debug("[LLMService] Ready")

    def cleanup(self) -> None:
        """Cleanup LLM Service (called at app shutdown)."""
        logger.info("[LLMService] Cleaning up...")
        self.client_manager.cleanup()
        logger.info("[LLMService] Cleanup complete")

    async def _settle_thinking_coins_after_success(
        self,
        user_id: Optional[int],
        organization_id: Optional[int],
        request_type: str,
        usage_data: dict[str, Any],
        metadata: dict[str, Any],
        model: str,
        duration: float,
    ) -> None:
        """Debit thinking coins and sync-insert token_usage when eligible."""
        coins_user = await thinking_coins_apply_to_user(user_id, organization_id)
        usage_snapshot = (
            build_token_usage_snapshot(usage_data, metadata, model, duration) if coins_user and usage_data else None
        )
        await thinking_coin_post_llm_success(
            user_id,
            organization_id,
            request_type,
            usage_snapshot,
        )

    # ============================================================================
    # BASIC METHODS
    # ============================================================================

    async def chat(
        self,
        prompt: str = "",
        model: str = "qwen",
        temperature: Optional[float] = None,
        max_tokens: int = 2000,
        system_message: Optional[str] = None,
        messages: Optional[List[Dict[str, Any]]] = None,  # Multi-turn conversation history
        timeout: Optional[float] = None,
        # Token tracking parameters
        user_id: Optional[int] = None,
        organization_id: Optional[int] = None,
        api_key_id: Optional[int] = None,
        request_type: str = "diagram_generation",
        diagram_type: Optional[str] = None,
        endpoint_path: Optional[str] = None,
        session_id: Optional[str] = None,
        conversation_id: Optional[str] = None,
        http_request_id: Optional[str] = None,
        skip_load_balancing: bool = False,  # Skip load balancing if already applied
        use_knowledge_base: bool = True,  # Enable RAG context injection
        **kwargs,
    ) -> str:
        """
        Simple chat completion (single response).

        Supports both single-turn and multi-turn conversations.

        Args:
            prompt: User message/prompt (used if messages is not provided)
            model: LLM model to use
            temperature: Sampling temperature (None uses model default)
            max_tokens: Maximum tokens in response
            system_message: Optional system message (used if messages is not provided)
            messages: Optional list of message dicts for multi-turn conversations.
                     If provided, overrides prompt and system_message.
                     Format: [{"role": "system/user/assistant", "content": "..."}]

                     Multi-turn conversation example:
                     [
                         {"role": "user", "content": "推荐一部关于太空探索的科幻电影。"},
                         {"role": "assistant", "content": "我推荐《xxx》，这是一部经典的科幻作品。"},
                         {"role": "user", "content": "这部电影的导演是谁？"}
                     ]

                     Important for thinking models (Qwen3, DeepSeek R1, Kimi K2):
                     - Only include 'content' field in assistant messages, NOT 'reasoning_content'
                     - reasoning_content is for display only and should not be added to conversation history

                     Supports multimodal content:
                     - Images: [{"type": "image_url", "image_url": {"url": "..."}}]
                     - Videos: [{"type": "video", "video": ["url1", "url2"]}]
                     - Mixed: [{"type": "text", "text": "..."}, {"type": "image_url", ...}]
            timeout: Request timeout in seconds (None uses default)
            use_knowledge_base: Enable RAG context injection from user's knowledge space
            **kwargs: Additional model-specific parameters:
                - top_p: Nucleus sampling threshold (0.0 to 1.0)
                - top_k: Top-k sampling (DashScope-specific, via extra_body)
                - presence_penalty: Repetition control (-2.0 to 2.0)
                - stop: Stop sequences (string or list)
                - seed: Random seed for reproducibility
                - n: Number of completions (1-4, qwen-plus/Qwen3 only)
                - logprobs: Return token log probabilities
                - top_logprobs: Number of top logprobs (0-5)
                - tools: Function calling tools array
                - tool_choice: Tool selection strategy
                - parallel_tool_calls: Enable parallel tool calls
                - response_format: JSON mode ({"type": "json_object"} or {"type": "json_schema"})
                - enable_search: Web search (DashScope-specific, via extra_body)
                - search_options: Search configuration (DashScope-specific, via extra_body)
                - vl_high_resolution_images: High-res images (DashScope-specific, via extra_body)
                - modalities: Output modalities for Qwen-Omni (DashScope-specific, via extra_body)
                - audio: Audio output config for Qwen-Omni (DashScope-specific, via extra_body)
                - enable_code_interpreter: Code interpreter (DashScope-specific, via extra_body)
                - thinking_budget: Limit thinking length (DashScope-specific, via extra_body)

        Returns:
            Complete response string (or list of strings if n > 1)

        Example:
            # Single-turn conversation
            response = await llm_service.chat(
                prompt="Explain photosynthesis",
                model='qwen',
                temperature=0.7
            )

            # Multi-turn conversation
            messages = [
                {"role": "user", "content": "推荐一部关于太空探索的科幻电影。"},
                {"role": "assistant", "content": "我推荐《xxx》，这是一部经典的科幻作品。"},
                {"role": "user", "content": "这部电影的导演是谁？"}
            ]
            response = await llm_service.chat(
                messages=messages,
                model='qwen'
            )
        """
        start_time = time.time()
        provider: str | None = None
        used_custom = False
        actual_model = model
        llm_call = None
        thinking_coin_mode = pop_thinking_coin_mode(kwargs)

        if not is_batch_inner_thinking_coin_mode(thinking_coin_mode):
            await assert_llm_usage_budget(
                user_id,
                organization_id,
                request_type,
                estimated_tokens=max_tokens,
            )

        # Build messages with RAG context injection
        chat_messages = await self.message_builder.build_with_rag(
            prompt=prompt,
            system_message=system_message,
            messages=messages,
            user_id=user_id,
            use_knowledge_base=use_knowledge_base,
        )

        try:
            logger.debug(
                "[LLMService] chat() - model=%s, messages_count=%s",
                model,
                len(chat_messages),
            )

            client, actual_model, provider, used_custom = await self._route_chat_client(
                organization_id,
                model,
                skip_load_balancing,
                user_id,
            )

            # Set timeout (per-model defaults)
            if timeout is None:
                timeout = LLMUtils.get_default_timeout(model)

            # Get appropriate rate limiter
            rate_limiter = (
                None
                if used_custom
                else LLMUtils.get_rate_limiter(
                    model=model,
                    actual_model=actual_model,
                    provider=provider,
                    rate_limiter=self.rate_limiter,
                    load_balancer_rate_limiter=self.load_balancer_rate_limiter,
                    kimi_rate_limiter=self.kimi_rate_limiter,
                    doubao_rate_limiter=self.doubao_rate_limiter,
                )
            )

            with bind_llm_call(request_type, diagram_type, model) as llm_call:
                response = await self.request_executor.execute_chat_request(
                    client=client,
                    messages=chat_messages,
                    rate_limiter=rate_limiter,
                    timeout=timeout,
                    model=model,
                    actual_model=actual_model,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    **kwargs,
                )

            duration = time.time() - start_time

            # Extract content and usage from response
            if isinstance(response, dict):
                content = response.get("content", "")
                usage_data = response.get("usage", {})
            else:
                content = str(response)
                usage_data = {}

            logger.info(
                "%s",
                llm_finished_message(
                    request_type,
                    diagram_type,
                    model,
                    actual_model,
                    duration,
                    llm_call.wire if llm_call is not None else None,
                ),
            )

            # Track all metrics
            metadata = {
                "user_id": user_id,
                "organization_id": organization_id,
                "api_key_id": api_key_id,
                "request_type": request_type,
                "diagram_type": diagram_type,
                "endpoint_path": endpoint_path,
                "session_id": session_id,
                "conversation_id": conversation_id,
                "http_request_id": http_request_id,
            }
            coins_user = await thinking_coins_apply_to_user(user_id, organization_id)
            await self.metrics_tracker.track_all(
                model=usage_model_name(model, actual_model, used_custom),
                usage_data=usage_data,
                metadata=metadata,
                provider=provider,
                load_balancer=self.load_balancer,
                success=True,
                duration=duration,
                skip_token_buffer=coins_user,
            )
            if not is_batch_inner_thinking_coin_mode(thinking_coin_mode):
                await self._settle_thinking_coins_after_success(
                    user_id,
                    organization_id,
                    request_type,
                    usage_data if isinstance(usage_data, dict) else {},
                    metadata,
                    model,
                    duration,
                )

            return content

        except ValueError as value_error:
            raise value_error
        except LLM_CALL_FAILURES as e:
            if is_passthrough_llm_error(e):
                raise
            duration = time.time() - start_time
            detail = LLMUtils.format_request_failure(e)
            logger.error(
                "%s",
                llm_failed_message(
                    request_type,
                    diagram_type,
                    model,
                    actual_model,
                    duration,
                    detail,
                    llm_call.wire if llm_call is not None else None,
                ),
            )

            # Track failed request
            metadata = {
                "user_id": user_id,
                "organization_id": organization_id,
                "api_key_id": api_key_id,
                "request_type": request_type,
                "diagram_type": diagram_type,
                "endpoint_path": endpoint_path,
                "session_id": session_id,
                "conversation_id": conversation_id,
                "http_request_id": http_request_id,
            }
            await self.metrics_tracker.track_all(
                model=usage_model_name(model, actual_model, used_custom),
                usage_data=None,
                metadata=metadata,
                provider=provider,
                load_balancer=self.load_balancer,
                success=False,
                duration=duration,
                error=detail,
            )

            self._record_chat_failure(
                detail=detail,
                exc=e,
                model=model,
                provider=provider,
                request_type=request_type,
                organization_id=organization_id,
                user_id=user_id,
                endpoint_path=endpoint_path,
                request_id=http_request_id,
            )

            self._raise_chat_pipeline_error(model, detail, e)

    async def chat_raw(
        self,
        prompt: str = "",
        model: str = "qwen",
        temperature: Optional[float] = None,
        max_tokens: int = 2000,
        system_message: Optional[str] = None,
        messages: Optional[List[Dict[str, Any]]] = None,
        timeout: Optional[float] = None,
        # Token tracking parameters
        user_id: Optional[int] = None,
        organization_id: Optional[int] = None,
        api_key_id: Optional[int] = None,
        request_type: str = "diagram_generation",
        diagram_type: Optional[str] = None,
        endpoint_path: Optional[str] = None,
        session_id: Optional[str] = None,
        conversation_id: Optional[str] = None,
        http_request_id: Optional[str] = None,
        skip_load_balancing: bool = False,
        use_knowledge_base: bool = True,
        **kwargs,
    ) -> Dict[str, Any]:
        """
        Chat completion that returns the full provider response dict.

        Preserves ``tool_calls`` for function-calling routers (Kitty intent parse).
        Same kwargs as ``chat()`` (including ``tools`` / ``tool_choice`` /
        ``dashscope_model``).
        """
        start_time = time.time()
        provider: str | None = None
        used_custom = False
        actual_model = model
        llm_call = None
        thinking_coin_mode = pop_thinking_coin_mode(kwargs)

        if not is_batch_inner_thinking_coin_mode(thinking_coin_mode):
            await assert_llm_usage_budget(
                user_id,
                organization_id,
                request_type,
                estimated_tokens=max_tokens,
            )

        chat_messages = await self.message_builder.build_with_rag(
            prompt=prompt,
            system_message=system_message,
            messages=messages,
            user_id=user_id,
            use_knowledge_base=use_knowledge_base,
        )

        try:
            logger.debug(
                "[LLMService] chat_raw() - model=%s, messages_count=%s",
                model,
                len(chat_messages),
            )

            client, actual_model, provider, used_custom = await self._route_chat_client(
                organization_id,
                model,
                skip_load_balancing,
                user_id,
            )

            if timeout is None:
                timeout = LLMUtils.get_default_timeout(model)

            rate_limiter = (
                None
                if used_custom
                else LLMUtils.get_rate_limiter(
                    model=model,
                    actual_model=actual_model,
                    provider=provider,
                    rate_limiter=self.rate_limiter,
                    load_balancer_rate_limiter=self.load_balancer_rate_limiter,
                    kimi_rate_limiter=self.kimi_rate_limiter,
                    doubao_rate_limiter=self.doubao_rate_limiter,
                )
            )

            with bind_llm_call(request_type, diagram_type, model) as llm_call:
                response = await self.request_executor.execute_chat_request(
                    client=client,
                    messages=chat_messages,
                    rate_limiter=rate_limiter,
                    timeout=timeout,
                    model=model,
                    actual_model=actual_model,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    **kwargs,
                )

            duration = time.time() - start_time

            if isinstance(response, dict):
                usage_data = response.get("usage", {})
                result: Dict[str, Any] = dict(response)
            else:
                usage_data = {}
                result = {"content": str(response), "usage": {}}

            logger.info(
                "%s",
                llm_finished_message(
                    request_type,
                    diagram_type,
                    model,
                    actual_model,
                    duration,
                    llm_call.wire if llm_call is not None else None,
                ),
            )

            metadata = {
                "user_id": user_id,
                "organization_id": organization_id,
                "api_key_id": api_key_id,
                "request_type": request_type,
                "diagram_type": diagram_type,
                "endpoint_path": endpoint_path,
                "session_id": session_id,
                "conversation_id": conversation_id,
                "http_request_id": http_request_id,
            }
            coins_user = await thinking_coins_apply_to_user(user_id, organization_id)
            await self.metrics_tracker.track_all(
                model=usage_model_name(model, actual_model, used_custom),
                usage_data=usage_data if isinstance(usage_data, dict) else {},
                metadata=metadata,
                provider=provider,
                load_balancer=self.load_balancer,
                success=True,
                duration=duration,
                skip_token_buffer=coins_user,
            )
            if not is_batch_inner_thinking_coin_mode(thinking_coin_mode):
                await self._settle_thinking_coins_after_success(
                    user_id,
                    organization_id,
                    request_type,
                    usage_data if isinstance(usage_data, dict) else {},
                    metadata,
                    model,
                    duration,
                )

            return result

        except ValueError as value_error:
            raise value_error
        except LLM_CALL_FAILURES as e:
            if is_passthrough_llm_error(e):
                raise
            duration = time.time() - start_time
            detail = LLMUtils.format_request_failure(e)
            logger.error(
                "%s",
                llm_failed_message(
                    request_type,
                    diagram_type,
                    model,
                    actual_model,
                    duration,
                    detail,
                    llm_call.wire if llm_call is not None else None,
                ),
            )

            metadata = {
                "user_id": user_id,
                "organization_id": organization_id,
                "api_key_id": api_key_id,
                "request_type": request_type,
                "diagram_type": diagram_type,
                "endpoint_path": endpoint_path,
                "session_id": session_id,
                "conversation_id": conversation_id,
                "http_request_id": http_request_id,
            }
            await self.metrics_tracker.track_all(
                model=usage_model_name(model, actual_model, used_custom),
                usage_data=None,
                metadata=metadata,
                provider=provider,
                load_balancer=self.load_balancer,
                success=False,
                duration=duration,
                error=detail,
            )

            self._record_chat_failure(
                detail=detail,
                exc=e,
                model=model,
                provider=provider,
                request_type=request_type,
                organization_id=organization_id,
                user_id=user_id,
                endpoint_path=endpoint_path,
                request_id=http_request_id,
            )

            self._raise_chat_pipeline_error(model, detail, e)

    async def chat_with_usage(
        self,
        prompt: str = "",
        model: str = "qwen",
        temperature: Optional[float] = None,
        max_tokens: int = 2000,
        system_message: Optional[str] = None,
        messages: Optional[List[Dict[str, Any]]] = None,  # Multi-turn conversation history
        timeout: Optional[float] = None,
        **kwargs,
    ) -> Tuple[str, dict]:
        """
        Chat completion that returns both content and usage data.

        This method is useful when you need to track tokens with diagram_type
        that is only known after parsing the response.

        Supports both single-turn and multi-turn conversations.

        Args:
            prompt: User message/prompt (used if messages is not provided)
            model: LLM model to use
            temperature: Sampling temperature (None uses model default)
            max_tokens: Maximum tokens in response
            system_message: Optional system message (used if messages is not provided)
            messages: Optional list of message dicts for multi-turn conversations.
                     If provided, overrides prompt and system_message.
                     Format: [{"role": "system/user/assistant", "content": "..."}]
            timeout: Request timeout in seconds (None uses default)
            **kwargs: Additional model-specific parameters (see chat() method for full list)

        Returns:
            Tuple of (content: str, usage_data: dict)
            usage_data contains: prompt_tokens, completion_tokens, total_tokens
        """
        start_time = time.time()
        provider: str | None = None
        used_custom = False
        actual_model = model
        llm_call = None
        diagram = None
        thinking_coin_mode = pop_thinking_coin_mode(kwargs)

        req_type = str(kwargs.get("request_type", "diagram_generation"))
        req_user_id = kwargs.get("user_id")
        req_org_id = kwargs.get("organization_id")
        if not is_batch_inner_thinking_coin_mode(thinking_coin_mode):
            await assert_llm_usage_budget(
                req_user_id,
                req_org_id,
                req_type,
                estimated_tokens=max_tokens,
            )

        # Build messages (no RAG for chat_with_usage - caller handles tracking)
        chat_messages = self.message_builder.build_chat_messages(
            prompt=prompt, system_message=system_message, messages=messages
        )

        try:
            logger.debug(
                "[LLMService] chat_with_usage() - model=%s, messages_count=%s",
                model,
                len(chat_messages),
            )

            routed_user_id = req_user_id if isinstance(req_user_id, int) and not isinstance(req_user_id, bool) else None
            client, actual_model, provider, used_custom = await self._route_chat_client(
                req_org_id if isinstance(req_org_id, int) and not isinstance(req_org_id, bool) else None,
                model,
                False,
                routed_user_id,
            )

            # Set timeout
            if timeout is None:
                timeout = LLMUtils.get_default_timeout(model)

            # Get appropriate rate limiter
            rate_limiter = (
                None
                if used_custom
                else LLMUtils.get_rate_limiter(
                    model=model,
                    actual_model=actual_model,
                    provider=provider,
                    rate_limiter=self.rate_limiter,
                    load_balancer_rate_limiter=self.load_balancer_rate_limiter,
                    kimi_rate_limiter=self.kimi_rate_limiter,
                    doubao_rate_limiter=self.doubao_rate_limiter,
                )
            )

            req_diagram = kwargs.get("diagram_type")
            diagram = req_diagram if isinstance(req_diagram, str) else None
            with bind_llm_call(req_type, diagram, model) as llm_call:
                response = await self.request_executor.execute_chat_request(
                    client=client,
                    messages=chat_messages,
                    rate_limiter=rate_limiter,
                    timeout=timeout,
                    model=model,
                    actual_model=actual_model,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    **kwargs,
                )

            duration = time.time() - start_time

            # Extract content and usage from response
            if isinstance(response, dict):
                content = response.get("content", "")
                usage_data = response.get("usage", {})
            else:
                content = str(response)
                usage_data = {}

            logger.info(
                "%s",
                llm_finished_message(
                    req_type,
                    diagram,
                    model,
                    actual_model,
                    duration,
                    llm_call.wire if llm_call is not None else None,
                ),
            )

            # Record performance metrics only (caller tracks tokens)
            self.metrics_tracker.record_performance_metrics(model=model, duration=duration, success=True)

            # Record provider metrics for load balancing
            if provider and self.load_balancer and not used_custom:
                await self.metrics_tracker.record_provider_metrics(
                    provider=provider,
                    load_balancer=self.load_balancer,
                    success=True,
                    duration=duration,
                )

            coin_metadata = {
                "user_id": req_user_id,
                "organization_id": req_org_id,
                "request_type": req_type,
            }
            usage_dict = usage_data if isinstance(usage_data, dict) else {}
            if not is_batch_inner_thinking_coin_mode(thinking_coin_mode):
                await self._settle_thinking_coins_after_success(
                    req_user_id,
                    req_org_id,
                    req_type,
                    usage_dict,
                    coin_metadata,
                    model,
                    duration,
                )

            return content, usage_data

        except ValueError as value_error:
            raise value_error
        except LLM_CALL_FAILURES as e:
            if is_passthrough_llm_error(e):
                raise
            duration = time.time() - start_time
            detail = LLMUtils.format_request_failure(e)
            logger.error(
                "%s",
                llm_failed_message(
                    req_type,
                    diagram,
                    model,
                    actual_model,
                    duration,
                    detail,
                    llm_call.wire if llm_call is not None else None,
                ),
            )

            self.metrics_tracker.record_performance_metrics(
                model=model,
                duration=duration,
                success=False,
                error=detail,
            )

            if provider and self.load_balancer:
                await self.metrics_tracker.record_provider_metrics(
                    provider=provider,
                    load_balancer=self.load_balancer,
                    success=False,
                    duration=duration,
                    error=detail,
                )

            self._record_chat_failure(
                detail=detail,
                exc=e,
                model=model,
                provider=provider,
            )

            self._raise_chat_pipeline_error(model, detail, e)

    async def chat_stream(
        self,
        prompt: str = "",
        model: str = "qwen",
        temperature: Optional[float] = None,
        max_tokens: int = 2000,
        timeout: Optional[float] = None,
        system_message: Optional[str] = None,
        messages: Optional[List[Dict[str, str]]] = None,  # Multi-turn messages array
        # Token tracking parameters
        user_id: Optional[int] = None,
        organization_id: Optional[int] = None,
        request_type: str = "diagram_generation",
        diagram_type: Optional[str] = None,
        endpoint_path: Optional[str] = None,
        session_id: Optional[str] = None,
        conversation_id: Optional[str] = None,
        skip_load_balancing: bool = False,  # Skip load balancing if already applied (e.g., from stream_progressive)
        enable_thinking: bool = False,  # Enable thinking mode for reasoning models (DeepSeek R1, Qwen3, Kimi K2)
        yield_structured: bool = False,  # If True, yield dicts with 'type' key; if False, yield plain strings
        use_knowledge_base: bool = True,  # Enable RAG context injection
        **kwargs,
    ):
        """
        Stream chat completion from a specific LLM.

        Args:
            prompt: User prompt (used if messages is not provided)
            model: Model identifier (qwen, deepseek, etc.)
            temperature: Sampling temperature
            max_tokens: Maximum tokens to generate
            timeout: Request timeout in seconds
            system_message: Optional system message (used if messages is not provided)
            messages: Optional list of message dicts for multi-turn conversations.
                      If provided, overrides prompt and system_message.
                      Format: [{"role": "system/user/assistant", "content": "..."}]
            enable_thinking: Enable thinking mode for reasoning models (yields 'thinking' chunks)
            yield_structured: If True, yield structured dicts; if False, yield plain content strings
            use_knowledge_base: Enable RAG context injection from user's knowledge space
            **kwargs: Additional model-specific parameters:
                - dashscope_model: Override DashScope model id for Qwen routes
                - top_p: Nucleus sampling threshold (0.0 to 1.0)
                - top_k: Top-k sampling (DashScope-specific, via extra_body)
                - presence_penalty: Repetition control (-2.0 to 2.0)
                - stop: Stop sequences (string or list)
                - seed: Random seed for reproducibility
                - logprobs: Return token log probabilities
                - top_logprobs: Number of top logprobs (0-5)
                - tools: Function calling tools array
                - tool_choice: Tool selection strategy
                - parallel_tool_calls: Enable parallel tool calls
                - response_format: JSON mode ({"type": "json_object"} or {"type": "json_schema"})
                - enable_search: Web search (DashScope-specific, via extra_body)
                - search_options: Search configuration (DashScope-specific, via extra_body)
                - vl_high_resolution_images: High-res images (DashScope-specific, via extra_body)
                - modalities: Output modalities for Qwen-Omni (DashScope-specific, via extra_body)
                - audio: Audio output config for Qwen-Omni (DashScope-specific, via extra_body)
                - enable_code_interpreter: Code interpreter (DashScope-specific, via extra_body)
                - thinking_budget: Limit thinking length (DashScope-specific, via extra_body)

        Yields:
            If yield_structured=False (default): Plain content strings
            If yield_structured=True: Dicts with 'type' key:
                - {'type': 'thinking', 'content': '...'} - Reasoning content
                - {'type': 'token', 'content': '...'} - Response content
                - {'type': 'usage', 'usage': {...}} - Token usage stats
        """
        start_time = time.time()
        provider: str | None = None
        used_custom = False
        actual_model = model
        llm_call = None
        thinking_coin_mode = pop_thinking_coin_mode(kwargs)

        if not is_batch_inner_thinking_coin_mode(thinking_coin_mode):
            await assert_llm_usage_budget(
                user_id,
                organization_id,
                request_type,
                estimated_tokens=max_tokens,
            )

        # Enhance prompt with RAG for streaming (if enabled)
        if use_knowledge_base and user_id and messages is None:
            prompt = await self.message_builder.enhance_prompt_for_streaming(
                prompt=prompt, user_id=user_id, use_knowledge_base=use_knowledge_base
            )

        try:
            logger.debug(
                "[LLMService] chat_stream() - model=%s, prompt_len=%s",
                model,
                len(prompt) if isinstance(prompt, str) else 0,
            )

            client, actual_model, provider, used_custom = await self._route_chat_client(
                organization_id,
                model,
                skip_load_balancing,
                user_id,
            )

            # Build messages
            chat_messages = self.message_builder.build_chat_messages(
                prompt=prompt, system_message=system_message, messages=messages
            )

            # Set timeout
            if timeout is None:
                timeout = LLMUtils.get_default_timeout(model)

            # Get appropriate rate limiter
            rate_limiter = (
                None
                if used_custom
                else LLMUtils.get_rate_limiter(
                    model=model,
                    actual_model=actual_model,
                    provider=provider,
                    rate_limiter=self.rate_limiter,
                    load_balancer_rate_limiter=self.load_balancer_rate_limiter,
                    kimi_rate_limiter=self.kimi_rate_limiter,
                    doubao_rate_limiter=self.doubao_rate_limiter,
                )
            )

            # Check if client supports streaming
            if not (hasattr(client, "async_stream_chat_completion") or hasattr(client, "stream_chat_completion")):
                # Fallback: get full response and yield it as one chunk
                response = await self.chat(
                    prompt=prompt,
                    model=actual_model,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    timeout=timeout,
                    system_message=system_message,
                    skip_load_balancing=True,
                    use_knowledge_base=False,  # Already enhanced
                    user_id=user_id,
                    organization_id=organization_id,
                    request_type=request_type,
                    **kwargs,
                )
                yield response
                return

            # Stream the response and capture usage
            usage_data = None
            with bind_llm_call(request_type, diagram_type, model) as llm_call:
                async for chunk in self.request_executor.execute_stream_request(
                    client=client,
                    messages=chat_messages,
                    rate_limiter=rate_limiter,
                    model=model,
                    actual_model=actual_model,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    enable_thinking=enable_thinking,
                    yield_structured=yield_structured,
                    **kwargs,
                ):
                    if isinstance(chunk, dict):
                        if chunk.get("type") == "usage":
                            usage_data = chunk.get("usage", {})
                            if yield_structured:
                                yield chunk
                            continue
                    yield chunk

            duration = time.time() - start_time
            logger.info(
                "%s",
                llm_finished_message(
                    request_type,
                    diagram_type,
                    model,
                    actual_model,
                    duration,
                    llm_call.wire if llm_call is not None else None,
                ),
            )

            # Track all metrics
            metadata = {
                "user_id": user_id,
                "organization_id": organization_id,
                "request_type": request_type,
                "diagram_type": diagram_type,
                "endpoint_path": endpoint_path,
                "session_id": session_id,
                "conversation_id": conversation_id,
            }
            coins_user = await thinking_coins_apply_to_user(user_id, organization_id)
            await self.metrics_tracker.track_all(
                model=usage_model_name(model, actual_model, used_custom),
                usage_data=usage_data,
                metadata=metadata,
                provider=provider,
                load_balancer=self.load_balancer,
                success=True,
                duration=duration,
                skip_token_buffer=coins_user,
            )
            if not is_batch_inner_thinking_coin_mode(thinking_coin_mode):
                await self._settle_thinking_coins_after_success(
                    user_id,
                    organization_id,
                    request_type,
                    usage_data if isinstance(usage_data, dict) else {},
                    metadata,
                    model,
                    duration,
                )

        except ValueError as value_error:
            raise value_error
        except LLM_CALL_FAILURES as e:
            if is_passthrough_llm_error(e):
                raise
            duration = time.time() - start_time
            detail = LLMUtils.format_request_failure(e)
            logger.error(
                "%s",
                llm_failed_message(
                    request_type,
                    diagram_type,
                    model,
                    actual_model,
                    duration,
                    detail,
                    llm_call.wire if llm_call is not None else None,
                ),
            )

            # Track failure metrics
            metadata = {
                "user_id": user_id,
                "organization_id": organization_id,
                "request_type": request_type,
                "diagram_type": diagram_type,
                "endpoint_path": endpoint_path,
                "session_id": session_id,
                "conversation_id": conversation_id,
            }
            await self.metrics_tracker.track_all(
                model=usage_model_name(model, actual_model, used_custom),
                usage_data=None,
                metadata=metadata,
                provider=provider,
                load_balancer=self.load_balancer,
                success=False,
                duration=duration,
                error=detail,
            )

            self._record_chat_failure(
                detail=detail,
                exc=e,
                model=model,
                provider=provider,
                request_type=request_type,
                organization_id=organization_id,
                user_id=user_id,
                endpoint_path=endpoint_path,
            )

            self._raise_chat_pipeline_error(model, detail, e, stream=True)

    # ============================================================================
    # UTILITY METHODS
    # ============================================================================

    def get_available_models(self) -> List[str]:
        """
        Get list of all available models.

        Delegates to health checker.
        """
        if self.health_checker:
            return self.health_checker.get_available_models()
        return self.client_manager.get_available_models()

    async def health_check(self) -> Dict[str, Any]:
        """
        Check health of all LLM clients in parallel.

        Delegates to health checker.
        """
        if self.health_checker:
            return await self.health_checker.health_check()
        return {"available_models": []}

    async def get_rate_limiter_stats(self) -> Optional[Dict[str, Any]]:
        """Get rate limiter statistics if available."""
        if self.rate_limiter:
            return await self.rate_limiter.get_stats()
        return None

    def get_prompt(
        self,
        category: str,
        function: str,
        name: str = "default",
        language: str = "en",
        **kwargs,
    ) -> str:
        """
        Get a formatted prompt from the prompt manager.

        Convenience method that wraps prompt_manager.get_prompt().
        """
        return self.prompt_manager.get_prompt(
            category=category, function=function, name=name, language=language, **kwargs
        )

    # ============================================================================
    # MULTI-LLM METHODS (Phase 2: Async Orchestration)
    # ============================================================================

    async def generate_multi(
        self,
        prompt: str,
        models: Optional[List[str]] = None,
        temperature: Optional[float] = None,
        max_tokens: int = 2000,
        timeout: Optional[float] = None,
        system_message: Optional[str] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        """
        Call multiple LLMs in parallel, wait for all to complete.

        Delegates to multi-service.
        """
        if self.multi_service:
            return await self.multi_service.generate_multi(
                prompt=prompt,
                models=models,
                temperature=temperature,
                max_tokens=max_tokens,
                timeout=timeout,
                system_message=system_message,
                **kwargs,
            )
        raise LLMServiceError("Multi-service not initialized")

    async def generate_progressive(
        self,
        prompt: str,
        models: Optional[List[str]] = None,
        temperature: Optional[float] = None,
        max_tokens: int = 2000,
        timeout: Optional[float] = None,
        system_message: Optional[str] = None,
        **kwargs,
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """
        Call multiple LLMs in parallel, yield results as each completes.

        Delegates to multi-service.
        """
        if self.multi_service:
            async for result in self.multi_service.generate_progressive(
                prompt=prompt,
                models=models,
                temperature=temperature,
                max_tokens=max_tokens,
                timeout=timeout,
                system_message=system_message,
                **kwargs,
            ):
                yield result
        else:
            raise LLMServiceError("Multi-service not initialized")

    async def stream_progressive(
        self,
        prompt: str,
        models: Optional[List[str]] = None,
        temperature: Optional[float] = None,
        max_tokens: int = 2000,
        timeout: Optional[float] = None,
        system_message: Optional[str] = None,
        user_id: Optional[int] = None,
        organization_id: Optional[int] = None,
        request_type: str = "ai_brainstorm",
        diagram_type: Optional[str] = None,
        endpoint_path: Optional[str] = None,
        session_id: Optional[str] = None,
        conversation_id: Optional[str] = None,
        **kwargs,
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """
        Stream from multiple LLMs concurrently, yield tokens as they arrive.

        Delegates to multi-service.
        """
        if self.multi_service:
            async for chunk in self.multi_service.stream_progressive(
                prompt=prompt,
                models=models,
                temperature=temperature,
                max_tokens=max_tokens,
                timeout=timeout,
                system_message=system_message,
                user_id=user_id,
                organization_id=organization_id,
                request_type=request_type,
                diagram_type=diagram_type,
                endpoint_path=endpoint_path,
                session_id=session_id,
                conversation_id=conversation_id,
                **kwargs,
            ):
                yield chunk
        else:
            raise LLMServiceError("Multi-service not initialized")

    async def generate_race(
        self,
        prompt: str,
        models: Optional[List[str]] = None,
        temperature: Optional[float] = None,
        max_tokens: int = 2000,
        timeout: Optional[float] = None,
        system_message: Optional[str] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        """
        Call multiple LLMs in parallel, return first successful result.

        Delegates to multi-service.
        """
        if self.multi_service:
            return await self.multi_service.generate_race(
                prompt=prompt,
                models=models,
                temperature=temperature,
                max_tokens=max_tokens,
                timeout=timeout,
                system_message=system_message,
                **kwargs,
            )
        raise LLMServiceError("Multi-service not initialized")

    async def compare_responses(
        self,
        prompt: str,
        models: Optional[List[str]] = None,
        temperature: Optional[float] = None,
        max_tokens: int = 2000,
        system_message: Optional[str] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        """
        Generate responses from multiple LLMs and return for comparison.

        Delegates to multi-service.
        """
        if self.multi_service:
            return await self.multi_service.compare_responses(
                prompt=prompt,
                models=models,
                temperature=temperature,
                max_tokens=max_tokens,
                system_message=system_message,
                **kwargs,
            )
        raise LLMServiceError("Multi-service not initialized")

    def get_performance_metrics(self, model: Optional[str] = None) -> Dict[str, Any]:
        """
        Get performance metrics for models.

        Args:
            model: Specific model name, or None for all models

        Returns:
            Dictionary of performance metrics
        """
        return self.performance_tracker.get_metrics(model)

    def get_fastest_model(self, models: Optional[List[str]] = None) -> Optional[str]:
        """
        Get fastest model based on recent performance.

        Args:
            models: List of models to compare (default: all available)

        Returns:
            Name of fastest model
        """
        if models is None:
            models = self.get_available_models()

        return self.performance_tracker.get_fastest_model(models)


# Singleton instance
llm_service = LLMService()

__all__ = ["llm_service", "LLMService"]
