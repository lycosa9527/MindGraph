"""Invitation-code helpers used by mainland school sign-up."""

import pytest
from pydantic import ValidationError

from models.requests.requests_auth import RegisterRequest
from utils.invitations import generate_invitation_code, invitation_code_is_valid, normalize_invitation_code


def test_generated_invitation_code_can_be_used_to_register() -> None:
    """A freshly minted school code matches the public signup format."""
    minted = generate_invitation_code()
    assert invitation_code_is_valid(minted)
    assert not invitation_code_is_valid("BAYI2024")


def test_invitation_code_normalizes_spaces_and_dashes() -> None:
    """Pasted codes with spaces or a lookalike dash still match XXX-XXX."""
    assert normalize_invitation_code("  abc – 234 ") == "ABC-234"
    assert normalize_invitation_code("wxyz-ab c12") == "WXYZ-ABC12"


def test_register_request_keeps_name_and_phone_fields() -> None:
    """The form posts name and phone; spaces and a country code are normalized."""
    body = RegisterRequest(
        phone="86 138 1234 5678",
        password="Teacher-pass-99",
        name="  张伟  ",
        invitation_code="abc-234",
        captcha="AB3D",
        captcha_id="uuid-captcha-session",
    )
    assert body.phone == "13812345678"
    assert body.name == "张伟"


def test_register_request_rejects_a_name_that_is_a_phone_number() -> None:
    """A phone number pasted into the name box is not stored as the display name."""
    with pytest.raises(ValidationError):
        RegisterRequest(
            phone="13812345678",
            password="Teacher-pass-99",
            name="13812345678",
            invitation_code="abc-234",
            captcha="AB3D",
            captcha_id="uuid-captcha-session",
        )
