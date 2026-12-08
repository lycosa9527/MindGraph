"""Member model channel wins over the school channel and never leaks the key."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from models.domain.auth import User
from services.llm.channel_media import channel_vision_text, speech_voice
from services.llm.openai_chat_wire import dump_tool_calls
from services.llm.org_custom_anthropic import split_anthropic_messages
from services.llm.org_custom_client import resolve_chat_routing, resolve_effective_custom_llm
from services.llm.org_custom_config import org_custom_llm_cache_stamp
from services.llm.org_custom_llm_constants import API_TYPE_OPENAI_CHAT, OrgCustomLlmConfig
from services.llm.personal_llm_config import (
    apply_personal_llm,
    clear_personal_llm,
    pause_personal_llm,
    public_personal_llm,
    session_fields_from_view,
    view_from_user,
)
from services.llm.personal_llm_secret import (
    PERSONAL_LLM_KEY_PLACEHOLDER,
    read_personal_llm_api_key,
    seal_personal_llm_api_key,
)
from services.llm.personal_llm_models import catalog_model_ids
from services.llm.vision_content import gemini_parts, openai_vision_messages, responses_content
from services.redis.cache.redis_user_cache import UserCache
from utils.db.rls_context import RlsContext, reset_rls_context, set_rls_context
from utils.db.rls_types import MODE_AUTHENTICATED


@pytest.fixture(autouse=True)
def _personal_llm_jwt_secret():
    """Sealing must not depend on a live Redis JWT secret."""
    with (
        patch(
            "services.llm.personal_llm_secret.get_jwt_secret",
            return_value="unit-test-jwt-secret",
        ),
        patch(
            "services.llm.personal_llm_secret.get_jwt_secret_previous",
            return_value=None,
        ),
    ):
        yield


def _config(model: str, key: str = "sk-test") -> OrgCustomLlmConfig:
    return OrgCustomLlmConfig(
        api_type=API_TYPE_OPENAI_CHAT,
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        api_key=key,
        model=model,
    )


def test_apply_personal_llm_fills_dashscope_url_and_masks_key() -> None:
    """A token-plan preset can omit the URL. The settings payload never returns the raw key."""
    user = User()
    user.id = 4
    error = apply_personal_llm(
        user,
        provider="dashscope",
        base_url="",
        api_key="sk-member-secret",
        model="qwen-plus",
    )
    assert error is None
    assert user.personal_llm_base_url == "https://dashscope.aliyuncs.com/compatible-mode/v1"
    payload = public_personal_llm(user)
    assert payload["enabled"] is True
    assert payload["model"] == "qwen-plus"
    assert payload["provider"] == "dashscope"
    assert "sk-member-secret" not in str(payload.values())
    assert payload["api_key_masked"] == PERSONAL_LLM_KEY_PLACEHOLDER
    assert user.personal_llm_api_key != "sk-member-secret"
    assert read_personal_llm_api_key(user.personal_llm_api_key) == "sk-member-secret"
    view = view_from_user(user)
    assert view is not None
    assert view.config.api_key == "sk-member-secret"
    fields = session_fields_from_view(view)
    assert fields["personal_llm_api_type"] == "openai_chat"
    assert fields["personal_llm_provider"] == "dashscope"


def test_saved_key_is_salted_and_not_shown() -> None:
    """Each save uses a new salt. Settings never returns key characters."""
    raw = "abcdSECRET1234wxyz"
    first = seal_personal_llm_api_key(raw)
    second = seal_personal_llm_api_key(raw)
    assert first != second
    assert read_personal_llm_api_key(first) == raw
    assert read_personal_llm_api_key(second) == raw
    user = User()
    user.id = 4
    user.personal_llm_provider = "zhipu"
    user.personal_llm_base_url = "https://open.bigmodel.cn/api/paas/v4"
    user.personal_llm_model = "glm-5.4"
    user.personal_llm_api_type = "openai_chat"
    user.personal_llm_api_key = raw
    legacy = view_from_user(user)
    assert legacy is not None
    assert legacy.config.api_key == raw
    shown = public_personal_llm(user)
    assert shown["api_key_masked"] == PERSONAL_LLM_KEY_PLACEHOLDER
    assert "abcd" not in str(shown.values())
    assert "wxyz" not in str(shown.values())
    error = apply_personal_llm(
        user,
        provider="zhipu",
        base_url="https://open.bigmodel.cn/api/paas/v4",
        api_key="",
        model="glm-5.4",
    )
    assert error is None
    assert str(user.personal_llm_api_key).startswith("mgllm1.")
    assert read_personal_llm_api_key(user.personal_llm_api_key) == raw


def test_sealed_key_opens_with_the_previous_jwt_secret() -> None:
    """One JWT rotation still unlocks a key saved under the previous secret."""
    with patch(
        "services.llm.personal_llm_secret.get_jwt_secret",
        return_value="old-jwt-secret",
    ):
        blob = seal_personal_llm_api_key("sk-rotated")
    with (
        patch(
            "services.llm.personal_llm_secret.get_jwt_secret",
            return_value="new-jwt-secret",
        ),
        patch(
            "services.llm.personal_llm_secret.get_jwt_secret_previous",
            return_value="old-jwt-secret",
        ),
    ):
        assert read_personal_llm_api_key(blob) == "sk-rotated"


def test_pause_keeps_the_saved_channel_off_the_request_path() -> None:
    """Switching to MindGraph's models keeps the URL, key, and model for later."""
    user = User()
    user.id = 4
    error = apply_personal_llm(
        user,
        provider="dashscope",
        base_url="",
        api_key="sk-member-secret",
        model="qwen-plus",
    )
    assert error is None
    pause_personal_llm(user)
    assert read_personal_llm_api_key(user.personal_llm_api_key) == "sk-member-secret"
    assert "sk-member-secret" not in str(user.personal_llm_api_key)
    assert user.personal_llm_model == "qwen-plus"
    assert view_from_user(user) is None
    payload = public_personal_llm(user)
    assert payload["enabled"] is False
    assert payload["provider"] == "dashscope"
    assert payload["model"] == "qwen-plus"
    assert payload["api_key_masked"] == PERSONAL_LLM_KEY_PLACEHOLDER
    assert "sk-member-secret" not in str(payload.values())
    again = apply_personal_llm(
        user,
        provider="dashscope",
        base_url="",
        api_key="",
        model="qwen-plus",
    )
    assert again is None
    assert view_from_user(user) is not None
    assert public_personal_llm(user)["enabled"] is True


