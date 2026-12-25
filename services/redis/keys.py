"""Central registry of all Redis key patterns and TTL constants for MindGraph.

Every Redis key pattern and TTL used across the codebase is defined here as a
single source of truth.  All cache modules import their constants from this
file instead of defining them locally.

Key patterns use ``str.format_map`` / ``.format(**kwargs)`` style placeholders
so callers can substitute concrete values:

    key = keys.USER_BY_ID.format(user_id=42)

Copyright 2024-2025 北京思源智教科技有限公司 (Beijing Siyuan Zhijiao Technology Co., Ltd.)
All Rights Reserved
Proprietary License
"""

import os

# ---------------------------------------------------------------------------
# User cache  (redis_user_cache.py)
# ---------------------------------------------------------------------------
USER_BY_ID = "user:{user_id}"
USER_BY_PHONE = "user:phone:{phone}"
USER_BY_EMAIL = "user:email:{email}"
TTL_USER = 86_400  # 24 h

# ---------------------------------------------------------------------------
# Org cache  (redis_org_cache.py)
# ---------------------------------------------------------------------------
ORG_BY_ID = "org:{org_id}"
ORG_BY_CODE = "org:code:{code}"
ORG_BY_INVITE = "org:invite:{invite_code}"
TTL_ORG = 86_400  # 24 h

# ---------------------------------------------------------------------------
# User API token cache  (redis_user_token_cache.py) — OpenClaw mgat_ tokens
# ---------------------------------------------------------------------------
USER_TOKEN_BY_HASH = "usertoken:hash:{hash}"
TTL_USER_TOKEN = 300  # 5 min; bounds how long a revoked token can survive a read/revoke race

# ---------------------------------------------------------------------------
# Diagram cache  (_redis_diagram_cache_helpers.py / redis_diagram_cache.py)
# ---------------------------------------------------------------------------
DIAGRAM = "diagram:{user_id}:{diagram_id}"
DIAGRAMS_USER_LIST = "diagrams:user:{user_id}:list"
DIAGRAMS_USER_LIST_GEN = "diagrams:user:{user_id}:list:gen"
TTL_DIAGRAM = int(os.getenv("DIAGRAM_CACHE_TTL", "604800"))  # 7 d default

# ---------------------------------------------------------------------------
# Showcase cache  (redis_showcase_cache.py)
# ---------------------------------------------------------------------------
SHOWCASE_VERSION = "showcase:version"
SHOWCASE_LIST = "showcase:list:{hash16}:v{version}"
SHOWCASE_POST = "showcase:post:{post_id}"
SHOWCASE_META = "showcase:meta"
SHOWCASE_PENDING_COUNT = "showcase:pending_count"
SHOWCASE_UPLOAD_GRANT = "showcase:upload_grant:{user_id}:{post_id}:{role}"
TTL_SHOWCASE_LIST = 60
TTL_SHOWCASE_POST = 300
TTL_SHOWCASE_VERSION = 86_400
TTL_SHOWCASE_META = 300
TTL_SHOWCASE_PENDING = 60
# Upload grant TTL follows COS_SHOWCASE_PRESIGN_PUT_TTL at runtime (default 900)

# ---------------------------------------------------------------------------
# Feature org access cache  (redis_feature_org_access_cache.py)
# ---------------------------------------------------------------------------
FEATURE_ORG_ACCESS = "cache:feature_org_access:v1"
TTL_FEATURE_ACCESS = 86_400

# ---------------------------------------------------------------------------
# Runtime .env reload fan-out  (env_reload_fanout.py)
# ---------------------------------------------------------------------------
ENV_RELOAD_CHANNEL = "mg:env:reload"

# ---------------------------------------------------------------------------
# Dify dual-server health  (redis_dify_server_health_cache.py)
# ---------------------------------------------------------------------------
# Shared by every school. MindMate sends the school on the request.
DIFY_URL_HEALTH = "dify:health:url:{url_hash}"
DIFY_HEALTH_POLLER_LOCK = "dify:health:poller:lock"
# Must outlive DIFY_HEALTH_POLL_INTERVAL_SECONDS and default max-age (poll*4+60).
TTL_DIFY_URL_HEALTH = 900  # safety net; poller refreshes every ~120 s by default
TTL_DIFY_HEALTH_POLLER_LOCK = 300  # must exceed worst-case probe cycle duration

