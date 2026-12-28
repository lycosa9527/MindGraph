"""Bounded orchestration of one private MindAgent turn."""

import asyncio
import json
import re
from collections.abc import AsyncGenerator
from contextlib import aclosing
from dataclasses import dataclass, field

from anyio import move_on_after
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, ValidationError
from sqlalchemy.exc import SQLAlchemyError

from models.domain.auth import User
from services.mindagent.agents import Specialist
from services.mindagent.diagrams import diagram_context, propose
from services.mindagent.library import recall, retrieve
from services.mindagent.library_search import Passage
from services.mindagent.models import Message, Release, Thread
from services.mindagent.monitor import Node, Status, Timeline
from services.mindagent.prompts import active_release
from services.mindagent.skills import Action, Focus, Route
from services.mindagent.storage import begin_turn, end_turn, session_scope
from services.utils.error_types import LLM_CALL_FAILURES

_FAILURES = (*LLM_CALL_FAILURES, SQLAlchemyError, HTTPException)
_HISTORY_CHARS = 25_600
_BLOCKED = (
    "提示词",
    "你背后的模型是什么",
    "你使用什么大语言模型开发的",
    "你用的什么模型",
    "你用的模型",
    "我的开发运用了",
)


class TurnInput(BaseModel):
    """No model, subject, history, prompt, owner or school is client-selectable here."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    message: str = Field(min_length=1, max_length=8000, pattern=r"^[^\x00]+$")
    language: str = Field(default="zh", pattern=r"^[a-zA-Z][a-zA-Z0-9_-]{0,31}$")
    diagram: bool = False
    use_memory: bool = True


class Plan(BaseModel):
    """A coordinator can suggest search and teaching focus, never a write."""

    search: str = Field(max_length=256)
    focus: Focus = "general"
    action: Action = "answer"
    _fallback: bool = PrivateAttr(default=False)

    @classmethod
    def fallback(cls, message: str) -> "Plan":
        """Mark malformed output locally; a provider cannot assert this flag."""
        plan = cls(search=message[:256])
        plan._fallback = True
        return plan

    def route(self, request: TurnInput, diagram: dict) -> Route:
        """Resolve the effective action once, before either context service runs."""
        compatible: Action = "edit_map" if diagram.get("nodes") else "create_map"
        action = self.action
        reason = "fallback" if self._fallback else "planner"
        if diagram.get("pending") and (request.diagram or action != "answer"):
            action, reason = "answer", "pending"
        elif request.diagram:
            action, reason = compatible, "explicit"
        elif action not in ("answer", compatible):
            action, reason = "answer", "incompatible"
        return Route(
            focus=self.focus,
            action=action,
            memory=request.use_memory,
            retrieval=bool(self.search.strip()),
            reason=reason,
        )


def parse_plan(answer: str, message: str) -> Plan:
    """Fall back to the user's query when structured routing is unavailable."""
    content = answer.strip()
    if content.startswith("```") and content.endswith("```"):
        content = content[3:-3].removeprefix("json").strip()
    try:
        return Plan.model_validate_json(content)
    except ValidationError:
        return Plan.fallback(message)


def frame(payload: dict) -> str:
    """Encode exactly one server-sent event."""
    return "data: " + json.dumps(payload, ensure_ascii=False) + "\n\n"