def test_apply_personal_llm_keeps_stored_key_when_blank() -> None:
    """Replacing the model name must not wipe a key the form left blank."""
    user = User()
    user.id = 4
    user.personal_llm_api_key = "sk-kept"
    error = apply_personal_llm(
        user,
        provider="zhipu",
        base_url="https://open.bigmodel.cn/api/paas/v4",
        api_key="  ",
        model="glm-4-flash",
    )
    assert error is None
    assert read_personal_llm_api_key(user.personal_llm_api_key) == "sk-kept"
    assert "sk-kept" not in str(user.personal_llm_api_key)


def test_chat_only_provider_rejects_responses() -> None:
    """SiliconFlow and Baichuan document Chat Completions only."""
    user = User()
    user.id = 4
    error = apply_personal_llm(
        user,
        provider="siliconflow",
        base_url="",
        api_key="sk-member-secret",
        model="deepseek-ai/DeepSeek-V3.2",
        api_type="openai_responses",
    )
    assert error == "custom_llm_invalid_type"


def test_stepfun_accepts_responses() -> None:
    """StepFun documents Responses on the same host as Chat Completions."""
    user = User()
    user.id = 4
    error = apply_personal_llm(
        user,
        provider="stepfun",
        base_url="",
        api_key="sk-member-secret",
        model="step-5",
        api_type="openai_responses",
    )
    assert error is None
    assert user.personal_llm_base_url == "https://api.stepfun.com/v1"
    assert user.personal_llm_api_type == "openai_responses"


def test_china_provider_rejects_anthropic_wire() -> None:
    """Domestic platforms only accept chat completions or the responses API."""
    user = User()
    user.id = 4
    error = apply_personal_llm(
        user,
        provider="dashscope",
        base_url="",
        api_key="sk-member-secret",
        model="qwen-plus",
        api_type="anthropic_messages",
    )
    assert error == "custom_llm_invalid_type"


def test_custom_provider_stores_responses_wire() -> None:
    """The merged third-party option keeps the selected protocol."""
    user = User()
    user.id = 4
    error = apply_personal_llm(
        user,
        provider="openai",
        base_url="https://llm.example.com/v1",
        api_key="sk-member-secret",
        model="custom-model",
        api_type="openai_responses",
    )
    assert error is None
    assert user.personal_llm_provider == "custom"
    assert user.personal_llm_api_type == "openai_responses"


def test_custom_blank_url_uses_openai() -> None:
    """The third-party option defaults to the OpenAI API root."""
    user = User()
    user.id = 4
    error = apply_personal_llm(
        user,
        provider="custom",
        base_url="",
        api_key="sk-member-secret",
        model="gpt-6.2-astra",
    )
    assert error is None
    assert user.personal_llm_base_url == "https://api.openai.com/v1"
    assert user.personal_llm_api_type == "openai_chat"


