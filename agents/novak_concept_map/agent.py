"""
MindGraph BaseAgent wrapper for the multi-stage Novak concept map generator.

Connects the isolated 5-stage Novak LLM pipeline and M2 deterministic compiler
to MindGraph's native ``dispatch_llm_chat()`` routing, token accounting, and
typed SSE progress events — completely independent of legacy concept map code.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import replace
from typing import Any, Dict

from agents.core.agent_result import agent_validation_failure
from agents.core.base_agent import BaseAgent
from agents.core.generate_events import (
    EventEmitter,
    phase_emitter_from_event_emitter,
)
from agents.core.llm_spec_stream import (
    JSON_OBJECT_RESPONSE_FORMAT,
    dispatch_llm_chat,
    llm_dispatch_kwargs,
)
from agents.novak_concept_map.pipeline import (
    PASSTHROUGH_LLM_ERRORS,
    LLMStageCaller,
    LLMStageRequest,
    NovakPipelineConfig,
    NovakPipelineResult,
    detect_prompt_language,
    run_novak_generation_pipeline,
)
from agents.novak_concept_map.prompts import is_zh_language
from services.utils.error_types import JSON_PARSE_ERRORS, LLM_CALL_FAILURES

logger = logging.getLogger(__name__)


class NovakConceptMapAgent(BaseAgent):
    """Multi-stage Novak hierarchical concept map generator implementing BaseAgent."""

    def __init__(
        self,
        model: str = "qwen",
        *,
        pipeline_config: NovakPipelineConfig | None = None,
        llm_caller: LLMStageCaller | None = None,
    ) -> None:
        """Initialize the Novak agent with MindGraph's model key and optional overrides."""
        super().__init__(model=model)
        self.diagram_type = "concept_map"
        self.pipeline_config = pipeline_config or NovakPipelineConfig()
        self._custom_llm_caller = llm_caller
        self.last_pipeline_result: NovakPipelineResult | None = None

    def _build_llm_caller(self, call_context: dict[str, Any]) -> LLMStageCaller:
        """Build an async LLM caller backed by MindGraph's dispatch_llm_chat."""
        if self._custom_llm_caller is not None:
            return self._custom_llm_caller

        event_emit: EventEmitter | None = call_context.get("event_emit")
        phase_emit = call_context.get("phase_emit") or phase_emitter_from_event_emitter(event_emit)
        base_kwargs = llm_dispatch_kwargs(
            {**call_context, "phase_emit": phase_emit},
            diagram_type="concept_map",
            request_type=call_context.get("request_type", "diagram_generation"),
        )
        model_name = self.model

        async def _call_stage(stage_request: LLMStageRequest) -> str | dict[Any, Any]:
            logger.debug(
                "NovakConceptMapAgent calling stage '%s' (model=%s, max_tokens=%d, temp=%.2f)",
                stage_request.stage_name,
                model_name,
                stage_request.max_tokens,
                stage_request.temperature,
            )
            return await dispatch_llm_chat(
                prompt=stage_request.prompt,
                model=model_name,
                structured_json=True,
                response_format=JSON_OBJECT_RESPONSE_FORMAT,
                max_tokens=stage_request.max_tokens,
                temperature=stage_request.temperature,
                **base_kwargs,
            )

        return _call_stage

    async def generate_graph(
        self,
        user_prompt: str,
        language: str = "zh",
        dimension_preference: str | None = None,
        fixed_dimension: str | None = None,
        dimension_only_mode: bool | None = None,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """Generate a MindGraph Canvas Persist Spec for a Novak hierarchical concept map."""
        _ = (dimension_preference, fixed_dimension, dimension_only_mode)
        cleaned_prompt = (user_prompt or "").strip()
        resolved_lang = detect_prompt_language(cleaned_prompt, fallback=language or "zh")
        if not cleaned_prompt:
            msg = "请输入焦点问题或主题后再生成概念图。" if is_zh_language(resolved_lang) else (
                "Please provide a focus question or topic to generate a concept map."
            )
            return agent_validation_failure(msg)

        effective_config = self.pipeline_config
        if kwargs.get("max_critic_rounds") is not None:
            try:
                rounds = max(0, min(4, int(kwargs["max_critic_rounds"])))
                effective_config = replace(effective_config, max_critic_rounds=rounds)
            except (TypeError, ValueError):
                pass
        if kwargs.get("always_run_semantic_audit") is not None:
            effective_config = replace(
                effective_config,
                always_run_semantic_audit=bool(kwargs["always_run_semantic_audit"]),
            )
        if kwargs.get("enable_fact_audit") is not None:
            effective_config = replace(
                effective_config,
                enable_fact_audit=bool(kwargs["enable_fact_audit"]),
            )

        event_emit: EventEmitter | None = kwargs.get("event_emit")
        cancel_event: asyncio.Event | None = kwargs.get("cancel_event")
        reference_text: str | None = kwargs.get("reference_text")
        caller = self._build_llm_caller(kwargs)

        try:
            result = await run_novak_generation_pipeline(
                cleaned_prompt,
                llm_caller=caller,
                language=resolved_lang,
                reference_text=reference_text,
                config=effective_config,
                event_emit=event_emit,
                cancel_event=cancel_event,
                model=self.model,
            )
        except asyncio.CancelledError:
            raise
        except PASSTHROUGH_LLM_ERRORS:
            raise
        except (*LLM_CALL_FAILURES, *JSON_PARSE_ERRORS) as exc:
            logger.error("NovakConceptMapAgent pipeline failed: %s", exc, exc_info=True)
            msg = (
                "概念图生成过程中出现异常，请稍后重试或换一种提问方式。"
                if is_zh_language(resolved_lang)
                else "Concept map generation encountered an error. Please retry or rephrase the focus question."
            )
            return agent_validation_failure(msg)

        self.last_pipeline_result = result
        if len(result.graph_ir.concepts) < 2:
            msg = (
                "未能提取出足够的概念节点，请补充更明确的焦点问题。"
                if is_zh_language(resolved_lang)
                else "Could not extract enough concepts; please provide a clearer focus question."
            )
            return agent_validation_failure(msg)

        response: Dict[str, Any] = {
            "success": True,
            "spec": result.compiled.canvas_spec,
        }
        if not result.compiled.validation.is_valid:
            error_codes = [
                issue.code
                for issue in result.compiled.validation.issues
                if issue.severity == "error"
            ]
            response["warning"] = (
                f"Generated with remaining structural advisories: {', '.join(error_codes)}"
            )
        return response
