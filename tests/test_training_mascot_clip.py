"""Slide mascot clips stay on Wan 3.0, never the prime snapshot, and on a green screen."""

from types import SimpleNamespace
from typing import cast

import pytest
from fastapi import HTTPException

from models.domain.auth import User
from routers.api.training_mascot_routes import MascotClipBody, start_mascot_clip
from scripts.desktop_pet.mascots import GREEN_SCREEN
from scripts.training_roles.wan_client import WAN3_VIDEO, WAN3_VIDEO_PRIME
from services.features.training.mascot_clip import CLIP_MODEL, build_clip_prompt


def test_clip_model_is_wan3_not_prime() -> None:
    """The slide take calls wan3.0-video and refuses the prime snapshot."""
    assert CLIP_MODEL == WAN3_VIDEO
    assert CLIP_MODEL != WAN3_VIDEO_PRIME
    assert CLIP_MODEL == "wan3.0-video"


def test_prompt_keeps_the_script_on_solid_green() -> None:
    """The pasted action stays, and the screen is solid green through the last frame."""
    text = build_clip_prompt("schnauzer", "端着咖啡  转一圈")
    assert "端着咖啡 转一圈" in text
    assert text.endswith(GREEN_SCREEN)
    assert "#00FF00" in text


def test_unknown_mascot_is_rejected() -> None:
    """Only the five house characters can be asked to perform."""
    with pytest.raises(ValueError, match="unknown_mascot"):
        build_clip_prompt("dog", "跑两步")


@pytest.mark.asyncio
async def test_start_mascot_clip_is_superadmin_only() -> None:
    """Teachers do not start a mascot take."""
    user = cast(User, SimpleNamespace(id=1, role="teacher"))
    body = MascotClipBody(
        course_id="6f2a1c90-db01-4000-8000-00000000db01",
        mascot="black",
        script="转一圈",
    )
    with pytest.raises(HTTPException) as caught:
        await start_mascot_clip(body, user)
    assert caught.value.status_code == 403
