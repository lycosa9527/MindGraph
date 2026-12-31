"""Check the mounted HTTP and WebSocket contracts, including routes hidden from OpenAPI."""

from __future__ import annotations

import re
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi.routing import iter_route_contexts
from fastapi.testclient import TestClient
from starlette.routing import Mount, WebSocketRoute
from starlette.websockets import WebSocketDisconnect

from main import app
from services.infrastructure.http import feature_gate

_RETIRED = re.compile(
    r"^/(?:thinking_mode|ws|api/(?:interactive-pages|clip-lessons|chat|ws/chat|workshop|"
    r"diagrams/[^/]+/workshop|certification/(?:center|courses/(?:studio/)?courses)|"
    r"library-(?:course-resources|learning-sheets|conversation-clips)|mindmate-folders|"
    r"mindmate/(?:library/conversations|seminar/org-members)|auth/(?:admin/showcase|library-demo)|"
    r"concept_map|thinking/inline_recommendations|knowledge-space/chat-handoff|"
    r"downloads/mindgraph-(?:extension|chat-reader)))(?:/|$)"
)

_CLIENT_PATHS = (
    ("GET", "/api/auth/me"),
    ("GET", "/api/auth/api-token"),
    ("GET", "/api/downloads/mindgraph-chrome-extension"),
    ("GET", "/api/downloads/mindgraph-file-reader"),
    ("GET", "/api/downloads/mindgraph-word-addin"),
    ("GET", "/api/downloads/mindgraph-openclaw-skill"),
    ("POST", "/api/web_content_mindmap_png"),
    ("POST", "/api/ai_assistant/stream"),
    ("GET", "/api/dify/user-id"),
    ("GET", "/api/dify/conversations"),
    ("GET", "/api/dify/conversations/{conversation_id}/messages"),
    ("POST", "/api/dify/conversations/{conversation_id}/name"),
    ("POST", "/api/extension/extract_pdf_text"),
    ("POST", "/api/extension/import_captured_diagram"),
    ("POST", "/api/extension/video_teaching_design"),
    ("GET", "/api/extension/video_teaching_design/{job_id}"),
    ("GET", "/api/extension/video_teaching_design/{job_id}/docx"),
    ("GET", "/api/auth/admin/kitty-llmops/devices"),
    ("PATCH", "/api/certification/courses/{course_id}"),
    ("GET", "/api/certification/courses/{course_id}/cover"),
    ("PUT", "/api/certification/courses/{course_id}/outline"),
    ("GET", "/api/mindagent/threads"),
    ("GET", "/api/mindmate/seminar/my/hosted"),
    ("POST", "/api/mindmate/seminar/background-files"),
    ("POST", "/api/mindmate/seminar/{session_id}/messages"),
    ("GET", "/api/doc-summary/packages"),
    ("POST", "/api/doc-summary/packages/{package_id}/documents/upload"),
    ("GET", "/api/doc-summary/chat-handoff/waiting"),
    ("POST", "/api/doc-summary/chat-handoff/start"),
    ("POST", "/api/doc-summary/chat-handoff/ingest"),
    ("GET", "/api/mindmate/seminar/unread-summary"),
    ("GET", "/api/desktop-pet/update"),
    ("POST", "/api/auth/embed/probe"),
    ("POST", "/api/auth/embed/handoff"),
    ("GET", "/api/auth/embed/complete"),
    ("GET", "/api/kitty/mobile_open_bootstrap"),
    ("POST", "/api/kitty/desktop_action/enqueue"),
    ("POST", "/api/kitty/session/{diagram_session_id}/ingress"),
    ("GET", "/api/diagrams"),
    ("POST", "/api/diagrams"),
    ("GET", "/api/diagrams/{diagram_id}/png"),
    ("PATCH", "/api/diagrams/{diagram_id}/nodes"),
    ("GET", "/api/training/orgs"),
    ("GET", "/api/training/orgs/{org_id}/ready"),
    ("GET", "/api/training/courses"),
    ("GET", "/api/training/sessions/active"),
    ("POST", "/api/training/sessions"),
    ("PUT", "/api/slides/remote/sessions"),
    ("GET", "/api/slides/remote/sessions/active"),
    ("POST", "/api/slides/remote/command"),
    ("POST", "/api/voice-notes/watch/finish"),
    ("POST", "/api/generate_dingtalk"),
    ("POST", "/api/generate-text-to-image"),
    ("MOUNT", "/api/mcp"),
    ("POST", "/api/markets/payments/alipay/notify"),
    ("POST", "/api/markets/orders/{order_id}/pay"),
    ("GET", "/api/mindbot/dingtalk/callback"),
    ("POST", "/api/mindbot/dingtalk/callback"),
    ("GET", "/api/mindbot/dingtalk/callback/t/{public_callback_token}"),
    ("POST", "/api/mindbot/dingtalk/callback/t/{public_callback_token}"),
    ("GET", "/api/auth/oauth/dingtalk/callback"),
    ("GET", "/loginByXz"),
    ("GET", "/sso/{school}"),
    ("GET", "/sso/{school}/callback"),
    ("GET", "/api/auth/school-sso/schools"),
    ("POST", "/api/auth/school-sso/resume"),
    ("GET", "/api/auth/admin/organizations/{org_id}/school-sso"),
    ("PUT", "/api/auth/admin/organizations/{org_id}/school-sso"),
    ("WS", "/api/ws/workshop-chat"),
    ("WS", "/api/ws/canvas-collab/{code}"),
    ("WS", "/api/ws/voice-notes"),
    ("WS", "/api/ws/kitty/{diagram_session_id}"),
    ("WS", "/api/ws/slides-remote"),
    ("WS", "/api/ws/training-remote"),
)


