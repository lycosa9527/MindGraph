"""Home-server library save for a diagram drawn on another MindGraph host."""

from unittest.mock import AsyncMock, patch

import pytest

from models.domain.auth import User
from services.diagram.home_library_handoff import (
    HomeLibraryHandoffHold,
    apply_home_library_handoff,
    embed_home_library_handoff,
    take_home_library_handoff,
    user_id_from_dify_key,
)

_URL = "https://www.mindspringedu.com/api/temp_images/dingtalk_abcd1234_1710000000.png?sig=aa&exp=1"
_SPEC = {"topic": "中国", "children": ["北京"]}


def test_user_id_from_dify_key() -> None:
    """Account ids ride on mg_user keys. Room and staff keys do not name one person."""
    assert user_id_from_dify_key("bayi_mg_user_1") == 1
    assert user_id_from_dify_key("prod_mg_user_7") == 7
    assert user_id_from_dify_key("mg_user_7") == 7
    assert user_id_from_dify_key("prod_mindmate_seminar_3_room") is None
    assert user_id_from_dify_key("mindbot_6_staff") is None
    assert user_id_from_dify_key("550e8400-e29b-41d4-a716-446655440000") is None


def test_embed_round_trip_carries_the_owner() -> None:
    """Every unresolved diagram carries its Dify user and, when present, the account id."""
    preview = f"![]({_URL})\n导图仅预览，未能自动保存到图库。"
    embedded = embed_home_library_handoff(
        preview,
        dify_user_key="bayi_mg_user_1",
        spec=_SPEC,
        diagram_type="circle_map",
        title="中国",
        language="zh",
    )
    assert "MG_HOME_SAVE:" in embedded
    cleaned, payload = take_home_library_handoff(embedded)
    assert payload is not None
    assert payload["spec"] == _SPEC
    assert payload["user_id"] == 1
    assert payload["dify_user_key"] == "bayi_mg_user_1"
    assert payload["diagram_type"] == "circle_map"
    assert "MG_HOME_SAVE:" not in cleaned
    assert "导图仅预览" in cleaned

    seminar = embed_home_library_handoff(
        preview,
        dify_user_key="prod_mindmate_seminar_3_room",
        spec=_SPEC,
        diagram_type="circle_map",
        title="中国",
        language="zh",
    )
    _, seminar_payload = take_home_library_handoff(seminar)
    assert seminar_payload is not None
    assert "user_id" not in seminar_payload
    assert seminar_payload["dify_user_key"] == "prod_mindmate_seminar_3_room"


def _user(user_id: int, organization_id: int) -> User:
    return User(
        id=user_id,
        phone="13800138000",
        email=None,
        password_hash="x",
        name="t",
        organization_id=organization_id,
    )


@pytest.mark.asyncio
async def test_apply_saves_for_the_carried_user() -> None:
    """The home server saves under the account named in the diagram."""
    preview = f"![]({_URL})\n导图仅预览，未能自动保存到图库。"
    embedded = embed_home_library_handoff(
        preview,
        dify_user_key="bayi_mg_user_7",
        spec=_SPEC,
        diagram_type="circle_map",
        title="中国",
        language="zh",
    )
    with (
        patch(
            "services.diagram.home_library_handoff.try_save_diagram_to_library",
            new=AsyncMock(return_value="11111111-1111-1111-1111-111111111111"),
        ) as save,
        patch(
            "services.diagram.home_library_handoff.store_generation_preview_outcome",
            new=AsyncMock(return_value=True),
        ) as stored,
    ):
        result = await apply_home_library_handoff(embedded, _user(7, 3))
    save.assert_awaited_once()
    assert save.await_args is not None
    assert save.await_args.args[0] == 7
    assert save.await_args.kwargs["organization_id"] == 3
    assert save.await_args.kwargs["spec"] == _SPEC
    assert save.await_args.kwargs["dify_user_key"] == "bayi_mg_user_7"
    stored.assert_awaited_once()
    assert stored.await_args is not None
    assert stored.await_args.kwargs["user_id"] == 7
    assert stored.await_args.args[0] == "abcd1234"
    assert "导图仅预览" not in result
    assert "![mg:11111111-1111-1111-1111-111111111111]" in result
    assert "MG_HOME_SAVE:" not in result


