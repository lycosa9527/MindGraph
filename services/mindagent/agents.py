"""Short-lived AgentScope specialists using the platform's metered model client."""

import json
from collections.abc import AsyncGenerator
from contextlib import aclosing
from typing import Any, Literal, Type

from agentscope.agent import Agent, InjectionConfig, ReActConfig
from agentscope.credential import CredentialBase
from agentscope.event import TextBlockDeltaEvent
from agentscope.formatter import OpenAIChatFormatter
from agentscope.message import Msg, UserMsg
from agentscope.model import ChatModelBase, ChatResponse
from agentscope.tool import ToolChoice

from clients.llm.structured_output import JSON_OBJECT_RESPONSE_FORMAT
from models.domain.auth import User
from services.llm import llm_service
from services.llm.manual_usage import usage_token_fields
from services.mindagent.prompts import AgentName, instructions
from services.mindagent.skills import Skill

MODEL = "qwen"


class Account(CredentialBase):
    """Attribution only. The platform retains provider keys and quota checks."""

    type: Literal["mindagent"] = "mindagent"
    user_id: int
    organization_id: int | None
    input_tokens: int | None = None
    output_tokens: int | None = None

    @classmethod
    def get_chat_model_class(cls) -> Type[ChatModelBase]:
        """Resolve the text-only model for these agents."""
        return TeachingModel


class TeachingModel(ChatModelBase):
    """Forward only answer deltas. Do not expose model reasoning or raw events."""

    def __init__(self, account: Account, node: AgentName) -> None:
        super().__init__(
            credential=account,
            model=MODEL,
            parameters=self.Parameters(),
            stream=True,
            max_retries=0,
            context_size=64000,
        )
        self.account = account
        self.node = node
        self.formatter = OpenAIChatFormatter(input_types=["text/plain"])

    async def _call_api(
        self,
        model_name: str,
        messages: list[Msg],
        tools: list[dict] | None = None,
        tool_choice: ToolChoice | None = None,
        **kwargs: Any,
    ) -> AsyncGenerator[ChatResponse]:
        """Format messages without passing any tool authority to the provider."""
        if tools or tool_choice:
            raise ValueError("MindAgent specialists cannot execute model-supplied tools")
        rows = await self.formatter.format(messages)
        for row in rows:
            content = row.get("content")
            if isinstance(content, list):
                row["content"] = "".join(part["text"] for part in content if part["type"] == "text")
        return self._deltas(model_name, rows)

    async def _deltas(self, model: str, rows: list[dict]) -> AsyncGenerator[ChatResponse]:
        stream = llm_service.chat_stream(
            model=model,
            messages=rows,
            temperature=0.25,
            max_tokens=200 if self.node == "coordinator" else 4096,
            enable_thinking=False,
            use_knowledge_base=False,
            yield_structured=True,
            user_id=self.account.user_id,
            organization_id=self.account.organization_id,
            request_type="mindagent_" + self.node,
            endpoint_path="/api/mindagent",
            response_format=JSON_OBJECT_RESPONSE_FORMAT if self.node == "diagram" else None,
        )
        async with aclosing(stream):
            async for item in stream:
                if isinstance(item, dict) and item.get("type") == "usage":
                    usage = item.get("usage")
                    if isinstance(usage, dict):
                        self.account.input_tokens, self.account.output_tokens, _ = usage_token_fields(usage)
                    continue
                text = item if isinstance(item, str) else item.get("content") if item.get("type") == "token" else None
                if text:
                    chunk = ChatResponse(content=[], is_last=False)
                    chunk.append_text(block_id="answer", text=text)
                    yield chunk
        yield ChatResponse(content=[], is_last=True)


class Specialist:
    """Single-turn agent with explicit, bounded context and no persistent workspace."""

    def __init__(self, user: User, node: AgentName, template: str, *, skill: Skill | None = None) -> None:
        self.account = Account(user_id=user.id, organization_id=user.organization_id)
        if skill:
            template = f"{template}\nTask guidance ({skill.en}): {skill.guidance}"
        self.agent = Agent(
            name=node,
            system_prompt=instructions(node, template),
            model=TeachingModel(self.account, node),
            react_config=ReActConfig(max_iters=1, interruption_raise_cancelled_error=True),
            injection_config=InjectionConfig(inject_runtime_state=False),
        )

    async def stream(self, data: dict) -> AsyncGenerator[str]:
        """Expose a pure text stream, closing AgentScope when the caller disconnects."""
        message = UserMsg(name="Teacher", content=json.dumps(data, ensure_ascii=False))
        async with aclosing(self.agent.reply_stream(message)) as events:
            async for event in events:
                if isinstance(event, TextBlockDeltaEvent):
                    yield event.delta

    async def complete(self, data: dict) -> str:
        """Collect a private intermediate result or an isolated test response."""
        text = "".join([part async for part in self.stream(data)]).strip()
        if not text:
            raise ValueError("Empty model response")
        return text
