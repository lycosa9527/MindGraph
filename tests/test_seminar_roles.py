"""Seminar role labels and the read-only check for 观摩学习."""

from __future__ import annotations

from services.features.mindmate_seminar.seminar_roles import (
    SEMINAR_ROLE_LEADER,
    SEMINAR_ROLE_OBSERVER,
    SEMINAR_ROLE_UNASSIGNED,
    effective_seminar_role,
    seminar_role_is_readonly,
)


def test_invite_code_unassigned_seat_is_observer() -> None:
    """A room-code seat stored as none is shown and enforced as 观摩学习."""
    assert effective_seminar_role(SEMINAR_ROLE_UNASSIGNED, invited=True) == SEMINAR_ROLE_OBSERVER
    assert seminar_role_is_readonly(SEMINAR_ROLE_UNASSIGNED, invited=True) is True


def test_open_school_walk_in_stays_unassigned() -> None:
    """Attendance in an open school room does not become read-only."""
    assert effective_seminar_role(SEMINAR_ROLE_UNASSIGNED, invited=False) == SEMINAR_ROLE_UNASSIGNED
    assert seminar_role_is_readonly(SEMINAR_ROLE_UNASSIGNED, invited=False) is False


def test_explicit_observer_is_readonly() -> None:
    """A seat saved as 观摩学习 cannot send, in an open room or a closed one."""
    assert seminar_role_is_readonly(SEMINAR_ROLE_OBSERVER, invited=True) is True
    assert seminar_role_is_readonly(SEMINAR_ROLE_OBSERVER, invited=False) is True


def test_speaking_roles_stay_writable() -> None:
    """Leader and free-text roles keep the composer."""
    assert seminar_role_is_readonly(SEMINAR_ROLE_LEADER, invited=True) is False
    assert seminar_role_is_readonly("记录员", invited=True) is False
    assert effective_seminar_role("记录员", invited=True) == "记录员"
