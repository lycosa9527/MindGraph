"""Bind a workspace teaching consultation to the authenticated school's MindMate stream."""

import asyncio
import hashlib
import json
from collections.abc import AsyncGenerator
from contextlib import aclosing

from fastapi import Depends, HTTPException, Request
from fastapi.responses import StreamingResponse

from models import AIAssistantRequest
from models.domain.auth import User
from routers.api.sse_streaming import mindmate_stream_response
from services.dify.org_dify_inputs import DIAGRAM_INPUT_KEY
from services.features.interactive_page_mindmate import AskMindMate, ConsultationFailure
from services.mindmate.scoped_chat import ScopedChat
from utils.auth import get_current_user
from utils.dify_mindmate_user_id import mindmate_dify_user_prefix

_MAX_ADVICE = 12_000


async def _visible_advice(response: StreamingResponse) -> str:
    """Read the private stream's complete SSE frames, never forwarding node data or continuations."""
    stream = response.body_iterator
    if not isinstance(stream, AsyncGenerator):
        raise ConsultationFailure
    answer = ""
    complete = False
    async with aclosing(stream):
        async for frame in stream:
            if not isinstance(frame, str) or not frame.startswith("data: "):
                continue
            payload = json.loads(frame[6:])
            event = payload.get("event")
            if event == "error":
                code = payload.get("error_type")
                if code in ("thinking_coin_insufficient", "daily_token_cap"):
                    raise ConsultationFailure(code)
                raise ConsultationFailure
            if event == "message_end":
                complete = True
            if event in ("message", "message_replace"):
                text = payload.get("answer")
                if isinstance(text, str):
                    if event == "message_replace":
                        answer = ""
                    answer += text[: _MAX_ADVICE - len(answer)]
    if not complete or not answer.strip():
        raise ConsultationFailure
    return answer.strip()


async def page_mindmate(request: Request, current_user: User = Depends(get_current_user)) -> AskMindMate:
    """Use a fresh, private conversation and existing Dify routing, language and budget checks."""

    async def ask(message: str, diagram: str, language: str) -> str:
        identity = f"{current_user.organization_id}:{current_user.id}"
        digest = hashlib.sha256(identity.encode()).hexdigest()[:48]
        try:
            scope = ScopedChat(f"{mindmate_dify_user_prefix()}_studio_{digest}")
            turn = AIAssistantRequest(
                message=message,
                user_id=scope.dify_user_id,
                conversation_id=None,
                server=None,
                dify_user=None,
                files=None,
                workflow_id=None,
                trace_id=None,
                inputs={DIAGRAM_INPUT_KEY: diagram} if diagram else {},
                language=language,
                auto_generate_name=False,
            )
            async with asyncio.timeout(90):
                response = await mindmate_stream_response(turn, request, current_user, x_language=language, scope=scope)
                return await _visible_advice(response)
        except (HTTPException, RuntimeError, ValueError, OSError) as exc:
            raise ConsultationFailure from exc

    return ask
