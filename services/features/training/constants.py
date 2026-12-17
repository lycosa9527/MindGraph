"""
Constants for org training follow.

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

from typing import Final

STATE_LIVE: Final[str] = "live"
STATE_PAUSED: Final[str] = "paused"
STATE_ENDED: Final[str] = "ended"
STATE_NONE: Final[str] = "none"

ACTIVE_STATES: frozenset[str] = frozenset({STATE_LIVE, STATE_PAUSED})

SESSION_HARD_TTL_SECONDS: Final[int] = 4 * 60 * 60
TOMBSTONE_TTL_SECONDS: Final[int] = 60
INSTRUCTOR_HEARTBEAT_STALE_SECONDS: Final[int] = 3 * 60
ACTIVITY_TTL_SECONDS: Final[int] = 45
STEER_MIN_INTERVAL_SECONDS: Final[float] = 0.5
ROSTER_PAGE_MAX: Final[int] = 50

ORG_SESSION_KEY: Final[str] = "training:org:{org_id}"
INSTRUCTOR_KEY_PREFIX: Final[str] = "training:instructor:"
INSTRUCTOR_KEY: Final[str] = INSTRUCTOR_KEY_PREFIX + "{user_id}"
RECONCILE_KEY: Final[str] = "training:org:{org_id}:reconcile:{session_id}"
RECONCILE_GATE_SECONDS: Final[int] = 30
ACTIVITY_KEY: Final[str] = "training:org:{org_id}:activity"
ACTIVITY_SSE_KEY: Final[str] = "training:org:{org_id}:activity_sse"
ACTIVITY_SUMMARY_KEY: Final[str] = "training:org:{org_id}:activity_summary"
ACTIVITY_SSE_MIN_SECONDS: Final[int] = 1
ACTIVITY_SUMMARY_TTL_SECONDS: Final[int] = 3
EVENTS_CHANNEL: Final[str] = "training:org:{org_id}:events"
LAN_USER_CHANNEL: Final[str] = "training:user:{user_id}:lan"
WAKE_USER_CHANNEL: Final[str] = "training_remote:user:{user_id}:wake"
WAKE_ORG_CHANNEL: Final[str] = "training_remote:org:{org_id}:wake"
WAKE_CHANNEL_PATTERN: Final[str] = "training_remote:*:wake"
SNAPSHOT_TYPE: Final[str] = "training_snapshot"

GENERATE_STATES: frozenset[str] = frozenset({"idle", "generating", "done"})