def test_custom_anthropic_blank_url_uses_anthropic() -> None:
    """Anthropic on the third-party option uses the Anthropic host."""
    user = User()
    user.id = 4
    error = apply_personal_llm(
        user,
        provider="custom",
        base_url="",
        api_key="sk-ant-member-secret",
        model="claude-opus-4-5",
        api_type="anthropic_messages",
    )
    assert error is None
    assert user.personal_llm_base_url == "https://api.anthropic.com"


def test_zhipu_responses_uses_the_responses_root() -> None:
    """Zhipu documents Responses on a different host than Chat Completions."""
    user = User()
    user.id = 4
    error = apply_personal_llm(
        user,
        provider="zhipu",
        base_url="https://open.bigmodel.cn/api/paas/v4",
        api_key="sk-member-secret",
        model="glm-5.4",
        api_type="openai_responses",
    )
    assert error is None
    assert user.personal_llm_base_url == "https://open.bigmodel.cn/api/v1"
    assert user.personal_llm_api_type == "openai_responses"


def test_hunyuan_blank_url_uses_tokenhub() -> None:
    """The old Hunyuan host is retired. A blank URL uses TokenHub."""
    user = User()
    user.id = 4
    error = apply_personal_llm(
        user,
        provider="hunyuan",
        base_url="",
        api_key="sk-member-secret",
        model="hy4",
    )
    assert error is None
    assert user.personal_llm_base_url == "https://tokenhub.tencentmaas.com/v1"


def test_apply_personal_llm_uses_volcengine_root() -> None:
    """Doubao's Ark root is filled when the member leaves the URL blank."""
    user = User()
    user.id = 4
    error = apply_personal_llm(
        user,
        provider="volcengine",
        base_url="",
        api_key="ark-key",
        model="doubao-pro-32k",
    )
    assert error is None
    assert user.personal_llm_base_url == "https://ark.cn-beijing.volces.com/api/v3"


def test_apply_personal_llm_stores_speech_models() -> None:
    """Speech-to-text and text-to-speech names are saved with the channel."""
    user = User()
    user.id = 4
    error = apply_personal_llm(
        user,
        provider="siliconflow",
        base_url="",
        api_key="sk-member-secret",
        model="Qwen/Qwen2.5-7B-Instruct",
        asr_model="FunAudioLLM/SenseVoiceSmall",
        tts_model="FunAudioLLM/CosyVoice2-0.5B",
    )
    assert error is None
    assert user.personal_llm_asr_model == "FunAudioLLM/SenseVoiceSmall"
    assert user.personal_llm_tts_model == "FunAudioLLM/CosyVoice2-0.5B"
    payload = public_personal_llm(user)
    assert payload["asr_model"] == "FunAudioLLM/SenseVoiceSmall"
    assert payload["tts_model"] == "FunAudioLLM/CosyVoice2-0.5B"
    view = view_from_user(user)
    assert view is not None
    assert view.tts_model == "FunAudioLLM/CosyVoice2-0.5B"
    clear_personal_llm(user)
    assert user.personal_llm_asr_model is None
    assert user.personal_llm_tts_model is None


def test_dump_tool_calls_keeps_kitty_shape() -> None:
    """A custom channel must return the same tool_calls dict Kitty already parses."""
    message = SimpleNamespace(
        tool_calls=[
            SimpleNamespace(
                id="call_1",
                type="function",
                function=SimpleNamespace(name="add_node", arguments='{"text":"a"}'),
            )
        ]
    )
    dumped = dump_tool_calls(message)
    assert dumped == [
        {
            "id": "call_1",
            "type": "function",
            "function": {"name": "add_node", "arguments": '{"text":"a"}'},
        }
    ]


def test_custom_provider_keeps_a_lan_server() -> None:
    """A school LAN address is stored as typed. The connection test is the gate."""
    user = User()
    user.id = 4
    samples = (
        "http://192.168.1.20:8000/v1",
        "http://10.1.2.3:11434/v1",
        "http://172.16.8.4:8000/v1",
        "http://llm.local:8000/v1",
    )
    for raw in samples:
        error = apply_personal_llm(
            user,
            provider="custom",
            base_url=raw,
            api_key="school-local",
            model="qwen2.5",
            api_type="openai_chat",
        )
        assert error is None
        assert user.personal_llm_base_url == raw
        assert user.personal_llm_provider == "custom"
    kept = apply_personal_llm(
        user,
        provider="custom",
        base_url="http://192.168.1.20:8000/v1",
        api_key="school-local",
        model="qwen2.5",
        api_type="openai_responses",
    )
    assert kept is None
    assert user.personal_llm_base_url == "http://192.168.1.20:8000/v1"


