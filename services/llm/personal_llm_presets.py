"""OpenAI-compatible presets for a member's own model channel."""

from __future__ import annotations

PERSONAL_LLM_PROVIDERS = frozenset(
    {
        "custom",
        "dashscope",
        "volcengine",
        "zhipu",
        "kimi",
        "deepseek",
        "minimax",
        "hunyuan",
        "qianfan",
        "siliconflow",
        "stepfun",
        "spark",
        "baichuan",
    }
)

# Docs currently describe only Chat Completions for these platforms.
PERSONAL_LLM_CHAT_ONLY = frozenset({"baichuan", "siliconflow"})

# Official Chat Completions roots. Members can replace the URL.
# 01.AI closed its public API on 2026-09-03, so Yi is not a preset.
PERSONAL_LLM_DEFAULT_URLS = {
    "custom": "https://api.openai.com/v1",
    "dashscope": "https://dashscope.aliyuncs.com/compatible-mode/v1",
    "volcengine": "https://ark.cn-beijing.volces.com/api/v3",
    "zhipu": "https://open.bigmodel.cn/api/paas/v4",
    "kimi": "https://api.moonshot.cn/v1",
    "deepseek": "https://api.deepseek.com",
    "minimax": "https://api.minimaxi.com/v1",
    "hunyuan": "https://tokenhub.tencentmaas.com/v1",
    "qianfan": "https://qianfan.baidubce.com/v2",
    "siliconflow": "https://api.siliconflow.cn/v1",
    "stepfun": "https://api.stepfun.com/v1",
    "spark": "https://tokens.xf-yun.com/v1",
    "baichuan": "https://api.baichuan-ai.com/v1",
}

# Roots that differ from the Chat Completions host for the same platform.
PERSONAL_LLM_PROTOCOL_URLS: dict[str, dict[str, str]] = {
    "custom": {
        "anthropic_messages": "https://api.anthropic.com",
        "gemini": "https://generativelanguage.googleapis.com/v1beta",
    },
    "zhipu": {
        "openai_responses": "https://open.bigmodel.cn/api/v1",
    },
}


def personal_llm_default_url(provider_id: str, api_type: str) -> str:
    """Official root for this provider and wire, or empty when there is none."""
    specific = PERSONAL_LLM_PROTOCOL_URLS.get(provider_id, {}).get(api_type, "")
    if specific:
        return specific
    return PERSONAL_LLM_DEFAULT_URLS.get(provider_id, "")


def align_personal_llm_url(provider_id: str, base_url: str, api_type: str) -> str:
    """Use the protocol's official root when the draft still has another official root."""
    target = personal_llm_default_url(provider_id, api_type)
    root = (base_url or "").strip()
    if not root:
        return target
    known = {PERSONAL_LLM_DEFAULT_URLS.get(provider_id, "")}
    known.update(PERSONAL_LLM_PROTOCOL_URLS.get(provider_id, {}).values())
    if root.rstrip("/") in {item.rstrip("/") for item in known if item} and target:
        return target
    return root


def personal_llm_catalog_url(provider_id: str, base_url: str, api_type: str) -> str:
    """Model lists stay on the Chat Completions host when a protocol uses another host."""
    root = (base_url or "").strip()
    chat = PERSONAL_LLM_DEFAULT_URLS.get(provider_id, "")
    protocol = personal_llm_default_url(provider_id, api_type)
    if chat and protocol and root.rstrip("/") == protocol.rstrip("/") and protocol.rstrip("/") != chat.rstrip("/"):
        return chat
    return root or protocol or chat
