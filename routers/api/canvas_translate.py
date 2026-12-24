"""
Canvas node label translation API (DashScope ``qwen3.8-flash``).

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import json
import logging
import re
import time
from collections.abc import AsyncIterator
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from config.database import get_async_db
from models.domain.auth import User
from models.requests.requests_canvas_translate import (
    CANVAS_TRANSLATE_MODEL,
    TranslateDiagramLabelResult,
    TranslateDiagramLabelsRequest,
    TranslateNodeLabelRequest,
    canvas_translate_language_name,
)
from services.auth.thinking_coin.client_event_service import load_user_org
from services.auth.thinking_coin.event_hub import (
    merge_mutation_footers,
    mutation_to_footer,
    track_client_event,
)
from services.auth.thinking_coin.token_usage_link import merge_usage_dicts
from services.auth.thinking_coin.usage_wire import (
    assert_llm_usage_budget,
    thinking_coin_post_llm_success_mutation,
)
from services.llm.manual_usage import record_manual_usage
from services.infrastructure.http.error_handler import (
    LLMServiceError,
    ThinkingCoinInsufficientError,
    UserDailyTokenCapExceededError,
)
from services.learning_space.ai_gate import assert_student_ai_capability
from services.llm import llm_service
from services.llm.org_result_cache import (
    fingerprint_org_payload,
    get_org_llm_result,
    load_or_generate_org_llm_result,
    normalize_org_cache_text,
    positive_org_id,
    store_org_llm_result,
)
from services.monitoring.module_activity import schedule_module_activity
from services.utils.error_types import BACKGROUND_INFRA_ERRORS, JSON_PARSE_ERRORS
from utils.auth import get_current_user_or_api_key
from utils.auth.thinking_coin_config import EVENT_DIAGRAM_TRANSLATE, THINKING_COIN_MODE_BATCH_INNER
from utils.chinese_language_policy import guard_user_visible, simplified_chinese_forbidden
from utils.db.session_open import actor_rls_session

from .diagram_generation import assert_collab_blocks_canvas_ai
from .helpers import check_endpoint_rate_limit, get_rate_limit_identifier

logger = logging.getLogger(__name__)

router = APIRouter(tags=["api"])

_OUTPUT_WHITESPACE_RE = re.compile(r"\s+")
_BATCH_CHUNK_SIZE = 40
_STREAM_CHUNK_SIZE = 8


_TRADITIONAL_SCRIPT_RULE = "\n- For Chinese text, use Traditional Chinese characters (繁體中文), not Simplified.\n"


def _chinese_script_extra_rules(ui_locale: Optional[str], *, force_traditional: bool = False) -> str:
    """Append output-script hints when translating to Chinese (target code is often zh)."""
    if force_traditional:
        return _TRADITIONAL_SCRIPT_RULE
    if not ui_locale:
        return ""
    if ui_locale in ("zh-tw", "zh-hant", "hk", "mo"):
        return _TRADITIONAL_SCRIPT_RULE
    if ui_locale == "zh":
        return "\n- For Chinese text, use Simplified Chinese characters (简体中文).\n"
    return ""


def _normalize_translated_text(raw: str) -> str:
    """Collapse whitespace to a single line suitable for node labels."""
    stripped = (raw or "").strip()
    if not stripped:
        return ""
    single_line = _OUTPUT_WHITESPACE_RE.sub(" ", stripped)
    return single_line[:4096]


def _coerce_llm_text(raw: object) -> str:
    """Coerce llm text."""
    if isinstance(raw, list):
        return str(raw[0]) if raw else ""
    return str(raw)


def _parse_translations_json(llm_text: str, expected_len: int) -> list[str]:
    """Parse translations json."""
    text = llm_text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start < 0 or end <= start:
            raise
        data = json.loads(text[start : end + 1])
    translations = data.get("translations")
    if not isinstance(translations, list):
        raise ValueError("missing translations array")
    if len(translations) != expected_len:
        raise ValueError("translations length mismatch")
    out: list[str] = []
    for item in translations:
        if not isinstance(item, str):
            raise ValueError("translation must be string")
        normalized = _normalize_translated_text(item)
        if not normalized:
            raise ValueError("empty translation")
        out.append(normalized)
    return out


_CANVAS_TRANSLATE_REQUEST_TYPE = "canvas_translate"


def _translate_cache_payload(text: str, lang_name: str, extra_rules: str) -> dict[str, Any]:
    """Exact-match key for one source label."""
    return {
        "text": normalize_org_cache_text(text),
        "lang": normalize_org_cache_text(lang_name),
        "rules": normalize_org_cache_text(extra_rules),
        "model": CANVAS_TRANSLATE_MODEL,
    }


async def _translate_unique_texts_chunk(
    texts: list[str],
    lang_name: str,
    *,
    user_id: Optional[int],
    organization_id: Optional[int],
    diagram_type: Optional[str],
    extra_rules: str = "",
    endpoint_path: str = "/api/canvas/translate_diagram_labels",
    batch_billing: bool = False,
    usage_parts: Optional[list[dict[str, Any]]] = None,
) -> list[str]:
    """Translate unique texts chunk, filling org cache hits first."""
    resolved: dict[str, str] = {}
    misses: list[str] = []
    org_id = positive_org_id(organization_id)
    for text in texts:
        if org_id is None:
            misses.append(text)
            continue
        fingerprint = fingerprint_org_payload(_translate_cache_payload(text, lang_name, extra_rules))
        cached = await get_org_llm_result("translate", org_id, fingerprint)
        translated = cached.get("text") if cached else None
        if isinstance(translated, str) and translated.strip():
            resolved[text] = translated
        else:
            misses.append(text)

    if misses:
        payload = json.dumps(misses, ensure_ascii=False)
        system_message = (
            "You translate diagram labels (node or relationship text). Output rules:\n"
            '- Respond with only a JSON object: {"translations": ["...", ...]}.\n'
            "- The translations array MUST have exactly the same length and order as the input JSON array.\n"
            "- Each element must be only the translated string.\n"
            "- No markdown fences, no explanations.\n"
            "- Preserve meaning. Keep proper nouns when commonly left untranslated.\n"
            "- Do not add prefixes.\n"
            "- Each result is one label. Do not add a second language line or a gloss.\n"
            f"- Target language: {lang_name}."
            f"{extra_rules}"
        )
        user_message = f"Translate each string in this JSON array (same order):\n{payload}"
        max_tokens = min(8192, max(384, 64 * len(misses) + 400))
        llm_kwargs: dict[str, Any] = {}
        if batch_billing:
            llm_kwargs["thinking_coin_mode"] = THINKING_COIN_MODE_BATCH_INNER
            raw, usage = await llm_service.chat_with_usage(
                prompt=user_message,
                system_message=system_message,
                model=CANVAS_TRANSLATE_MODEL,
                temperature=0.2,
                max_tokens=max_tokens,
                use_knowledge_base=False,
                skip_load_balancing=False,
                user_id=user_id,
                organization_id=organization_id,
                request_type=_CANVAS_TRANSLATE_REQUEST_TYPE,
                diagram_type=diagram_type,
                endpoint_path=endpoint_path,
                **llm_kwargs,
            )
            if usage_parts is not None and isinstance(usage, dict) and usage:
                usage_parts.append(usage)
        else:
            raw = await llm_service.chat(
                prompt=user_message,
                system_message=system_message,
                model=CANVAS_TRANSLATE_MODEL,
                temperature=0.2,
                max_tokens=max_tokens,
                use_knowledge_base=False,
                skip_load_balancing=False,
                user_id=user_id,
                organization_id=organization_id,
                request_type=_CANVAS_TRANSLATE_REQUEST_TYPE,
                diagram_type=diagram_type,
                endpoint_path=endpoint_path,
            )
        generated = _parse_translations_json(_coerce_llm_text(raw), len(misses))
        for source, translated in zip(misses, generated, strict=True):
            resolved[source] = translated
            if org_id is None:
                continue
            fingerprint = fingerprint_org_payload(_translate_cache_payload(source, lang_name, extra_rules))
            await store_org_llm_result("translate", org_id, fingerprint, {"text": translated})
    return [resolved[text] for text in texts]


def _diagram_ordered_unique_texts(req: TranslateDiagramLabelsRequest) -> list[str]:
    """Deduplicate label texts in first-seen order (same as batch endpoint)."""
    ordered_texts: list[str] = []
    seen_keys: set[str] = set()
    for item in req.items:
        key = item.text.strip()
        if key not in seen_keys:
            seen_keys.add(key)
            ordered_texts.append(key)
    return ordered_texts


def _ndjson_line(obj: dict) -> bytes:
    """Ndjson line."""
    return json.dumps(obj, ensure_ascii=False).encode("utf-8") + b"\n"


async def _claim_diagram_translate_earn(current_user: Optional[User]) -> dict[str, Any]:
    """Credit once-per-day translate exploration reward; returns thinking_coins footer."""
    if current_user is None:
        return {}
    try:
        async with actor_rls_session(current_user) as db:
            org = await load_user_org(current_user)
            mutation = await track_client_event(db, current_user, org, EVENT_DIAGRAM_TRANSLATE)
            return mutation_to_footer(mutation)
    except BACKGROUND_INFRA_ERRORS as exc:
        logger.debug("Failed to claim diagram_translate thinking coins: %s", exc)
        return {}


async def _settle_batch_translate_coins(
    *,
    user_id: Optional[int],
    organization_id: Optional[int],
    endpoint_path: str,
    duration: float,
    usage_parts: list[dict[str, Any]],
) -> dict[str, Any]:
    """Record merged usage and debit once after a multi-chunk translate action."""
    merged = merge_usage_dicts(usage_parts) if usage_parts else {}
    snapshot = await record_manual_usage(
        model_alias=CANVAS_TRANSLATE_MODEL,
        usage_data=merged or None,
        request_type=_CANVAS_TRANSLATE_REQUEST_TYPE,
        user_id=user_id,
        organization_id=organization_id,
        endpoint_path=endpoint_path,
        response_time=duration,
        success=True,
    )
    if user_id is None:
        return {}
    mutation = await thinking_coin_post_llm_success_mutation(
        user_id,
        organization_id,
        _CANVAS_TRANSLATE_REQUEST_TYPE,
        snapshot,
    )
    return mutation_to_footer(mutation)


def _merge_thinking_footers(*footers: dict[str, Any]) -> dict[str, Any]:
    """Prefer last non-empty footer (earn after spend)."""
    return merge_mutation_footers(*footers)


async def _translate_diagram_labels_ndjson(
    req: TranslateDiagramLabelsRequest,
    *,
    lang_name: str,
    script_rules: str,
    user_id: Optional[int],
    organization_id: Optional[int],
    current_user: Optional[User] = None,
) -> AsyncIterator[bytes]:
    """
    Translate in small unique-text chunks; emit one NDJSON row per diagram item as chunks complete.
    """
    yield _ndjson_line({"event": "start", "total_items": len(req.items)})
    ordered_texts = _diagram_ordered_unique_texts(req)
    translation_for_text: dict[str, str] = {}
    usage_parts: list[dict[str, Any]] = []
    batch_started = time.time()
    try:
        for start in range(0, len(ordered_texts), _STREAM_CHUNK_SIZE):
            chunk = ordered_texts[start : start + _STREAM_CHUNK_SIZE]
            translated_part = await _translate_unique_texts_chunk(
                chunk,
                lang_name,
                user_id=user_id,
                organization_id=organization_id,
                diagram_type=req.diagram_type,
                extra_rules=script_rules,
                endpoint_path="/api/canvas/translate_diagram_labels_stream",
                batch_billing=True,
                usage_parts=usage_parts,
            )
            for original, translated in zip(chunk, translated_part, strict=True):
                translation_for_text[original] = guard_user_visible(translated)
            chunk_set = set(chunk)
            for item in req.items:
                key = item.text.strip()
                if key not in chunk_set:
                    continue
                translated = translation_for_text.get(key, "")
                if not translated:
                    yield _ndjson_line({"event": "error", "detail": "Translation produced an empty result"})
                    return
                yield _ndjson_line(
                    {
                        "event": "item",
                        "item_id": item.item_id,
                        "item_kind": item.item_kind,
                        "translated_text": translated,
                    }
                )
        spend_footer = await _settle_batch_translate_coins(
            user_id=user_id,
            organization_id=organization_id,
            endpoint_path="/api/canvas/translate_diagram_labels_stream",
            duration=time.time() - batch_started,
            usage_parts=usage_parts,
        )
        earn_footer = await _claim_diagram_translate_earn(current_user)
        done_payload: dict[str, Any] = {"event": "done"}
        coins_footer = _merge_thinking_footers(spend_footer, earn_footer)
        if coins_footer:
            done_payload["thinking_coins"] = coins_footer
        yield _ndjson_line(done_payload)
    except ThinkingCoinInsufficientError as coin_exc:
        yield _ndjson_line(
            {
                "event": "error",
                "detail": coin_exc.user_message,
                "error_type": "thinking_coin_insufficient",
            }
        )
    except UserDailyTokenCapExceededError as cap_exc:
        yield _ndjson_line({"event": "error", "detail": cap_exc.user_message})
    except LLMServiceError as exc:
        logger.warning("canvas_translate stream LLM error: %s", exc)
        yield _ndjson_line({"event": "error", "detail": "Translation service temporarily unavailable"})
    except (ValueError, json.JSONDecodeError) as exc:
        logger.warning("canvas_translate stream parse error: %s", exc)
        yield _ndjson_line({"event": "error", "detail": "Translation produced an invalid result"})
    except JSON_PARSE_ERRORS as exc:
        logger.error("canvas_translate stream failed: %s", exc, exc_info=True)
        yield _ndjson_line({"event": "error", "detail": "Translation failed"})


async def _ownership_check_diagram_translate(
    diagram_id: Optional[str],
    current_user: Optional[User],
) -> None:
    """Ownership check diagram translate."""
    await assert_collab_blocks_canvas_ai(diagram_id, current_user)


@router.post("/canvas/translate_node_label")
async def translate_node_label(
    req: TranslateNodeLabelRequest,
    request: Request,
    current_user: Optional[User] = Depends(get_current_user_or_api_key),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """
    Translate a single diagram node label using DashScope ``qwen3.8-flash``.
    """
    if current_user is not None:
        await assert_student_ai_capability(db, current_user, request, "translate")
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit(
        "canvas_translate_node_label",
        identifier,
        max_requests=60,
        window_seconds=60,
    )

    await _ownership_check_diagram_translate(req.diagram_id, current_user)

    lang_code = req.target_language
    lang_name = canvas_translate_language_name(lang_code)
    source_text = req.text.strip()
    if not source_text:
        raise HTTPException(status_code=400, detail="text must not be empty")

    if current_user and hasattr(current_user, "id"):
        schedule_module_activity(
            user=current_user,
            module="canvas",
            redis_activity_type="canvas_translate",
            request=request,
            details={"endpoint": "translate_node_label", "target_language": lang_code},
            detail=f"node lang={lang_code}",
            usage_source="mindgraph",
            usage_action="canvas_translate",
            title=f"translate→{lang_code}",
            prompt_preview=source_text[:120],
            diagram_id=req.diagram_id,
        )

    system_message = (
        "You translate text for a diagram node label. Rules:\n"
        "- Output only the translation in the target language. No quotes, markdown, or explanations.\n"
        "- Preserve meaning. Keep proper nouns when commonly left untranslated.\n"
        "- Do not add prefixes like 'Translation:'.\n"
        "- Return one label. Do not add a second language line or a gloss.\n"
        f"- Target language: {lang_name}."
        + (_TRADITIONAL_SCRIPT_RULE if simplified_chinese_forbidden() and lang_code == "zh" else "")
    )
    user_message = f"Translate this label:\n{source_text}"

    user_id = current_user.id if current_user and hasattr(current_user, "id") else None
    organization_id = (
        getattr(current_user, "organization_id", None) if current_user and hasattr(current_user, "id") else None
    )

    cache_fields = _translate_cache_payload(source_text, lang_name, "")

    async def _generate_label() -> dict[str, Any] | None:
        raw = await llm_service.chat(
            prompt=user_message,
            system_message=system_message,
            model=CANVAS_TRANSLATE_MODEL,
            temperature=0.2,
            max_tokens=512,
            use_knowledge_base=False,
            skip_load_balancing=False,
            user_id=user_id,
            organization_id=organization_id,
            request_type="canvas_translate",
            diagram_type=req.diagram_type,
            endpoint_path="/api/canvas/translate_node_label",
        )
        if isinstance(raw, list):
            raw = raw[0] if raw else ""
        normalized_inner = _normalize_translated_text(str(raw))
        if not normalized_inner:
            return None
        return {"text": normalized_inner}

    try:
        cached = await load_or_generate_org_llm_result(
            "translate",
            organization_id,
            cache_fields,
            _generate_label,
        )
    except LLMServiceError as exc:
        if isinstance(exc, (ThinkingCoinInsufficientError, UserDailyTokenCapExceededError)):
            raise
        logger.warning("canvas_translate LLM error: %s", exc)
        raise HTTPException(status_code=503, detail="Translation service temporarily unavailable") from exc
    except BACKGROUND_INFRA_ERRORS as exc:
        logger.error("canvas_translate failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=503, detail="Translation failed") from exc

    normalized = cached.get("text") if cached else ""
    if isinstance(normalized, str):
        normalized = guard_user_visible(normalized)
    if not isinstance(normalized, str) or not normalized:
        raise HTTPException(status_code=502, detail="Translation produced an empty result")

    earn_footer = await _claim_diagram_translate_earn(current_user)
    response_payload: dict[str, Any] = {"translated_text": normalized}
    if earn_footer:
        response_payload["thinking_coins"] = earn_footer
    return response_payload


@router.post("/canvas/translate_diagram_labels")
async def translate_diagram_labels(
    req: TranslateDiagramLabelsRequest,
    request: Request,
    current_user: Optional[User] = Depends(get_current_user_or_api_key),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """
    Translate many diagram labels (node and connection text) in batched LLM calls.
    """
    if current_user is not None:
        await assert_student_ai_capability(db, current_user, request, "translate")
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit(
        "canvas_translate_diagram_labels",
        identifier,
        max_requests=15,
        window_seconds=60,
    )
    await _ownership_check_diagram_translate(req.diagram_id, current_user)

    lang_code = req.target_language
    lang_name = canvas_translate_language_name(lang_code, req.ui_locale)
    force_traditional = simplified_chinese_forbidden() and lang_code == "zh"
    script_rules = _chinese_script_extra_rules(req.ui_locale, force_traditional=force_traditional)

    if current_user and hasattr(current_user, "id"):
        schedule_module_activity(
            user=current_user,
            module="canvas",
            redis_activity_type="canvas_translate",
            request=request,
            details={"endpoint": "translate_diagram_labels", "target_language": lang_code},
            detail=f"diagram lang={lang_code}",
            usage_source="mindgraph",
            usage_action="canvas_translate",
            title=f"translate_diagram→{lang_code}",
            prompt_preview=f"labels→{lang_code}",
            diagram_id=req.diagram_id,
        )

    ordered_texts = _diagram_ordered_unique_texts(req)

    translation_for_text: dict[str, str] = {}
    user_id = current_user.id if current_user and hasattr(current_user, "id") else None
    organization_id = (
        getattr(current_user, "organization_id", None) if current_user and hasattr(current_user, "id") else None
    )

    try:
        batch_started = time.time()
        usage_parts: list[dict[str, Any]] = []
        if user_id is not None:
            await assert_llm_usage_budget(user_id, organization_id, _CANVAS_TRANSLATE_REQUEST_TYPE)
        for start in range(0, len(ordered_texts), _BATCH_CHUNK_SIZE):
            chunk = ordered_texts[start : start + _BATCH_CHUNK_SIZE]
            translated_part = await _translate_unique_texts_chunk(
                chunk,
                lang_name,
                user_id=user_id,
                organization_id=organization_id,
                diagram_type=req.diagram_type,
                extra_rules=script_rules,
                batch_billing=True,
                usage_parts=usage_parts,
            )
            for original, translated in zip(chunk, translated_part, strict=True):
                translation_for_text[original] = guard_user_visible(translated)
    except LLMServiceError as exc:
        if isinstance(exc, (ThinkingCoinInsufficientError, UserDailyTokenCapExceededError)):
            raise
        logger.warning("canvas_translate batch LLM error: %s", exc)
        raise HTTPException(
            status_code=503,
            detail="Translation service temporarily unavailable",
        ) from exc
    except (ValueError, json.JSONDecodeError) as exc:
        logger.warning("canvas_translate batch parse error: %s", exc)
        raise HTTPException(
            status_code=502,
            detail="Translation produced an invalid result",
        ) from exc
    except JSON_PARSE_ERRORS as exc:
        logger.error("canvas_translate batch failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=503, detail="Translation failed") from exc

    results: list[TranslateDiagramLabelResult] = []
    for item in req.items:
        original = item.text.strip()
        translated = translation_for_text.get(original, "")
        if not translated:
            raise HTTPException(status_code=502, detail="Translation produced an empty result")
        results.append(
            TranslateDiagramLabelResult(
                item_id=item.item_id,
                translated_text=translated,
                item_kind=item.item_kind,
            )
        )

    spend_footer = await _settle_batch_translate_coins(
        user_id=user_id,
        organization_id=organization_id,
        endpoint_path="/api/canvas/translate_diagram_labels",
        duration=time.time() - batch_started,
        usage_parts=usage_parts,
    )
    earn_footer = await _claim_diagram_translate_earn(current_user)
    response_payload: dict[str, Any] = {
        "translations": [item.model_dump() for item in results],
    }
    coins_footer = _merge_thinking_footers(spend_footer, earn_footer)
    if coins_footer:
        response_payload["thinking_coins"] = coins_footer
    return response_payload


@router.post("/canvas/translate_diagram_labels_stream")
async def translate_diagram_labels_stream(
    req: TranslateDiagramLabelsRequest,
    request: Request,
    current_user: Optional[User] = Depends(get_current_user_or_api_key),
    db: AsyncSession = Depends(get_async_db, scope="function"),
):
    """
    Stream translated labels as NDJSON (progressive UX): start, item rows, done.
    """
    if current_user is not None:
        await assert_student_ai_capability(db, current_user, request, "translate")
    identifier = get_rate_limit_identifier(current_user, request)
    await check_endpoint_rate_limit(
        "canvas_translate_diagram_labels_stream",
        identifier,
        max_requests=15,
        window_seconds=60,
    )
    await _ownership_check_diagram_translate(req.diagram_id, current_user)

    lang_code = req.target_language
    lang_name = canvas_translate_language_name(lang_code, req.ui_locale)
    force_traditional = simplified_chinese_forbidden() and lang_code == "zh"
    script_rules = _chinese_script_extra_rules(req.ui_locale, force_traditional=force_traditional)

    user_id = current_user.id if current_user and hasattr(current_user, "id") else None
    organization_id = (
        getattr(current_user, "organization_id", None) if current_user and hasattr(current_user, "id") else None
    )
    if user_id is not None:
        await assert_llm_usage_budget(user_id, organization_id, _CANVAS_TRANSLATE_REQUEST_TYPE)

    if current_user and hasattr(current_user, "id"):
        schedule_module_activity(
            user=current_user,
            module="canvas",
            redis_activity_type="canvas_translate",
            request=request,
            details={"endpoint": "translate_diagram_labels_stream", "target_language": lang_code},
            detail=f"diagram_stream lang={lang_code}",
            usage_source="mindgraph",
            usage_action="canvas_translate",
            title=f"translate_stream→{lang_code}",
            prompt_preview=f"labels_stream→{lang_code}",
            diagram_id=req.diagram_id,
        )

    return StreamingResponse(
        _translate_diagram_labels_ndjson(
            req,
            lang_name=lang_name,
            script_rules=script_rules,
            user_id=user_id,
            organization_id=organization_id,
            current_user=current_user,
        ),
        media_type="application/x-ndjson",
    )