def test_apply_personal_llm_rejects_unsafe_url() -> None:
    """A metadata address is not a usable channel."""
    user = User()
    user.id = 4
    error = apply_personal_llm(
        user,
        provider="custom",
        base_url="http://169.254.169.254/latest",
        api_key="sk-test",
        model="local",
    )
    assert error == "custom_llm_incomplete"


def test_user_cache_omits_personal_api_key() -> None:
    """Warm Redis user hashes must not store the member LLM secret."""
    user = User()
    user.id = 4
    user.password_hash = "hash"
    user.personal_llm_api_key = "sk-secret-must-not-cache"
    user.personal_llm_model = "qwen-plus"
    serialize_user = getattr(UserCache(), "_serialize_user")
    payload = serialize_user(user)
    assert "personal_llm_api_key" not in payload
    assert "sk-secret-must-not-cache" not in payload.values()


@pytest.mark.asyncio
async def test_personal_channel_beats_school_channel() -> None:
    """Text AI uses the member endpoint even when the school has its own server."""
    personal = _config("qwen-plus", "sk-member")
    school = _config("school-llm", "sk-school")
    sentinel = object()
    with (
        patch(
            "services.llm.org_custom_client.load_personal_llm_config",
            AsyncMock(return_value=personal),
        ),
        patch(
            "services.llm.org_custom_client.load_org_custom_llm_config",
            AsyncMock(return_value=school),
        ),
        patch(
            "services.llm.org_custom_client.build_org_custom_llm_client",
            return_value=sentinel,
        ),
        patch(
            "services.llm.org_custom_client.refresh_routing_overrides",
            AsyncMock(),
        ),
    ):
        client, model, provider, used_custom = await resolve_chat_routing(
            organization_id=3,
            user_id=9,
            model="qwen",
            skip_load_balancing=False,
            client_manager=None,
            load_balancer_helper=None,
            load_balancer=None,
        )
        effective = await resolve_effective_custom_llm(9, 3)
    assert client is sentinel
    assert model == "qwen-plus"
    assert provider == API_TYPE_OPENAI_CHAT
    assert used_custom is True
    assert effective is personal


@pytest.mark.asyncio
async def test_cache_stamp_includes_the_member_when_their_channel_is_on() -> None:
    """Two members in one school must not share a cached completion."""
    personal = _config("glm-4-flash", "sk-member")
    token = set_rls_context(RlsContext(mode=MODE_AUTHENTICATED, user_id=9))
    try:
        with patch(
            "services.llm.org_custom_config.load_personal_llm_config",
            AsyncMock(return_value=personal),
        ):
            stamp = await org_custom_llm_cache_stamp(3)
    finally:
        reset_rls_context(token)
    assert stamp.startswith("user:9:openai_chat:")
    assert "sk-member" not in stamp


def test_catalog_keeps_models_past_the_first_page() -> None:
    """A large token-plan catalog must not drop ids after the first 200."""
    payload = {"data": [{"id": f"model-{index}"} for index in range(250)]}
    found = catalog_model_ids(payload)
    assert len(found) == 250
    assert found[0] == "model-0"
    assert found[-1] == "model-249"


def test_speech_voice_matches_the_host() -> None:
    """SiliconFlow CosyVoice needs a speaker suffix. Other hosts use a generic voice."""
    assert speech_voice("https://api.siliconflow.cn/v1", "FunAudioLLM/CosyVoice2-0.5B").endswith(":alex")
    assert speech_voice("https://api.f2api.com/v1", "tts-1") == "alloy"


@pytest.mark.asyncio
async def test_channel_vision_skips_when_no_member_or_school() -> None:
    """Platform vision stays in place until a member or school channel is on."""
    with patch(
        "services.llm.channel_media.resolve_effective_custom_llm",
        AsyncMock(return_value=None),
    ):
        text = await channel_vision_text(
            system="read",
            user_text="what is this",
            image_bytes=b"img",
            mime_type="image/png",
        )
    assert text is None


def test_image_blocks_survive_each_wire() -> None:
    """A photo prompt keeps the image on Chat, Responses, Anthropic, and Gemini."""
    messages = openai_vision_messages("sys", "look", b"img", "image/png")
    _system, turns = split_anthropic_messages(messages)
    content = turns[0]["content"]
    assert isinstance(content, list)
    assert content[1]["type"] == "image"
    assert content[1]["source"]["media_type"] == "image/png"
    mapped = responses_content(messages[-1]["content"])
    assert mapped[1]["type"] == "input_image"
    parts = gemini_parts(messages[-1]["content"])
    assert "inline_data" in parts[1]