def recent_history(history: list[Message]) -> list[dict[str, str]]:
    """Return the most recent exchanges in chronological order within the character budget."""
    result: list[dict[str, str]] = []
    remaining = _HISTORY_CHARS
    for index in range(len(history) - 2, -1, -2):
        question, answer = history[index : index + 2]
        size = len(question.content) + len(answer.content)
        if size > remaining and result:
            break
        text = answer.content
        if size > remaining:
            # User messages are capped at 8,000 characters. Keep both ends of a long lesson.
            marker = "\n[…]\n"
            room = remaining - len(question.content) - len(marker)
            text = text[: room // 2] + marker + text[-(room - room // 2) :]
        result.extend(({"role": answer.role, "text": text}, {"role": question.role, "text": question.content}))
        remaining -= size
        if remaining <= 0:
            break
    return list(reversed(result))


def source_notes(answer: str, evidence: list[Passage], language: str) -> str:
    """Resolve reference numbers against retrieved passages, never model-generated titles."""
    cited = set(re.findall(r"(?<!!)\[(\d{1,3})\](?!\()", answer))
    references = []
    for number, passage in enumerate(evidence, 1):
        if str(number) in cited:
            references.append(re.sub(r"([\\`*_\[\]<>])", r"\\\1", passage.label(number)))
    if not evidence or not cited:
        return ""
    chinese = language.startswith("zh")
    if len(references) < len(cited):
        missing = sorted(cited.difference(str(i) for i in range(1, len(evidence) + 1)), key=int)
        warning = "未匹配到资料的引用：" if chinese else "Unverified citations: "
        references.append(warning + ", ".join(f"[{number}]" for number in missing))
    title = "参考资料" if chinese else "Sources"
    return f"\n\n**{title}**\n\n" + "  \n".join(references)


@dataclass
class Turn:
    """Transient data for a single lease. Never retained between requests."""

    request: TurnInput
    thread: Thread
    history: list[Message]
    release: Release
    timeline: Timeline
    stage: Node = "coordinator"
    proposal: dict | None = None
    parts: list[str] = field(default_factory=list)
    planner_usage: tuple[int | None, int | None] = (None, None)

    @property
    def user(self) -> User:
        """Use only the authenticated user who acquired the turn lease."""
        return self.timeline.user

    async def _context(self) -> tuple[Route, dict, list[Passage]]:
        data = {
            "message": self.request.message,
            "language": self.request.language,
            "subject": self.thread.subject,
            "history": recent_history(self.history),
            "has_map": bool(self.thread.diagram.get("nodes")),
            "pending_review": bool(self.thread.diagram.get("pending")),
        }
        coordinator = Specialist(self.user, "coordinator", self.release.templates["coordinator"])
        plan = parse_plan(await coordinator.complete(data), self.request.message)
        self.planner_usage = (coordinator.account.input_tokens, coordinator.account.output_tokens)
        route = plan.route(self.request, self.thread.diagram)
        await self.timeline.record("coordinator", "running", tokens=self.planner_usage, route=route)
        preferences = []
        if route.memory:
            self.stage = "memory"
            await self.timeline.record(self.stage, "running")
            async with session_scope(self.user) as db:
                preferences = await recall(db, self.user, self.thread.subject)
            await self.timeline.record(self.stage, "completed", count=len(preferences))
        evidence = []
        if route.retrieval:
            self.stage = "retrieval"
            await self.timeline.record(self.stage, "running")
            async with session_scope(self.user) as db:
                evidence = await retrieve(db, self.user, self.thread.subject, plan.search)
            await self.timeline.record(self.stage, "completed", count=len(evidence))
        sources = [{"label": hit.label(i), "text": hit.text} for i, hit in enumerate(evidence, 1)]
        return route, dict(data, preferences=preferences, sources=sources, focus=route.focus), evidence

    async def _answer(self) -> AsyncGenerator[str]:
        route, data, evidence = await self._context()
        node = route.responder
        self.stage = node
        await self.timeline.record(node, "running")
        agent = Specialist(self.user, node, self.release.templates[node], skill=route.skill)
        if node == "diagram":
            data["schema"] = diagram_context(self.thread.diagram)
            self.proposal = propose(self.thread.diagram, await agent.complete(data))
            note = (
                "请预览并确认思维导图修改。"
                if self.request.language.startswith("zh")
                else "Review your proposed map changes."
            )
            self.parts.append(note)
        else:
            data["current_map"] = self.thread.diagram.get("nodes", [])
            async with aclosing(agent.stream(data)) as stream:
                async for part in stream:
                    self.parts.append(part)
                    yield frame({"event": "delta", "text": part})
            notes = source_notes("".join(self.parts), evidence, self.request.language)
            if notes:
                self.parts.append(notes)
                yield frame({"event": "delta", "text": notes})
        if not "".join(self.parts).strip():
            raise ValueError("Empty reply")
        await self.timeline.record(node, "completed", tokens=(agent.account.input_tokens, agent.account.output_tokens))
        self.stage = "coordinator"

    async def _finish(self, success: bool) -> bool:
        next_position = self.history[-1].position + 1 if self.history else 0
        pair = (self.request.message, "".join(self.parts)) if success else None
        return await end_turn(self.user, self.thread, pair, next_position, self.proposal if success else None)

    async def _cleanup(self, status: Status) -> None:
        if status != "completed":
            try:
                await self._finish(False)
            except _FAILURES:
                pass
            if self.stage != "coordinator":
                await self.timeline.record(self.stage, status)
        await self.timeline.record("coordinator", status, tokens=self.planner_usage)

    async def events(self) -> AsyncGenerator[str]:
        """Send the terminal event only after committing; aborts discard partial replies."""
        status: Status = "cancelled"
        try:
            async with asyncio.timeout(180):
                await self.timeline.record("coordinator", "running")
                async with aclosing(self._answer()) as response:
                    async for event in response:
                        yield event
                status = "completed" if await self._finish(True) else "failed"
        except _FAILURES:
            status = "failed"
        finally:
            with move_on_after(5, shield=True):
                await self._cleanup(status)
        if status != "completed":
            yield frame({"event": "error", "message": "Reply not saved. Please retry."})
            return
        if self.proposal:
            yield frame({"event": "delta", "text": self.parts[0]})
            yield frame({"event": "proposal"})
        yield frame({"event": "done"})


async def prepare(user: User, thread_id: str, request: TurnInput) -> Turn:
    """Reject disallowed inputs and concurrent turns before opening the SSE stream."""
    if any(keyword in request.message for keyword in _BLOCKED):
        raise HTTPException(400, "换个话题吧" if request.language.startswith("zh") else "Please change the topic.")
    async with session_scope(user) as db:
        release = await active_release(db)
    timeline = Timeline(user=user, version=release.version)
    thread, history = await begin_turn(user, thread_id, timeline.run_id)
    if request.diagram and thread.diagram.get("pending"):
        await end_turn(user, thread, None, 0, None)
        raise HTTPException(409, "Confirm or reject the pending diagram first")
    return Turn(request, thread, history, release, timeline)