# ---------------------------------------------------------------------------
# MindMate conversation list  (redis_dify_conversation_list_cache.py)
# Merged web + MindBot catalog. TTL 0 disables the cache.
# ---------------------------------------------------------------------------
DIFY_CONVERSATION_LIST = "dify:conversations:user:{user_id}"
DIFY_CONVERSATION_LIST_GEN = "dify:conversations:user:{user_id}:gen"
TTL_DIFY_CONVERSATION_LIST = int(os.getenv("DIFY_CONVERSATION_LIST_CACHE_TTL", "45"))
TTL_DIFY_CONVERSATION_LIST_GEN = max(TTL_DIFY_CONVERSATION_LIST * 4, 300)

# ---------------------------------------------------------------------------
# Cache loader lock  (redis_cache_loader.py)
# ---------------------------------------------------------------------------
CACHE_LOADER_LOCK = "cache:loader:lock"
TTL_CACHE_LOADER_LOCK = 300

# ---------------------------------------------------------------------------
# Session / tokens  (redis_session_manager.py)
# ---------------------------------------------------------------------------
SESSION_USER = "session:user:{user_id}"  # legacy single-session
SESSION_USER_SET = "session:user:set:{user_id}"  # multi-session set
SESSION_INVALIDATED = "session_invalidated:{user_id}:{token_hash}"
SESSION_EVICTED_DEVICE = "session:evicted_device:{user_id}:{device_hash}"
REFRESH_TOKEN = "refresh:{user_id}:{token_hash}"
REFRESH_USER_SET = "refresh:user:{user_id}"
REFRESH_LOOKUP = "refresh:lookup:{token_hash}"
REFRESH_REUSE_MARKER = "refresh:reuse:{token_hash}"
# Keep in sync with utils.auth.config ACCESS_TOKEN_EXPIRY_MINUTES (JWT_EXPIRY_HOURS legacy).
_RAW_ACCESS_MINUTES = os.getenv("ACCESS_TOKEN_EXPIRY_MINUTES", "").strip()
_RAW_JWT_HOURS = os.getenv("JWT_EXPIRY_HOURS", "").strip()
if _RAW_ACCESS_MINUTES:
    ACCESS_TOKEN_EXPIRY_MINUTES = int(_RAW_ACCESS_MINUTES)
elif _RAW_JWT_HOURS:
    ACCESS_TOKEN_EXPIRY_MINUTES = int(_RAW_JWT_HOURS) * 60
else:
    ACCESS_TOKEN_EXPIRY_MINUTES = 60
TTL_ACCESS_SESSION = ACCESS_TOKEN_EXPIRY_MINUTES * 60  # default 3600 s
TTL_REFRESH_TOKEN = int(os.getenv("REFRESH_TOKEN_EXPIRY_DAYS", "7")) * 86_400  # default 604800 s

# ---------------------------------------------------------------------------
# VPN / CN transition geo baseline  (vpn_geo_enforcement.py)
# ---------------------------------------------------------------------------
GEO_VPN_LOGIN_CC = "geo:login_cc:{user_id}"
GEO_VPN_LAST_IP = "geo:last_ip:{user_id}"
TTL_GEO_VPN = TTL_ACCESS_SESSION

# ---------------------------------------------------------------------------
# Rate limiting  (redis_rate_limiter.py)
# ---------------------------------------------------------------------------
RATE_KEY = "rate:{category}:{identifier}"
TTL_RATE_DEFAULT = int(os.getenv("RATE_LIMIT_DEFAULT_WINDOW_MINUTES", "15")) * 60  # default 900 s

# ---------------------------------------------------------------------------
# Token usage buffer  (redis_token_buffer.py)
# ---------------------------------------------------------------------------
TOKENS_STREAM = "tokens:stream"
TOKENS_STATS = "tokens:stats"
TOKENS_DEAD_LETTER = "tokens:stream:dead"
# No TTL — stream is consumed by background worker; dead letters are capped by MAXLEN

# Per-user daily token cap enforcement (redis_user_daily_token.py)
USER_DAILY_TOKENS = "tokens:daily:user:{user_id}:{beijing_date}"
TTL_USER_DAILY_TOKENS = 90_000  # 25 h — covers Beijing midnight rollover

