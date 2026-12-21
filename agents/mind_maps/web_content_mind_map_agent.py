"""
Content mind map agent — generates mind map specs from extracted text.

Used by Document Summary (document prompt) and Chrome/web flows (web prompt).
Document sources use the Qwen generation route, which follows the current
Qwen Flash id. Web sources stay on Express.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import logging
from typing import Any, Dict, List, Literal, Optional, Tuple

from agents.core.agent_utils import extract_json_from_response
from agents.mind_maps.mind_map_agent import MindMapAgent
from agents.mind_maps.mind_map_spec_normalize import canonicalize_mind_map_spec
from prompts import get_prompt
from prompts.ai_content_level import append_audience_instructions
from services.llm import llm_service
from services.utils.error_types import LLM_PIPELINE_ERRORS
from utils.prompt_locale import build_extracted_content_user_block, is_chinese_prompt_shell_language

logger = logging.getLogger(__name__)

ContentSourceKind = Literal["web", "document"]

_PROMPT_TYPE_BY_SOURCE: dict[str, str] = {
    "web": "web_content_generation",
    "document": "document_content_generation",
}

# ``qwen`` resolves through QWEN_MODEL_GENERATION (currently qwen3.8-flash).
_MODEL_BY_SOURCE: dict[str, str] = {
    "web": "express",
    "document": "qwen",
}

_RETRY_RULE_ZH_DOCUMENT = (
    "请重新生成：主分支必须为 4～8 个，并尽量按原文层级组织；"
    "只有原文一级结构超出该范围时才做最小合并或下沉；每个主分支至少包含一个子项。"
)
_RETRY_RULE_ZH_WEB = "请重新生成：主分支必须为 4～8 个，内容较多时先归纳为主题再分组；每个主分支至少包含一个子项。"
_RETRY_RULE_EN_DOCUMENT = (
    "Regenerate with 4 to 8 main branches and follow the source hierarchy. "
    "Merge or promote levels only when the source top level is outside that range, "
    "and give every main branch at least one sub-item."
)
_RETRY_RULE_EN_WEB = (
    "Regenerate with 4 to 8 main branches, grouping detailed sections under broader themes, "
    "and give every main branch at least one sub-item."
)


def _with_validation_feedback(
    generation_instructions: Optional[str],
    validation_msg: str,
    language: str,
    source_kind: ContentSourceKind = "web",
) -> str:
    """Append the failed validation rule so the retry can correct its structure."""
    chinese_shell = is_chinese_prompt_shell_language(language)
    if chinese_shell and source_kind == "document":
        retry_rule = _RETRY_RULE_ZH_DOCUMENT
    elif chinese_shell:
        retry_rule = _RETRY_RULE_ZH_WEB
    elif source_kind == "document":
        retry_rule = _RETRY_RULE_EN_DOCUMENT
    else:
        retry_rule = _RETRY_RULE_EN_WEB
    if chinese_shell:
        feedback = f"重要：上一次生成未通过校验：{validation_msg}。{retry_rule}"
    else:
        feedback = f"IMPORTANT: The previous answer failed validation: {validation_msg}. {retry_rule}"
    return append_audience_instructions(generation_instructions or "", feedback)


class WebContentMindMapAgent(MindMapAgent):
    """Mind map generation from extracted content (web page or document)."""

    async def generate_from_page_content(
        self,
        page_content: str,
        language: str = "en",
        content_format: str = "text/plain",
        page_title: Optional[str] = None,
        page_url: Optional[str] = None,
        user_id: Optional[int] = None,
        organization_id: Optional[int] = None,
        request_type: str = "diagram_generation",
        endpoint_path: Optional[str] = None,
        http_request_id: Optional[str] = None,
        source_kind: ContentSourceKind = "web",
        generation_instructions: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Generate a mind map from extracted page or document content.

        An invalid first answer gets one retry with the validation message as feedback.
        """
        llm_kwargs: Dict[str, Any] = {
            "page_content": page_content,
            "language": language,
            "content_format": content_format,
            "page_title": page_title,
            "page_url": page_url,
            "user_id": user_id,
            "organization_id": organization_id,
            "request_type": request_type,
            "endpoint_path": endpoint_path,
            "http_request_id": http_request_id,
            "source_kind": source_kind,
        }
        try:
            spec, recovery_warnings = await self._spec_from_extracted_content(
                **llm_kwargs,
                generation_instructions=generation_instructions,
            )
            if not spec:
                return {
                    "success": False,
                    "error": "Failed to generate mind map specification from content",
                }

            spec = canonicalize_mind_map_spec(spec)
            is_valid, validation_msg = self.validate_output(spec)
            if not is_valid:
                logger.warning("WebContentMindMapAgent: validation failed, retrying once: %s", validation_msg)
                retry_spec, retry_warnings = await self._spec_from_extracted_content(
                    **llm_kwargs,
                    generation_instructions=_with_validation_feedback(
                        generation_instructions,
                        validation_msg,
                        language,
                        source_kind,
                    ),
                )
                if retry_spec:
                    retry_spec = canonicalize_mind_map_spec(retry_spec)
                    retry_valid, retry_msg = self.validate_output(retry_spec)
                    if retry_valid:
                        spec, recovery_warnings, is_valid = retry_spec, retry_warnings, True
                    else:
                        validation_msg = retry_msg
            if not is_valid:
                if recovery_warnings:
                    err = (
                        f"Partial recovery attempted but validation failed: {validation_msg}. "
                        "Original LLM response had issues."
                    )
                else:
                    err = f"Generated invalid specification: {validation_msg}"
                return {"success": False, "error": err}

            enhanced_spec = await self.enhance_spec(spec)
            result: Dict[str, Any] = {
                "success": True,
                "spec": enhanced_spec,
                "diagram_type": self.diagram_type,
            }
            if recovery_warnings:
                result["warning"] = (
                    "LLM response had issues. Some branches may be missing. You can use auto-complete to add more."
                )
                result["recovery_warnings"] = recovery_warnings
            return result

        except LLM_PIPELINE_ERRORS as exc:
            return {"success": False, "error": f"Generation failed: {str(exc)}"}

    async def _spec_from_extracted_content(
        self,
        page_content: str,
        language: str,
        content_format: str,
        page_title: Optional[str],
        page_url: Optional[str],
        user_id: Optional[int],
        organization_id: Optional[int],
        request_type: str,
        endpoint_path: Optional[str],
        http_request_id: Optional[str] = None,
        source_kind: ContentSourceKind = "web",
        generation_instructions: Optional[str] = None,
    ) -> Tuple[Optional[Dict[str, Any]], Optional[List[str]]]:
        """Call LLM to build mind map spec from extracted text."""
        prompt_type = _PROMPT_TYPE_BY_SOURCE[source_kind]
        system_prompt = get_prompt("mind_map", language, prompt_type)
        if not system_prompt:
            return None, None

        user_block = append_audience_instructions(
            build_extracted_content_user_block(
                page_content=page_content,
                language=language,
                content_format=content_format,
                page_title=page_title,
                page_url=page_url,
                source_kind=source_kind,
            ),
            generation_instructions,
        )

        response = await llm_service.chat(
            prompt=user_block,
            model=_MODEL_BY_SOURCE[source_kind],
            system_message=system_prompt,
            max_tokens=4000,
            temperature=0.9,
            user_id=user_id,
            organization_id=organization_id,
            request_type=request_type,
            endpoint_path=endpoint_path,
            diagram_type="mind_map",
            use_knowledge_base=False,
            http_request_id=http_request_id,
        )

        return self._parse_spec_response(response)

    def _parse_spec_response(
        self,
        response: Any,
    ) -> Tuple[Optional[Dict[str, Any]], Optional[List[str]]]:
        """Parse LLM response into spec."""
        if not response:
            return None, None

        recovery_warnings = None
        if isinstance(response, dict):
            spec = response
        else:
            response_str = str(response)
            spec = extract_json_from_response(response_str, allow_partial=True)
            if not spec:
                return None, None
            if spec.get("_partial_recovery"):
                warnings = spec.get("_recovery_warnings", [])
                recovery_warnings = warnings
                spec.pop("_partial_recovery", None)
                spec.pop("_recovery_warnings", None)
                spec.pop("_recovered_count", None)
        return spec, recovery_warnings