@pytest.mark.asyncio
async def test_apply_refuses_a_different_user() -> None:
    """A diagram named for user 7 is not filed into user 8's library."""
    preview = f"![]({_URL})\n导图仅预览，未能自动保存到图库。"
    embedded = embed_home_library_handoff(
        preview,
        dify_user_key="bayi_mg_user_7",
        spec=_SPEC,
        diagram_type="circle_map",
        title="中国",
        language="zh",
    )
    with patch(
        "services.diagram.home_library_handoff.try_save_diagram_to_library",
        new=AsyncMock(return_value="11111111-1111-1111-1111-111111111111"),
    ) as save:
        result = await apply_home_library_handoff(embedded, _user(8, 3))
    save.assert_not_awaited()
    assert "MG_HOME_SAVE:" not in result
    assert "导图仅预览" in result


@pytest.mark.asyncio
async def test_apply_seminar_saves_for_the_asker() -> None:
    """A seminar room key has no account id, so the person who asked owns the diagram."""
    preview = f"![]({_URL})\n导图仅预览，未能自动保存到图库。"
    embedded = embed_home_library_handoff(
        preview,
        dify_user_key="prod_mindmate_seminar_3_room",
        spec=_SPEC,
        diagram_type="circle_map",
        title="中国",
        language="zh",
    )
    with (
        patch(
            "services.diagram.home_library_handoff.try_save_diagram_to_library",
            new=AsyncMock(return_value="22222222-2222-2222-2222-222222222222"),
        ) as save,
        patch(
            "services.diagram.home_library_handoff.store_generation_preview_outcome",
            new=AsyncMock(return_value=True),
        ),
    ):
        result = await apply_home_library_handoff(
            embedded,
            actor_user_id=4,
            organization_id=3,
        )
    save.assert_awaited_once()
    assert save.await_args is not None
    assert save.await_args.args[0] == 4
    assert "![mg:22222222-2222-2222-2222-222222222222]" in result


@pytest.mark.asyncio
async def test_apply_without_user_strips_the_block() -> None:
    """A reply with no session still must not show the spec block."""
    preview = f"![]({_URL})"
    embedded = embed_home_library_handoff(
        preview,
        dify_user_key="bayi_mg_user_1",
        spec=_SPEC,
        diagram_type="circle_map",
        title="中国",
        language="zh",
    )
    result = await apply_home_library_handoff(embedded, None)
    assert "MG_HOME_SAVE:" not in result
    assert _URL in result


def test_hold_waits_for_the_end_marker() -> None:
    """A handoff split across chunks is not forwarded early."""
    hold = HomeLibraryHandoffHold()
    preview = f"![]({_URL})\nnotice\n"
    embedded = embed_home_library_handoff(
        preview,
        dify_user_key="bayi_mg_user_1",
        spec=_SPEC,
        diagram_type="circle_map",
        title="中国",
        language="zh",
    )
    head, _, tail = embedded.partition("MG_HOME_SAVE:")
    held = hold.feed(head + "MG_HOME_SAVE:")
    assert not held
    assert hold.feed(tail) == [embedded]
    assert hold.flush() == ""


@pytest.mark.asyncio
async def test_apply_drops_a_dangling_block() -> None:
    """An unfinished handoff must not leave the spec in the visible reply."""
    preview = f"![]({_URL})\nnotice"
    dangling = f"{preview}\nMG_HOME_SAVE:aaaa"
    result = await apply_home_library_handoff(dangling, _user(1, 1))
    assert result == preview
    assert "MG_HOME_SAVE:" not in result