# ---------------------------------------------------------------------------
# Distributed locks  (redis_distributed_lock.py)
# ---------------------------------------------------------------------------
LOCK = "lock:{resource}"
LOCK_LAUNCH_COMPLETE = "lock:mindgraph:lifespan:launch_complete"
LOCK_PERF_SAMPLE = "lock:mindgraph:perf_sample:{host}"
TTL_LOCK_DEFAULT = 10
TTL_LOCK_LAUNCH_COMPLETE = 120

# ---------------------------------------------------------------------------
# Activity tracker  (redis_activity_tracker.py)
# ---------------------------------------------------------------------------
ACTIVITY_SESSION = "activity:session:{session_id}"
ACTIVITY_USER = "activity:user:{user_id}"
ACTIVITY_HISTORY = "activity:history"
TTL_ACTIVITY_SESSION = 1_800  # 30 min; history has no TTL (LTRIMmed)

# SCAN match patterns — derived from the key templates so they stay in sync.
ACTIVITY_SESSION_PATTERN = "activity:session:*"
ACTIVITY_USER_PATTERN = "activity:user:*"

# ---------------------------------------------------------------------------
# SMS verification  (redis_sms_storage.py)
# ---------------------------------------------------------------------------
SMS_VERIFY = "sms:verify:{purpose}:{phone}"
TTL_SMS = 300

# ---------------------------------------------------------------------------
# Email verification  (redis_email_storage.py)
# ---------------------------------------------------------------------------
EMAIL_VERIFY = "email:verify:{purpose}:{email}"
TTL_EMAIL = 600

# ---------------------------------------------------------------------------
# Bayi SSO tokens  (redis_bayi_token.py)
# ---------------------------------------------------------------------------
BAYI_TOKEN_USED = "bayi:token:used:{sha256}"
TTL_BAYI_TOKEN = 300

# ---------------------------------------------------------------------------
# Document Summary (doc_summary lite) — extracted markdown cache
# ---------------------------------------------------------------------------
DOC_SUMMARY_PKG_STATUS = "doc_summary:pkg:{package_id}:status"
DOC_SUMMARY_PKG_TEXT = "doc_summary:pkg:{package_id}:text:{object_id}"
TTL_DOC_SUMMARY_STATUS = 3_600  # 1 h
TTL_DOC_SUMMARY_TEXT = 86_400  # 24 h

MINDBOT_STREAMING_HOUR_MAX = "admin:mindbot:streaming_max:{hour_utc}"
# Keep keys a bit past 24h so rolling MGET of the last 24 hour buckets is safe.
TTL_MINDBOT_STREAMING_HOUR_MAX = 100_800
MINDMATE_STREAMING_HOUR_MAX = "admin:mindmate:streaming_max:{hour_utc}"
TTL_MINDMATE_STREAMING_HOUR_MAX = 100_800

# ---------------------------------------------------------------------------
# Office / embed session handoff (mgat_ → browser cookies)
# ---------------------------------------------------------------------------
EMBED_SESSION_HANDOFF = "auth:embed:handoff:{code}"
TTL_EMBED_SESSION_HANDOFF = 60

# ---------------------------------------------------------------------------
# Org-scoped generation result cache  (generation_result_cache.py)
# Exact-match landing/fresh diagram specs. TTL 0 disables the cache.
# ---------------------------------------------------------------------------
GEN_RESULT = "gen:result:{org_id}:{fingerprint}"
GEN_RESULT_LOCK = "gen:lock:{org_id}:{fingerprint}"
ORG_LLM_RESULT = "orgllm:{ns}:{org_id}:{fingerprint}"
ORG_LLM_LOCK = "orgllm:lock:{ns}:{org_id}:{fingerprint}"
TTL_GEN_RESULT = int(os.getenv("GEN_RESULT_CACHE_TTL", "7200"))  # 2 h; 0 disables
TTL_GEN_RESULT_LOCK = int(os.getenv("GEN_RESULT_CACHE_LOCK_TTL", "180"))
GEN_RESULT_WAIT_TIMEOUT = float(os.getenv("GEN_RESULT_CACHE_WAIT_TIMEOUT", "150"))
GEN_RESULT_POLL_INTERVAL = float(os.getenv("GEN_RESULT_CACHE_POLL_INTERVAL", "0.25"))

# ---------------------------------------------------------------------------
# Live PostgreSQL restore gate  (db_restore_gate.py)
# ---------------------------------------------------------------------------
DB_RESTORE_IN_PROGRESS = "db:restore:in_progress"
TTL_DB_RESTORE_IN_PROGRESS = 7_200  # 2 h; covers pg_restore timeout plus Alembic
