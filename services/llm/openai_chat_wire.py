"""Official Chat Completions fields shared by school and member channels."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

_OPENAI_EXTRAS = ("tools", "tool_choice", "parallel_tool_calls")


def take_openai_extras(kwargs: Dict[str, Any]) -> Dict[str, Any]:
    """Keep official Chat Completions fields. Drop vendor-only extras."""
    extra: Dict[str, Any] = {}
    for key in _OPENAI_EXTRAS:
        if key in kwargs and kwargs[key] is not None:
            extra[key] = kwargs.pop(key)
    return extra


def assistant_text(message: Any) -> str:
    """Return assistant text. Tool-call turns often send ``content: null``."""
    if message is None:
        return ""
    raw = message.get("content") if isinstance(message, dict) else getattr(message, "content", None)
    return raw if isinstance(raw, str) else ""


def chat_raw_result(message: Any, usage: Any) -> Dict[str, Any]:
    """Shape a provider message as ``chat_raw`` already returns it."""
    result: Dict[str, Any] = {
        "content": assistant_text(message),
        "usage": usage if isinstance(usage, dict) else {},
    }
    tool_calls = dump_tool_calls(message)
    if tool_calls:
        result["tool_calls"] = tool_calls
    return result


def dump_tool_calls(message: Any) -> Optional[List[Dict[str, Any]]]:
    """Normalize SDK tool calls to the dict shape Kitty already reads."""
    raw = getattr(message, "tool_calls", None)
    if isinstance(message, dict):
        raw = message.get("tool_calls")
    if not raw:
        return None
    dumped: List[Dict[str, Any]] = []
    for call in raw:
        if isinstance(call, dict):
            dumped.append(call)
            continue
        function = getattr(call, "function", None)
        dumped.append(
            {
                "id": getattr(call, "id", None),
                "type": getattr(call, "type", None) or "function",
                "function": {
                    "name": getattr(function, "name", None),
                    "arguments": getattr(function, "arguments", None) or "{}",
                },
            }
        )
    return dumped or None
