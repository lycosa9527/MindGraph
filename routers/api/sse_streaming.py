"""SSE Streaming API Router.

API endpoint for Server-Sent Events streaming:
- /api/ai_assistant/stream: Stream AI assistant responses using Dify API

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import json
import logging
import time
from asyncio import CancelledError
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse

from clients.dify import DifyFile
from clients.dify_exceptions import DifyConversationNotFoundError
from clients.dify_http_errors import (
    dify_stream_chunk_is_upstream_outage,
    mindmate_turn_on_backup,
    mindmate_upstream_error_code,
)
from models import AIAssistantRequest, Messages, get_request_language
from models.domain.messages import Language
from models.domain.auth import User
from services.admin.user_usage_activity import schedule_user_usage_activity
from services.auth.thinking_coin.event_hub import mutation_to_footer
from services.auth.thinking_coin.token_usage_link import build_mindmate_usage_snapshot
from services.auth.thinking_coin.usage_wire import (
    assert_llm_usage_budget,
    thinking_coin_post_llm_success_mutation,
    thinking_coins_apply_to_user,
)
from services.diagram.generation_session_registry import register_generation_session
from services.diagram.home_library_handoff import (
    HomeLibraryHandoffHold,
    apply_home_library_handoff,
)
from services.dify.org_dify_inputs import (
    apply_diagram_input,
    apply_persona_inputs_for_organization_id,
)
from services.dify.org_mindmate_client import resolve_mindmate_dify_stream_short_lived
from services.dify.output_language_inputs import apply_turn_output_language
from services.dify.unified_conversations import (
    MindmateStreamDifyUserRejected,
    resolve_mindmate_stream_dify_user,
)
from services.infrastructure.http.error_handler import (
    ThinkingCoinInsufficientError,
    UserDailyTokenCapExceededError,
)
from services.infrastructure.http.sse_upstream_keepalive import iter_upstream_with_keepalive
from services.infrastructure.monitoring.mindmate_streaming import (
    mindmate_streaming_begin,
    mindmate_streaming_end,
)
from services.learning_space.ai_gate import assert_student_ai_capability
from services.mindmate.chain_of_thought import (
    MindmateThinkingGate,
    organization_shows_chain_of_thought,
)
from services.mindmate.dify_moderation_reply import rewrite_dify_moderation_answer
from services.mindmate.scoped_chat import ScopedChat
from services.mindmate.teaching_design_flag import (
    is_teaching_instruction_text,
    mindmate_meta_from_workflow_chunk,
    mindmate_meta_payload,
)
from services.monitoring.module_activity import track_module_activity
from services.redis.cache.redis_dify_conversation_list_cache import invalidate_conversation_list_cache
from services.redis.cache.redis_org_cache import org_cache
from services.redis.redis_token_buffer import get_token_tracker
from services.utils.error_types import BACKGROUND_INFRA_ERRORS
from utils.auth import get_current_user_or_api_key
from utils.auth.user_daily_token_quota import daily_token_limit_message
from utils.db.session_open import request_rls_session

logger = logging.getLogger(__name__)

router = APIRouter(tags=["api"])

# Keep proxy read timers alive during long Dify vision / workflow gaps (see deploy docs).
_SSE_KEEPALIVE_INTERVAL_S = 25.0
_SSE_KEEPALIVE_COMMENT = ": keepalive\n\n"


async def _prestream_dify_user(
    current_user: Optional[User],
    request: Request,
    req: AIAssistantRequest,
    scope: ScopedChat | None,
) -> str:
    """Resolve the Dify user, then close the session before the stream starts."""
    if current_user is None:
        return req.user_id
    async with request_rls_session(current_user, request) as db:
        await assert_student_ai_capability(db, current_user, request, "conversational_edit")
        if scope is not None:
            # The server verified the continuation. Do not probe web or MindBot history.
            return scope.dify_user_id
        if not hasattr(current_user, "id"):
            return req.user_id
        try:
            return await resolve_mindmate_stream_dify_user(
                db,
                current_user,
                conversation_id=req.conversation_id,
                dify_user_hint=req.dify_user,
            )
        except MindmateStreamDifyUserRejected as rejected:
            raise HTTPException(
                status_code=403,
                detail="dify_user does not match authenticated user",
            ) from rejected
        except DifyConversationNotFoundError as missing:
            raise HTTPException(status_code=404, detail="Conversation not found") from missing


def _internal_error_sse(lang: Language) -> str:
    """User-facing SSE error. The chat toast uses this text, not a raw exception."""
    text = Messages.error("internal_error", lang=lang)
    payload = {
        "event": "error",
        "error": text,
        "message": text,
        "error_type": "internal_error",
        "timestamp": int(time.time() * 1000),
    }
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


@router.post("/ai_assistant/stream")
async def ai_assistant_stream(
    req: AIAssistantRequest,
    request: Request,
    x_language: Optional[str] = None,
    current_user: Optional[User] = Depends(get_current_user_or_api_key),
) -> StreamingResponse:
    """
    Stream AI assistant responses using Dify API with SSE (async version).

    This is the CRITICAL endpoint for supporting 100+ concurrent SSE connections.
    Uses AsyncDifyClient for non-blocking streaming.
    """
    return await mindmate_stream_response(req, request, current_user, x_language=x_language)


async def mindmate_stream_response(
    req: AIAssistantRequest,
    request: Request,
    current_user: Optional[User],
    *,
    x_language: Optional[str],
    scope: ScopedChat | None = None,
) -> StreamingResponse:
    """Shared MindMate turn. Only trusted server callers can supply a private scope."""
    if scope is not None and current_user is None:
        raise HTTPException(status_code=401, detail="Authentication required")

    # Get language for error messages
    accept_language = request.headers.get("Accept-Language", "")
    lang = get_request_language(x_language, accept_language)

    # Reads finish and the session closes here. The Dify body must not keep a
    # transaction open past idle_in_transaction_session_timeout.
    dify_user_id = await _prestream_dify_user(current_user, request, req, scope)

    # Get message
    message = req.message.strip()

    # Track user activity (Redis + greppable log; usage row written on stream complete)
    if current_user and hasattr(current_user, "id"):
        await track_module_activity(
            user=current_user,
            module="mindmate",
            redis_activity_type="ai_assistant",
            request=request,
            details={
                "conversation_id": req.conversation_id,
                "user_id": req.user_id,
            },
            detail=f"conv={req.conversation_id or 'new'}",
            persist_usage=False,
        )

    # Handle Dify conversation opener trigger
    # When message is "start" with no conversation_id, this triggers Dify's opener
    is_opener = scope is None and message.lower() == "start" and not req.conversation_id
    if is_opener:
        logger.debug("[MindMate] Conversation opener triggered for user %s", req.user_id)
        logger.debug("[MindMate] Dify will respond with configured opening message")

    organization_id_for_dify = None
    if current_user and hasattr(current_user, "organization_id"):
        org_raw = getattr(current_user, "organization_id", None)
        organization_id_for_dify = int(org_raw) if org_raw is not None else None

    stream_target = await resolve_mindmate_dify_stream_short_lived(
        organization_id_for_dify,
        detail=Messages.error("ai_not_configured", lang),
        conversation_id=req.conversation_id,
        conversation_server=req.server,
    )
    dify_client = stream_target.client
    using_backup = stream_target.notify_backup
    on_backup_server = mindmate_turn_on_backup(
        notify_backup=using_backup,
        server=stream_target.server,
    )
    logger.debug(
        "MindMate Dify client resolved for org_id=%s url=%s",
        organization_id_for_dify,
        dify_client.api_url,
    )

    if scope is None:
        logger.debug("AI assistant request from user %s: %s...", req.user_id, message[:50])

    # Get user info for token tracking
    user_id_for_tracking = None
    organization_id_for_tracking = None
    if current_user and hasattr(current_user, "id"):
        user_id_for_tracking = current_user.id
        organization_id_for_tracking = getattr(current_user, "organization_id", None)

    stream_inputs: Dict[str, Any] = dict(req.inputs or {})
    apply_diagram_input(stream_inputs)
    stream_inputs["mg_dify_user"] = dify_user_id
    turn_id = stream_target.upstream_conversation_id if scope is not None else req.conversation_id
    if turn_id:
        stream_inputs["mg_conversation_id"] = turn_id
    await apply_persona_inputs_for_organization_id(stream_inputs, organization_id_for_dify)
    apply_turn_output_language(stream_inputs, current_user, req.language)

    show_chain_of_thought = False
    if scope is None and organization_id_for_dify is not None:
        cached_org = await org_cache.get_by_id(organization_id_for_dify)
        show_chain_of_thought = organization_shows_chain_of_thought(cached_org)
    thinking_gate = MindmateThinkingGate(show_chain_of_thought)

    if current_user and hasattr(current_user, "id"):
        await register_generation_session(
            channel="web",
            dify_user_id=dify_user_id,
            user_id=int(current_user.id),
            organization_id=organization_id_for_tracking,
            conversation_id=turn_id,
        )

    async def generate():
        """Async generator function for SSE streaming."""
        logger.debug("[GENERATOR] Async generator function called - starting execution")

        # SSE comment first so the HTTP response is established before any await.
        # Matches ai_brainstorm_streaming: avoids ASGI/middleware issues when the
        # client aborts during the first await. EventSource ignores ':' lines.
        yield ": stream_open\n\n"
        yield (
            "data: "
            + json.dumps(
                {
                    "event": "mindmate_chain_of_thought",
                    "show": thinking_gate.show,
                }
            )
            + "\n\n"
        )
        if using_backup:
            # One notice per request. The client shows the toast once per outage.
            yield f"data: {json.dumps({'event': 'mindmate_failover'})}\n\n"

        chunk_count = 0
        cancelled = False
        no_chunk_response_sent = False
        streaming_counter_held = False
        start_time = time.time()
        captured_usage: Dict[str, Any] = {}
        captured_conversation_id: Optional[str] = None
        reply_parts: list[str] = []
        handoff_hold = HomeLibraryHandoffHold()
        emitted_teaching_meta = False
        scoped_end: dict[str, str] | None = None

        if user_id_for_tracking is not None:
            try:
                await assert_llm_usage_budget(
                    user_id_for_tracking,
                    organization_id_for_tracking,
                    "mindmate",
                    estimated_tokens=1,
                    lang=lang,
                )
            except UserDailyTokenCapExceededError as cap_exc:
                err = {
                    "event": "error",
                    "error": daily_token_limit_message(lang, cap_exc.cap),
                    "error_type": "daily_token_cap",
                    "timestamp": int(time.time() * 1000),
                }
                yield f"data: {json.dumps(err)}\n\n"
                return
            except ThinkingCoinInsufficientError as coin_exc:
                err = {
                    "event": "error",
                    "error": coin_exc.user_message,
                    "error_type": "thinking_coin_insufficient",
                    "balance": coin_exc.balance,
                    "cost": coin_exc.cost,
                    "timestamp": int(time.time() * 1000),
                }
                yield f"data: {json.dumps(err)}\n\n"
                return

        try:
            await mindmate_streaming_begin()
            streaming_counter_held = True
            client = dify_client

            dify_files = None
            if req.files:
                dify_files = [
                    DifyFile(
                        type=f.type,
                        transfer_method=f.transfer_method,
                        url=f.url,
                        upload_file_id=f.upload_file_id,
                    )
                    for f in req.files
                ]
                files_count = len(dify_files)
                logger.debug("[STREAM] Attached %s files to request", files_count)

            if scope is None:
                logger.debug("[STREAM] Starting async stream_chat for message: %s...", message[:50])
            # A 主服务器 conversation id is unknown on 备用服务器. The resolver drops
            # it for that turn. A thread that already lives on the chosen server,
            # including one opened on 备用服务器 during the outage, keeps its id.
            dify_stream = client.stream_chat(
                message=message,
                user_id=dify_user_id,
                conversation_id=stream_target.upstream_conversation_id,
                files=dify_files,
                inputs=stream_inputs,
                auto_generate_name=req.auto_generate_name,
                workflow_id=req.workflow_id,
                trace_id=req.trace_id,
            )
            async for chunk in iter_upstream_with_keepalive(
                dify_stream,
                interval_seconds=_SSE_KEEPALIVE_INTERVAL_S,
            ):
                if chunk is None:
                    yield _SSE_KEEPALIVE_COMMENT
                    continue
                chunk_count += 1
                event_type = chunk.get("event", "unknown")
                if scope is None:
                    logger.debug("[STREAM] Received chunk %s: %s", chunk_count, event_type)

                chunk_conversation_id = chunk.get("conversation_id")
                if chunk_conversation_id and chunk_conversation_id != captured_conversation_id:
                    # New conversations have no id until Dify assigns one mid-stream; register the
                    # conversation-keyed session once it first appears so the generate_dingtalk tool
                    # can correlate by conversation_id (the start-of-stream dify_user_id registration
                    # already covers the first turn). Guard avoids re-writing on every chunk.
                    captured_conversation_id = chunk_conversation_id
                    if current_user and hasattr(current_user, "id"):
                        await register_generation_session(
                            channel="web",
                            dify_user_id=dify_user_id,
                            user_id=int(current_user.id),
                            organization_id=organization_id_for_tracking,
                            conversation_id=captured_conversation_id,
                        )

                if scope is not None:
                    # Workflow nodes, thoughts, errors and metadata can echo all Start
                    # inputs. Only pass visible text and a signed continuation to the UI.
                    if event_type == "error":
                        yield _internal_error_sse(lang)
                        return
                    if event_type not in ("message", "message_replace", "message_end"):
                        continue

                if event_type == "message_replace":
                    thinking_gate.on_message_replace()

                if event_type == "agent_thought":
                    thinking_gate.note_agent_thought(chunk)

                if event_type in ("message", "message_replace"):
                    answer_part = chunk.get("answer")
                    if isinstance(answer_part, str) and answer_part:
                        answer_part = rewrite_dify_moderation_answer(answer_part, lang)
                        chunk = {**chunk, "answer": answer_part}
                        visible = thinking_gate.visible_answer(answer_part)
                        if event_type == "message_replace":
                            reply_parts.clear()
                            handoff_hold.reset()
                        if visible:
                            ready_parts = handoff_hold.feed(visible)
                            if not ready_parts:
                                continue
                            rewritten_parts: list[str] = []
                            for ready in ready_parts:
                                rewritten_parts.append(await apply_home_library_handoff(ready, current_user))
                            visible = "".join(rewritten_parts)
                            if visible:
                                reply_parts.append(visible)
                            chunk = {**chunk, "answer": visible}
                        if scope is not None:
                            yield f"data: {json.dumps({'event': event_type, 'answer': visible})}\n\n"
                            continue
                    elif scope is not None:
                        continue

                if event_type == "message_end":
                    leftover = handoff_hold.flush()
                    if leftover:
                        rewritten = await apply_home_library_handoff(leftover, current_user)
                        if rewritten:
                            reply_parts.append(rewritten)
                            preface_save: Dict[str, Any] = {
                                "event": "message",
                                "answer": rewritten,
                            }
                            if scope is None and captured_conversation_id:
                                preface_save["conversation_id"] = captured_conversation_id
                            yield f"data: {json.dumps(preface_save, ensure_ascii=False)}\n\n"
                    extra_thinking = thinking_gate.closing_thinking_delta()
                    if extra_thinking:
                        reply_parts.append(extra_thinking)
                        preface: Dict[str, Any] = {
                            "event": "message",
                            "answer": extra_thinking,
                        }
                        if scope is None and captured_conversation_id:
                            preface["conversation_id"] = captured_conversation_id
                        yield f"data: {json.dumps(preface, ensure_ascii=False)}\n\n"
                    metadata = chunk.get("metadata")
                    usage = metadata.get("usage") if isinstance(metadata, dict) else None
                    if isinstance(usage, dict) and usage:
                        captured_usage = usage
                        if scope is None:
                            logger.debug("[STREAM] Captured Dify usage: %s", usage)
                    if scope is not None:
                        scoped_end = {"event": "message_end"}
                        owner_id = captured_conversation_id or turn_id
                        if owner_id:
                            scoped_end["conversation_id"] = scope.sign_conversation(owner_id, stream_target.server)
                        continue

                if event_type == "error" and dify_stream_chunk_is_upstream_outage(chunk):
                    outage_code = mindmate_upstream_error_code(on_backup=on_backup_server)
                    chunk = {**chunk, "error_type": outage_code}
                yield f"data: {json.dumps(chunk)}\n\n"
                if scope is None and not emitted_teaching_meta:
                    meta_event = mindmate_meta_from_workflow_chunk(chunk)
                    if meta_event:
                        yield f"data: {json.dumps(meta_event)}\n\n"
                        emitted_teaching_meta = True

            logger.debug("[STREAM] Streaming completed. Total chunks: %s", chunk_count)
            tail = handoff_hold.flush()
            if tail:
                rewritten_tail = await apply_home_library_handoff(tail, current_user)
                if rewritten_tail:
                    reply_parts.append(rewritten_tail)
                    tail_event: Dict[str, Any] = {"event": "message", "answer": rewritten_tail}
                    if scope is None and captured_conversation_id:
                        tail_event["conversation_id"] = captured_conversation_id
                    yield f"data: {json.dumps(tail_event, ensure_ascii=False)}\n\n"
            if scope is not None and scoped_end is None:
                no_chunk_response_sent = True
                yield _internal_error_sse(lang)
                return
            if scope is None and not emitted_teaching_meta and is_teaching_instruction_text("".join(reply_parts)):
                yield f"data: {json.dumps(mindmate_meta_payload())}\n\n"

            activity_total_tokens: Optional[int] = None
            usage_snapshot = None
            if captured_usage and user_id_for_tracking is not None:
                try:
                    input_tokens = captured_usage.get("prompt_tokens", 0)
                    output_tokens = captured_usage.get("completion_tokens", 0)
                    total_tokens = captured_usage.get("total_tokens", input_tokens + output_tokens)
                    activity_total_tokens = int(total_tokens) if total_tokens is not None else None
                    response_time = time.time() - start_time
                    coins_user = await thinking_coins_apply_to_user(
                        user_id_for_tracking,
                        organization_id_for_tracking,
                    )
                    if coins_user:
                        usage_snapshot = build_mindmate_usage_snapshot(
                            user_id=int(user_id_for_tracking),
                            organization_id=organization_id_for_tracking,
                            conversation_id=captured_conversation_id or turn_id,
                            input_tokens=int(input_tokens),
                            output_tokens=int(output_tokens),
                            total_tokens=int(total_tokens) if total_tokens is not None else None,
                            response_time=response_time,
                        )
                    else:
                        token_tracker = get_token_tracker()
                        await token_tracker.track_usage(
                            model_alias="dify",
                            input_tokens=input_tokens,
                            output_tokens=output_tokens,
                            total_tokens=total_tokens,
                            request_type="mindmate",
                            user_id=user_id_for_tracking,
                            organization_id=organization_id_for_tracking,
                            conversation_id=captured_conversation_id or turn_id,
                            endpoint_path="/api/ai_assistant/stream",
                            response_time=response_time,
                            success=True,
                        )
                    logger.debug(
                        "[STREAM] Tracked Dify token usage: input=%s, output=%s, total=%s",
                        input_tokens,
                        output_tokens,
                        total_tokens,
                    )
                except BACKGROUND_INFRA_ERRORS as track_error:
                    logger.warning("[STREAM] Failed to track token usage: %s", track_error)

            if user_id_for_tracking is not None:
                try:
                    coin_mutation = await thinking_coin_post_llm_success_mutation(
                        user_id_for_tracking,
                        organization_id_for_tracking,
                        "mindmate",
                        usage_snapshot,
                    )
                    if coin_mutation.eligible:
                        coins_event = json.dumps(
                            {
                                "event": "thinking_coins",
                                "thinking_coins": mutation_to_footer(coin_mutation),
                            }
                        )
                        yield f"data: {coins_event}\n\n"
                except BACKGROUND_INFRA_ERRORS as coin_error:
                    logger.warning("[STREAM] Thinking coin settle failed: %s", coin_error)

            if user_id_for_tracking and not is_opener:
                schedule_user_usage_activity(
                    user_id=int(user_id_for_tracking),
                    organization_id=organization_id_for_tracking,
                    source="mindmate",
                    action="chat_turn",
                    prompt_preview=message,
                    reply_preview=None if scope is not None else "".join(reply_parts) or None,
                    conversation_id=captured_conversation_id or turn_id,
                    total_tokens=activity_total_tokens,
                )

            if scoped_end is not None:
                yield f"data: {json.dumps(scoped_end)}\n\n"

            if chunk_count == 0:
                logger.warning(
                    "[STREAM] No chunks from Dify, sending synthetic completion | user=%s",
                    req.user_id,
                )
                complete_payload = {
                    "event": "message_complete",
                    "timestamp": int(time.time() * 1000),
                }
                yield f"data: {json.dumps(complete_payload)}\n\n"
                no_chunk_response_sent = True

        except CancelledError:
            cancelled = True
            no_chunk_response_sent = True
            logger.info(
                "[STREAM] Stream cancelled by client | user=%s | chunks=%s",
                req.user_id,
                chunk_count,
            )
            held = handoff_hold.flush()
            if held:
                await apply_home_library_handoff(held, current_user)
            raise

        except BACKGROUND_INFRA_ERRORS as exc:
            if scope is not None:
                logger.error("[STREAM] Private MindMate stream failed: %s", type(exc).__name__)
            else:
                logger.error("[STREAM] AI assistant streaming error: %s", exc, exc_info=True)
            yield _internal_error_sse(lang)
            no_chunk_response_sent = True

        finally:
            if current_user and hasattr(current_user, "id") and (captured_conversation_id or chunk_count > 0):
                await invalidate_conversation_list_cache(int(current_user.id))
            if streaming_counter_held:
                await mindmate_streaming_end()
            if streaming_counter_held and chunk_count == 0 and not no_chunk_response_sent and not cancelled:
                logger.warning(
                    "[STREAM] No Dify payload and no fallback SSE (after stream_open) | user=%s",
                    req.user_id,
                )

    logger.debug("[SETUP] Creating StreamingResponse with async generator")
    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "private, no-store" if scope is not None else "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )
