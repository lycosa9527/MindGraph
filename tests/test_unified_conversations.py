"""Tests for unified MindMate + MindBot conversation listing."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

import main as _main_app

assert _main_app.app.title

from clients.dify_exceptions import DifyAPIError, DifyConversationNotFoundError
from clients.dify_http_errors import raise_for_dify_http_error
from services.dify.export.endpoints import ExportDifyEndpoint
from services.dify.export.transcript import ExportConversationSummary
from services.dify.unified_conversations import (
    MindmateStreamDifyUserRejected,
    list_unified_conversations,
    resolve_dify_user_for_conversation,
    resolve_mindmate_stream_dify_user,
)
from tests.typing_helpers import as_user

_FAKE_ENDPOINT = ExportDifyEndpoint(
    organization_id=5,
    source="org_server",
    server=1,
    mindbot_config_id=None,
    api_key="test-key",
    api_url="https://dify.example/v1",
)


def _web_and_mindbot_targets(user_id: int = 7, org_id: int = 5):
    web_target = SimpleNamespace(
        organization_id=org_id,
        user_id=user_id,
        dify_user=f"mg_user_{user_id}",
        label="Alice",
        channel="web",
    )
    mindbot_target = SimpleNamespace(
        organization_id=org_id,
        user_id=user_id,
        dify_user=f"mindbot_{org_id}_staff42",
        label="Alice · DingTalk",
        channel="mindbot",
    )
    return web_target, mindbot_target


def _web_summary() -> ExportConversationSummary:
    return ExportConversationSummary(
        conversation_id="web-1",
        name="Web chat",
        server=1,
        organization_id=5,
        dify_user="mg_user_7",
        user_id=7,
        user_label="Alice",
        channel="web",
        created_at=100,
        updated_at=200,
    )


def _idle_db() -> MagicMock:
    """Request session with no open transaction."""
    db = MagicMock()
    db.in_transaction.return_value = False
    return db


def _mindbot_summary() -> ExportConversationSummary:
    return ExportConversationSummary(
        conversation_id="bot-1",
        name="DingTalk chat",
        server=1,
        organization_id=5,
        dify_user="mindbot_5_staff42",
        user_id=7,
        user_label="Alice · DingTalk",
        channel="mindbot",
        created_at=150,
        updated_at=300,
    )


@pytest.mark.asyncio
async def test_list_unified_conversations_merges_web_and_mindbot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Bound users see current Dify MindBot threads alongside web MindMate history."""
    user = SimpleNamespace(id=7, organization_id=5, name="Alice", phone="", email="")
    web_target, mindbot_target = _web_and_mindbot_targets()

    async def _fake_targets(_db, _user):
        return [web_target, mindbot_target]

    async def _no_org(_db, _org_id) -> None:
        """No organization row for this list."""

    async def _fake_fetch_page(_db, target, _org_by_id, *, limit, max_pages=1):
        del limit, max_pages
        if target.channel == "web":
            return [_web_summary()]
        return [_mindbot_summary()]

    monkeypatch.setattr(
        "services.dify.unified_conversations.build_user_dify_targets",
        _fake_targets,
    )
    monkeypatch.setattr(
        "services.dify.unified_conversations._load_org",
        _no_org,
    )
    monkeypatch.setattr(
        "services.dify.unified_conversations._fetch_target_summaries_page",
        _fake_fetch_page,
    )

    rows, has_more = await list_unified_conversations(MagicMock(), as_user(user), limit=10)

    assert has_more is False
    assert [row.id for row in rows] == ["bot-1", "web-1"]
    assert rows[0].channel == "mindbot"
    assert rows[0].dify_user == "mindbot_5_staff42"
    assert rows[1].channel == "web"
    assert rows[1].dify_user == "mg_user_7"


@pytest.mark.asyncio
async def test_list_unified_conversations_raises_when_every_dify_target_is_down(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A Dify restart must not look like an empty history."""
    user = SimpleNamespace(id=7, organization_id=5, name="Alice", phone="", email="")
    web_target, mindbot_target = _web_and_mindbot_targets()

    async def _fake_targets(_db, _user):
        return [web_target, mindbot_target]

    async def _no_org(_db, _org_id) -> None:
        """No organization row for this list."""

    async def _fake_fetch_page(_db, _target, _org_by_id, *, limit, max_pages=1):
        del limit, max_pages
        raise DifyAPIError("HTTP 502", status_code=502)

    monkeypatch.setattr(
        "services.dify.unified_conversations.build_user_dify_targets",
        _fake_targets,
    )
    monkeypatch.setattr(
        "services.dify.unified_conversations._load_org",
        _no_org,
    )
    monkeypatch.setattr(
        "services.dify.unified_conversations._fetch_target_summaries_page",
        _fake_fetch_page,
    )

    with pytest.raises(DifyAPIError) as caught:
        await list_unified_conversations(MagicMock(), as_user(user), limit=10)

    assert caught.value.status_code == 502


@pytest.mark.asyncio
async def test_list_unified_conversations_keeps_rows_when_one_target_is_down(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """One unreachable Dify identity does not drop conversations from the other."""
    user = SimpleNamespace(id=7, organization_id=5, name="Alice", phone="", email="")
    web_target, mindbot_target = _web_and_mindbot_targets()

    async def _fake_targets(_db, _user):
        return [web_target, mindbot_target]

    async def _no_org(_db, _org_id) -> None:
        """No organization row for this list."""

    async def _fake_fetch_page(_db, target, _org_by_id, *, limit, max_pages=1):
        del limit, max_pages
        if target.channel == "mindbot":
            raise DifyAPIError("HTTP 502", status_code=502)
        return [_web_summary()]

    monkeypatch.setattr(
        "services.dify.unified_conversations.build_user_dify_targets",
        _fake_targets,
    )
    monkeypatch.setattr(
        "services.dify.unified_conversations._load_org",
        _no_org,
    )
    monkeypatch.setattr(
        "services.dify.unified_conversations._fetch_target_summaries_page",
        _fake_fetch_page,
    )

    rows, has_more = await list_unified_conversations(MagicMock(), as_user(user), limit=10)

    assert has_more is False
    assert [row.id for row in rows] == ["web-1"]


@pytest.mark.asyncio
async def test_list_unified_conversations_pages_after_last_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Merged MindBot history continues after the first page cursor."""
    user = SimpleNamespace(id=7, organization_id=5, name="Alice", phone="", email="")
    web_target, mindbot_target = _web_and_mindbot_targets()

    async def _fake_targets(_db, _user):
        return [web_target, mindbot_target]

    async def _no_org(_db, _org_id) -> None:
        """No organization row for this list."""

    async def _fake_fetch_page(_db, target, _org_by_id, *, limit, max_pages=1):
        del limit
        if target.channel == "web":
            return [_web_summary()]
        older = _mindbot_summary()
        older.conversation_id = "bot-2"
        older.updated_at = 100
        if max_pages > 1:
            return [_mindbot_summary(), older]
        return [_mindbot_summary()]

    monkeypatch.setattr(
        "services.dify.unified_conversations.build_user_dify_targets",
        _fake_targets,
    )
    monkeypatch.setattr(
        "services.dify.unified_conversations._load_org",
        _no_org,
    )
    monkeypatch.setattr(
        "services.dify.unified_conversations._fetch_target_summaries_page",
        _fake_fetch_page,
    )

    first, first_more = await list_unified_conversations(MagicMock(), as_user(user), limit=1)
    second, second_more = await list_unified_conversations(
        MagicMock(),
        as_user(user),
        limit=1,
        last_id=first[0].id,
    )

    assert [row.id for row in first] == ["bot-1"]
    assert first_more is True
    assert [row.id for row in second] == ["web-1"]
    assert second_more is True


@pytest.mark.asyncio
async def test_resolve_dify_user_probes_mindbot_when_web_has_no_match(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without a hint, resolve probes identities instead of defaulting to web."""
    user = SimpleNamespace(id=7, organization_id=5, name="Alice", phone="", email="")
    web_target, mindbot_target = _web_and_mindbot_targets()

    async def _fake_targets(_db, _user):
        return [web_target, mindbot_target]

    async def _fake_resolve(_db, target, conversation_id, dify_user, **_kwargs):
        del _db, conversation_id, _kwargs
        if target.channel == "mindbot" and dify_user == "mindbot_5_staff42":
            return _FAKE_ENDPOINT
        return None

    monkeypatch.setattr(
        "services.dify.unified_conversations.build_user_dify_targets",
        _fake_targets,
    )
    monkeypatch.setattr(
        "services.dify.unified_conversations._resolve_endpoint_for_conversation",
        _fake_resolve,
    )

    dify_user = await resolve_dify_user_for_conversation(
        MagicMock(),
        as_user(user),
        "dingtalk-conv",
    )

    assert dify_user == "mindbot_5_staff42"


@pytest.mark.asyncio
async def test_resolve_dify_user_verifies_hint_before_trusting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A matching hint is returned only after Dify confirms ownership."""
    user = SimpleNamespace(id=7, organization_id=5, name="Alice", phone="", email="")
    web_target, mindbot_target = _web_and_mindbot_targets()

    async def _fake_targets(_db, _user):
        return [web_target, mindbot_target]

    async def _fake_resolve(_db, target, conversation_id, dify_user, **_kwargs):
        del _db, conversation_id
        if target.channel == "mindbot" and dify_user == "mindbot_5_staff42":
            return _FAKE_ENDPOINT
        return None

    monkeypatch.setattr(
        "services.dify.unified_conversations.build_user_dify_targets",
        _fake_targets,
    )
    monkeypatch.setattr(
        "services.dify.unified_conversations._resolve_endpoint_for_conversation",
        _fake_resolve,
    )

    dify_user = await resolve_dify_user_for_conversation(
        MagicMock(),
        as_user(user),
        "bot-conv",
        dify_user_hint="mg_user_7",
    )

    assert dify_user == "mindbot_5_staff42"


@pytest.mark.asyncio
async def test_resolve_dify_user_uses_hint_when_verified(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A verified hint avoids probing other identities."""
    user = SimpleNamespace(id=7, organization_id=5, name="Alice", phone="", email="")
    web_target, mindbot_target = _web_and_mindbot_targets()
    probe_calls = {"count": 0}

    async def _fake_targets(_db, _user):
        return [web_target, mindbot_target]

    async def _fake_resolve(_db, target, conversation_id, dify_user, **_kwargs):
        del _db, conversation_id, _kwargs
        probe_calls["count"] += 1
        if target.channel == "mindbot" and dify_user == "mindbot_5_staff42":
            return _FAKE_ENDPOINT
        return None

    monkeypatch.setattr(
        "services.dify.unified_conversations.build_user_dify_targets",
        _fake_targets,
    )
    monkeypatch.setattr(
        "services.dify.unified_conversations._resolve_endpoint_for_conversation",
        _fake_resolve,
    )

    dify_user = await resolve_dify_user_for_conversation(
        MagicMock(),
        as_user(user),
        "bot-conv",
        dify_user_hint="mindbot_5_staff42",
    )

    assert dify_user == "mindbot_5_staff42"
    assert probe_calls["count"] == 1


@pytest.mark.asyncio
async def test_resolve_dify_user_ignores_unknown_hint_and_probes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Stale client hints that do not match bound targets fall back to probing."""
    user = SimpleNamespace(id=7, organization_id=5, name="Alice", phone="", email="")
    web_target, mindbot_target = _web_and_mindbot_targets()

    async def _fake_targets(_db, _user):
        return [web_target, mindbot_target]

    async def _fake_resolve(_db, target, conversation_id, dify_user, **_kwargs):
        del _db, conversation_id
        if target.channel == "mindbot" and dify_user == "mindbot_5_staff42":
            return _FAKE_ENDPOINT
        return None

    monkeypatch.setattr(
        "services.dify.unified_conversations.build_user_dify_targets",
        _fake_targets,
    )
    monkeypatch.setattr(
        "services.dify.unified_conversations._resolve_endpoint_for_conversation",
        _fake_resolve,
    )

    dify_user = await resolve_dify_user_for_conversation(
        MagicMock(),
        as_user(user),
        "dingtalk-conv",
        dify_user_hint="mg_user_999",
    )

    assert dify_user == "mindbot_5_staff42"


@pytest.mark.asyncio
async def test_resolve_dify_user_for_personal_account_uses_global_endpoint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Email accounts have no organization; message load must probe the global Dify server."""
    user = SimpleNamespace(id=9, organization_id=None, name="Overseas", phone=None, email="a@b.c")
    personal_target = SimpleNamespace(
        organization_id=0,
        user_id=9,
        dify_user="mg_user_9",
        label="Overseas",
        channel="web",
    )
    global_endpoint = ExportDifyEndpoint(
        organization_id=0,
        source="org_server",
        server=1,
        mindbot_config_id=None,
        api_key="global-key",
        api_url="https://api.dify.ai/v1",
    )

    async def _fake_targets(_db, _user):
        return [personal_target]

    async def _fake_endpoints(_db, _target, _org_by_id):
        return [global_endpoint]

    class _Client:
        async def get_messages(self, **_kwargs):
            """Return an empty page so the probe treats the conversation as found."""
            return {"data": []}

    def _fake_client(_endpoint):
        return _Client()

    monkeypatch.setattr(
        "services.dify.unified_conversations.build_user_dify_targets",
        _fake_targets,
    )
    monkeypatch.setattr(
        "services.dify.unified_conversations._endpoints_for_target",
        _fake_endpoints,
    )
    monkeypatch.setattr(
        "services.dify.unified_conversations._client_for_endpoint",
        _fake_client,
    )

    dify_user = await resolve_dify_user_for_conversation(
        _idle_db(),
        as_user(user),
        "conv-1",
        dify_user_hint="mg_user_9",
    )

    assert dify_user == "mg_user_9"


@pytest.mark.asyncio
async def test_dify_probe_commits_before_the_upstream_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ownership probes close the read transaction before Dify can sit past 30s."""
    user = SimpleNamespace(id=9, organization_id=None, name="Overseas", phone=None, email="a@b.c")
    personal_target = SimpleNamespace(
        organization_id=0,
        user_id=9,
        dify_user="mg_user_9",
        label="Overseas",
        channel="web",
    )
    order: list[str] = []
    db = MagicMock()
    db.in_transaction.return_value = True

    async def _commit() -> None:
        order.append("release")
        db.in_transaction.return_value = False

    db.commit = _commit

    async def _fake_targets(_db, _user):
        return [personal_target]

    async def _fake_endpoints(_db, _target, _org_by_id):
        return [_FAKE_ENDPOINT]

    class _Client:
        async def get_messages(self, **_kwargs):
            """Record the ownership probe, then report the conversation as found."""
            order.append("dify")
            return {"data": []}

        async def get_conversations(self, **_kwargs):
            """Record the history fetch, then return an empty page."""
            order.append("dify")
            return {"data": [], "has_more": False}

    monkeypatch.setattr(
        "services.dify.unified_conversations.build_user_dify_targets",
        _fake_targets,
    )
    monkeypatch.setattr(
        "services.dify.unified_conversations._endpoints_for_target",
        _fake_endpoints,
    )
    monkeypatch.setattr(
        "services.dify.unified_conversations._client_for_endpoint",
        lambda _endpoint: _Client(),
    )

    await resolve_dify_user_for_conversation(
        db,
        as_user(user),
        "conv-1",
        dify_user_hint="mg_user_9",
    )
    db.in_transaction.return_value = True
    rows, _has_more = await list_unified_conversations(
        db,
        as_user(user),
        limit=20,
        last_id="conv-1",
    )
    db.in_transaction.return_value = True
    await list_unified_conversations(db, as_user(user), limit=20)

    assert order == ["release", "dify", "release", "dify", "release", "dify"]
    assert rows == []


@pytest.mark.asyncio
async def test_resolve_dify_user_raises_when_no_identity_matches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Stale conversation ids surface a typed not-found error."""
    user = SimpleNamespace(id=7, organization_id=5, name="Alice", phone="", email="")
    web_target, mindbot_target = _web_and_mindbot_targets()

    async def _fake_targets(_db, _user):
        return [web_target, mindbot_target]

    async def _fake_resolve(_db, target, conversation_id, dify_user, **_kwargs):
        del _db, target, conversation_id, dify_user, _kwargs

    monkeypatch.setattr(
        "services.dify.unified_conversations.build_user_dify_targets",
        _fake_targets,
    )
    monkeypatch.setattr(
        "services.dify.unified_conversations._resolve_endpoint_for_conversation",
        _fake_resolve,
    )

    with pytest.raises(DifyConversationNotFoundError):
        await resolve_dify_user_for_conversation(
            MagicMock(),
            as_user(user),
            "missing-conv",
        )


@pytest.mark.asyncio
async def test_resolve_dify_user_cross_org_hint_with_unknown_target(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Cross-org list rows use mindbot_{org}_unknown; resolve must probe that identity."""
    user = SimpleNamespace(id=7, organization_id=5, name="Alice", phone="", email="")
    web_target, mindbot_target = _web_and_mindbot_targets()
    cross_org_target = SimpleNamespace(
        organization_id=5,
        user_id=7,
        dify_user="mindbot_5_unknown",
        label="Cross-org DingTalk groups · DingTalk (unbound)",
        channel="mindbot",
    )

    async def _fake_targets(_db, _user):
        return [web_target, mindbot_target, cross_org_target]

    async def _fake_resolve(_db, target, conversation_id, dify_user, **_kwargs):
        del _db, conversation_id, _kwargs
        if target.dify_user == "mindbot_5_unknown" and dify_user == "mindbot_5_unknown":
            return _FAKE_ENDPOINT
        return None

    monkeypatch.setattr(
        "services.dify.unified_conversations.build_user_dify_targets",
        _fake_targets,
    )
    monkeypatch.setattr(
        "services.dify.unified_conversations._resolve_endpoint_for_conversation",
        _fake_resolve,
    )

    dify_user = await resolve_dify_user_for_conversation(
        MagicMock(),
        as_user(user),
        "xorg-conv-1",
        dify_user_hint="mindbot_5_unknown",
    )

    assert dify_user == "mindbot_5_unknown"


@pytest.mark.asyncio
async def test_stream_dify_user_new_chat_skips_probe(monkeypatch: pytest.MonkeyPatch) -> None:
    """A chat with no conversation id uses the canonical Dify user and does not probe."""
    user = SimpleNamespace(id=7, organization_id=5, name="Alice", phone="", email="")

    def _canonical(_user: object) -> str:
        del _user
        return "prod_mg_user_7"

    async def _explode(*_args: object, **_kwargs: object) -> str:
        raise AssertionError("continue probe")

    monkeypatch.setattr("services.dify.unified_conversations.mindmate_dify_user_id", _canonical)
    monkeypatch.setattr("services.dify.unified_conversations.resolve_dify_user_for_conversation", _explode)

    dify_user = await resolve_mindmate_stream_dify_user(
        MagicMock(),
        as_user(user),
        conversation_id=None,
    )

    assert dify_user == "prod_mg_user_7"


@pytest.mark.asyncio
async def test_stream_dify_user_rejects_foreign_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """A Dify user key outside this account is not sent upstream."""
    user = SimpleNamespace(id=7, organization_id=5, name="Alice", phone="", email="")
    web_target, _mindbot_target = _web_and_mindbot_targets()

    async def _fake_targets(_db: object, _user: object) -> list[object]:
        del _db, _user
        return [web_target]

    monkeypatch.setattr("services.dify.unified_conversations.build_user_dify_targets", _fake_targets)

    with pytest.raises(MindmateStreamDifyUserRejected):
        await resolve_mindmate_stream_dify_user(
            MagicMock(),
            as_user(user),
            conversation_id="conv-1",
            dify_user_hint="other_mg_user_7",
        )


@pytest.mark.asyncio
async def test_stream_dify_user_stale_hint_falls_through(monkeypatch: pytest.MonkeyPatch) -> None:
    """A legacy hint that does not own the thread resolves to the prefixed id."""
    user = SimpleNamespace(id=7, organization_id=5, name="Alice", phone="", email="")
    legacy = SimpleNamespace(
        organization_id=5,
        user_id=7,
        dify_user="mg_user_7",
        label="Alice",
        channel="web",
    )
    prefixed = SimpleNamespace(
        organization_id=5,
        user_id=7,
        dify_user="prod_mg_user_7",
        label="Alice",
        channel="web",
    )

    async def _fake_targets(_db: object, _user: object) -> list[object]:
        del _db, _user
        return [prefixed, legacy]

    async def _fake_resolve(
        _db: object,
        target: object,
        conversation_id: str,
        dify_user: str,
        **_kwargs: object,
    ) -> object:
        del _db, conversation_id, _kwargs
        if getattr(target, "dify_user", "") == "prod_mg_user_7" and dify_user == "prod_mg_user_7":
            return _FAKE_ENDPOINT
        return None

    monkeypatch.setattr("services.dify.unified_conversations.build_user_dify_targets", _fake_targets)
    monkeypatch.setattr(
        "services.dify.unified_conversations._resolve_endpoint_for_conversation",
        _fake_resolve,
    )

    dify_user = await resolve_mindmate_stream_dify_user(
        MagicMock(),
        as_user(user),
        conversation_id="conv-new",
        dify_user_hint="mg_user_7",
    )

    assert dify_user == "prod_mg_user_7"


@pytest.mark.asyncio
async def test_stream_dify_user_missing_hint_probes(monkeypatch: pytest.MonkeyPatch) -> None:
    """Old clients that omit dify_user still continue the thread that owns the id."""
    user = SimpleNamespace(id=7, organization_id=5, name="Alice", phone="", email="")
    legacy = SimpleNamespace(
        organization_id=5,
        user_id=7,
        dify_user="mg_user_7",
        label="Alice",
        channel="web",
    )

    async def _fake_targets(_db: object, _user: object) -> list[object]:
        del _db, _user
        return [legacy]

    async def _fake_resolve(
        _db: object,
        target: object,
        conversation_id: str,
        dify_user: str,
        **_kwargs: object,
    ) -> object:
        del _db, conversation_id, _kwargs
        owner = getattr(target, "dify_user", "")
        if owner == "mg_user_7" and dify_user == "mg_user_7":
            return _FAKE_ENDPOINT
        return None

    monkeypatch.setattr("services.dify.unified_conversations.build_user_dify_targets", _fake_targets)
    monkeypatch.setattr(
        "services.dify.unified_conversations._resolve_endpoint_for_conversation",
        _fake_resolve,
    )

    dify_user = await resolve_mindmate_stream_dify_user(
        MagicMock(),
        as_user(user),
        conversation_id="conv-old",
    )

    assert dify_user == "mg_user_7"


def test_raise_for_dify_http_error_maps_conversation_not_exists_message() -> None:
    """Dify sometimes returns conversation-not-found without a structured code."""
    with pytest.raises(DifyConversationNotFoundError):
        raise_for_dify_http_error(
            400,
            "Conversation Not Exists. You have requested this URI [/v1/messages]",
            None,
            "/messages",
        )