@pytest.fixture(scope="module", name="mounted")
def _mounted() -> set[tuple[str, str]]:
    """Resolve nested prefixes without invoking live callbacks or relying on a non-404 response."""
    paths: list[tuple[str, str]] = []
    for route in iter_route_contexts(app.routes):
        path = route.path
        if isinstance(route.original_route, WebSocketRoute):
            paths.append(("WS", path or ""))
        elif isinstance(route.original_route, Mount) and path:
            paths.append(("MOUNT", path))
        elif path and route.methods:
            paths.extend((method, path) for method in route.methods)
    unique = set(paths)
    assert len(unique) == len(paths), {key for key in unique if paths.count(key) > 1}
    return unique


def test_canonical_routes_only(mounted: set[tuple[str, str]]) -> None:
    """The old families must not survive as hidden routes or secondary mounts."""
    assert not {path for _, path in mounted if _RETIRED.match(path)}
    assert not {path for method, path in mounted if method == "WS" and not path.startswith("/api/ws/")}
    assert not {path for _, path in mounted if re.search(r"/([^/]+)/\1(?:/|$)", path)}
    assert not {path for _, path in mounted if path.endswith(("/import-accounts", "/delete"))}


def test_client_contracts(mounted: set[tuple[str, str]]) -> None:
    """Ensure the method matches as well as the actual mounted path."""
    assert not set(_CLIENT_PATHS).difference(mounted)


def test_dingtalk_shared_callback_contract(monkeypatch: pytest.MonkeyPatch) -> None:
    """Existing shared probes work, but only per-bot URLs may deliver messages or events."""
    flags = SimpleNamespace(FEATURE_MINDBOT=True)
    monkeypatch.setattr(feature_gate, "config", flags)
    monkeypatch.setattr("routers.api.mindbot_helpers.config", flags)
    url = "/api/mindbot/dingtalk/callback"
    client = TestClient(app)
    with patch("routers.api.mindbot_callback.schedule_dingtalk_pipeline_background") as schedule:
        for response in (client.get(url), client.post(url), client.post(url, json={})):
            assert response.status_code == 200
            assert response.headers["X-MindBot-Error-Code"] == "MINDBOT_OK"
        for response in (client.post(url, json={"robotCode": "test"}), client.post(url, headers={"sign": "test"})):
            assert response.status_code == 200
            assert response.headers["X-MindBot-Error-Code"] == "MINDBOT_PATH_CALLBACK_REQUIRED"
        event = client.post(
            url,
            params={"signature": "test", "timestamp": "1", "nonce": "test"},
            json={"encrypt": "test"},
        )
        assert event.status_code == 400
        assert event.headers["X-MindBot-Error-Code"] == "MINDBOT_EVENT_USE_PER_ORG_URL"
        schedule.assert_not_called()


