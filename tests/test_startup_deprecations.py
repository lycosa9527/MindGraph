"""Startup paths must not use Celery 6 or aiohttp cleanup-closed deprecations."""

from __future__ import annotations

import ast
import inspect
import warnings

import pytest

from config.celery import celery_app
from services.mindbot.infra.http_client import (
    get_dingtalk_api_session,
    get_outbound_session,
    get_pinned_outbound_session,
)
from tasks.knowledge_space_tasks import compile_package_wiki_task, process_document_task
from tasks.learning_space_thumbnail_tasks import render_submit_thumbnail_task
from tasks.mind_classroom_tasks import run_script_task, run_slides_task
from tasks.mindmate_export_tasks import run_mindmate_export_job
from tasks.showcase_cover_tasks import generate_cover_task
from tasks.zhihui_lesson_tasks import run_diagram_lesson_task

_CELERY_TASKS = (
    process_document_task,
    compile_package_wiki_task,
    render_submit_thumbnail_task,
    run_script_task,
    run_slides_task,
    run_mindmate_export_job,
    generate_cover_task,
    run_diagram_lesson_task,
)

_DEPRECATED_TASK_ATTRS = (
    "queue",
    "exchange",
    "exchange_type",
    "routing_key",
    "delivery_mode",
    "priority",
)


def test_celery_tasks_do_not_set_deprecated_routing_attributes() -> None:
    """Check explicit decorator options before Celery binds defaults such as priority."""
    for task in _CELERY_TASKS:
        registered = celery_app.tasks[task.name]
        function = ast.parse(inspect.getsource(registered.run)).body[0]
        assert isinstance(function, ast.FunctionDef)
        decorator = next(
            node
            for node in function.decorator_list
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "task"
        )
        for keyword in decorator.keywords:
            assert keyword.arg not in _DEPRECATED_TASK_ATTRS, f"{task.name} sets deprecated {keyword.arg}"
    routes = celery_app.conf.task_routes
    assert isinstance(routes, dict)
    assert routes["knowledge_space.*"]["queue"] == "knowledge"
    assert routes["mindmate_export.*"]["queue"] == "default"
    assert routes["showcase.*"]["queue"] == "default"
    assert routes["zhihui.*"]["queue"] == "default"
    assert routes["mind_classroom.*"]["queue"] == "default"
    assert routes["learning_space.*"]["queue"] == "default"


@pytest.mark.asyncio
async def test_mindbot_http_sessions_skip_obsolete_cleanup_closed() -> None:
    """Shared MindBot connectors must not pass the retired aiohttp cleanup flag."""
    await get_dingtalk_api_session().close()
    await get_outbound_session().close()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", DeprecationWarning)
        dingtalk = get_dingtalk_api_session()
        outbound = get_outbound_session()
        pinned = await get_pinned_outbound_session("example.com", "1.1.1.1")
    try:
        messages = [str(item.message) for item in caught]
        assert not any("enable_cleanup_closed" in message for message in messages)
        assert dingtalk.connector is not None
        assert outbound.connector is not None
        assert pinned.connector is not None
    finally:
        await dingtalk.close()
        await outbound.close()
        await pinned.close()
