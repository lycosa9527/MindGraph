"""AgentScope model for the teaching workspace, routed and metered by MindGraph."""

from typing import Any, Literal, Type

from agentscope.credential import CredentialBase
from agentscope.formatter import OpenAIChatFormatter
from agentscope.message import Msg, TextBlock, ToolCallBlock
from agentscope.model import ChatModelBase, ChatResponse
from agentscope.tool import ToolChoice

from services.kitty.agent_loop.messages import extract_assistant_text, extract_tool_calls
from services.llm import llm_service
from services.llm.manual_usage import usage_token_fields

PAGE_REQUEST_TYPE = "interactive_page_html"
MAX_PAGE_ROUNDS = 24


class PageCredential(CredentialBase):
    """One authenticated request. Provider credentials never enter the agent."""

    type: Literal["mindgraph_page"] = "mindgraph_page"
    user_id: int
    organization_id: int | None
    endpoint_path: str
    tokens: int = 0

    @classmethod
    def get_chat_model_class(cls) -> Type[ChatModelBase]:
        """Select the internal provider for this credential."""
        return MindGraphChatModel


class MindGraphChatModel(ChatModelBase):
    """Translate AgentScope's text and tool blocks to the existing chat service."""

    def __init__(self, model: str, credential: PageCredential) -> None:
        super().__init__(
            credential=credential,
            model=model,
            parameters=self.Parameters(),
            stream=False,
            max_retries=0,
            context_size=256_000,
        )
        self.account = credential
        self.formatter = OpenAIChatFormatter(input_types=["text/plain"])
        self.calls = 0

    async def _call_api(
        self,
        model_name: str,
        messages: list[Msg],
        tools: list[dict] | None = None,
        tool_choice: ToolChoice | None = None,
        **kwargs: Any,
    ) -> ChatResponse:
        """Keep tool IDs intact and send plain strings to text-only canvas providers."""
        # AgentScope may request a final summary after max_iters. It cannot produce a page.
        if self.calls >= MAX_PAGE_ROUNDS:
            raise RuntimeError("Interactive page model budget exhausted")
        self.calls += 1
        rows = await self.formatter.format(messages)
        for row in rows:
            content = row.get("content")
            if isinstance(content, list):
                row["content"] = "".join(part["text"] for part in content if part["type"] == "text")
        result = await llm_service.chat_raw(
            messages=rows,
            model=model_name,
            temperature=0.4,
            max_tokens=16_000,
            tools=tools,
            tool_choice=tool_choice.mode if tool_choice else "auto",
            enable_thinking=False,
            use_knowledge_base=False,
            user_id=self.account.user_id,
            organization_id=self.account.organization_id,
            request_type=PAGE_REQUEST_TYPE,
            endpoint_path=self.account.endpoint_path,
        )
        usage = result.get("usage") if isinstance(result, dict) else None
        self.account.tokens += usage_token_fields(usage if isinstance(usage, dict) else None)[2]
        calls = extract_tool_calls(result)
        if calls:
            return ChatResponse(
                content=[
                    ToolCallBlock(id=call["id"], name=call["name"], input=call["arguments"] or "{}") for call in calls
                ],
                is_last=True,
            )
        return ChatResponse(content=[TextBlock(text=extract_assistant_text(result))], is_last=True)