@pytest.mark.parametrize(
    "path",
    ["/api/ws/workshop-chat", "/api/ws/canvas-collab/ABC123", "/api/ws/kitty/mobile-scope"],
)
def test_socket_reaches_auth(path: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """A missing mount closes with 1000, not the application's unauthenticated 4001."""
    monkeypatch.setenv("COLLAB_DISABLED", "0")
    flags = SimpleNamespace(FEATURE_WORKSHOP_CHAT=True, FEATURE_KITTY_WS_ENABLED=True)
    monkeypatch.setattr(feature_gate, "config", flags)
    monkeypatch.setattr("routers.features.workshop_chat.ws.config", flags)
    with pytest.raises(WebSocketDisconnect) as closed:
        with TestClient(app).websocket_connect(path) as socket:
            socket.receive_text()
    assert closed.value.code == 4001


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/teaching-workspace/canvas-template"),
        ("GET", "/api/teaching-workspace/catalog"),
        ("GET", "/api/clip-teaching"),
        ("GET", "/api/workshop-chat/channels"),
        ("GET", "/api/certification/courses/program"),
        ("POST", "/api/certification/courses"),
        ("GET", "/api/my-library/folders"),
        ("GET", "/api/my-library/clips"),
        ("GET", "/api/my-library/learning-sheets"),
        ("GET", "/api/my-library/course-resources"),
        ("GET", "/api/my-library/conversations"),
        ("GET", "/api/library-teaching-designs"),
        ("POST", "/api/library-teaching-designs"),
        ("GET", "/api/library-teaching-designs/design-id/file"),
        ("PATCH", "/api/library-teaching-designs/design-id"),
        ("DELETE", "/api/library-teaching-designs/design-id"),
        ("DELETE", "/api/mindmate/seminar/session-id/library"),
        ("DELETE", "/api/mindmate/seminar/my/library/session-id"),
        ("PATCH", "/api/mindmate/seminar/my/library/session-id"),
        ("GET", "/api/mindmate/seminar/my/library"),
        ("GET", "/api/showcase/admin/stats/overview"),
        ("POST", "/api/concept-maps/root_concept/generate"),
        ("POST", "/api/thinking/ai_brainstorm/start"),
        ("GET", "/api/auth/demo"),
        ("POST", "/api/canvas-collab/join"),
        ("GET", "/api/diagrams/1/canvas-collab/status"),
        ("GET", "/api/devices"),
        ("GET", "/api/mindagent/threads"),
        ("GET", "/api/mindmate/org-members"),
        ("GET", "/api/doc-summary/chat-handoff/waiting"),
    ],
)
def test_protected_routes_reach_auth(method: str, path: str) -> None:
    """Feature gates must not make a canonical route disappear or depend on the public library."""
    flags = SimpleNamespace(
        FEATURE_WORKSHOP_CHAT=True,
        FEATURE_SHOWCASE=True,
        FEATURE_SMART_RESPONSE=True,
        FEATURE_CLIP_TEACHING=True,
        FEATURE_CERTIFICATION=True,
        FEATURE_AI_COURSE_RESOURCE=True,
        FEATURE_TEACHING_WORKSPACE=True,
        FEATURE_LIBRARY=False,
        FEATURE_KNOWLEDGE_SPACE=False,
        FEATURE_MINDAGENT=True,
    )
    with patch.object(feature_gate, "config", flags):
        response = TestClient(app).request(method, path, follow_redirects=False)
    assert response.status_code == 401, response.text


def test_retired_handlers_are_absent(mounted: set[tuple[str, str]]) -> None:
    """Do not let the SPA fallback, validation, or an off flag hide dead routes."""
    gone = {
        "/dashboard",
        "/dashboard/login",
        "/pub-dash",
        "/login",
        "/template",
        "/editor",
        "/knowledge-space",
        "/api/thinking/ai_brainstorm/select_node",
        "/api/thinking/ai_brainstorm/finish",
        "/api/thinking/ai_brainstorm/cancel",
        "/api/knowledge-space/settings",
        "/api/knowledge-space/documents/upload",
        "/api/knowledge-space/documents/batch-upload",
        "/api/knowledge-space/packages/{package_id}/wiki",
        "/api/knowledge-space/packages/{package_id}/documents/reindex-sections",
        "/api/knowledge-space/packages/{package_id}/documents/ingest-web",
        "/api/doc-summary/packages/{package_id}/documents/ingest-web",
        "/api/doc-summary/{package_id}/access",
        "/api/llm/metrics",
        "/api/llm/health",
        "/api/feedback",
        "/api/frontend_log_batch",
        "/api/generate_from_web_content",
        "/api/zhihui/history",
        "/api/zhihui/history/{generation_id}",
        "/api/knowledge-space/documents/{document_id}/status",
        "/api/knowledge-space/batches/{batch_id}",
    }
    assert not gone.intersection(path for _, path in mounted)
    assert ("POST", "/api/slides/remote/sessions") not in mounted
