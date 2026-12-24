# Identity unification (MindGraph ↔ Dify ↔ DingTalk)

**English** · [中文](../zh/architecture/identity_unification.md)

How MindGraph tracks one teacher across web MindMate, Chrome extension, DingTalk MindBot, and diagram library saves.

## Canonical identity

| Layer | Identifier | Purpose |
|-------|------------|---------|
| **MindGraph account** | `users.id` (integer PK) | Diagram ownership, auth, admin analytics |
| **Web MindMate (Dify)** | `{prefix}_mg_user_{pk}`, legacy `mg_user_{pk}`, or Bayi UUID in `users.phone` | Dify API `user` for browser/PWA/extension chat |
| **DingTalk MindBot (Dify)** | `mindbot_{org_id}_{dingtalk_staff_id}` | Dify API `user` per bound staff; group chats scope per member |
| **Cross-org DingTalk groups** | `mindbot_{org_id}_unknown` | Shared Dify user for LWCP / cross-org group threads |

OAuth QR login (WeChat/DingTalk) and **MindBot account bind** are separate flows. Both resolve to the same `users.id` once the teacher is logged in and bound.

`MINDMATE_DIFY_USER_PREFIX` is required (lowercase letters, digits, and single underscores, 1–32). New chats use `{prefix}_mg_user_{pk}`. On a Bayi install, accounts that are not vendor UUIDs use `bayi_mg_user_{pk}`, so a school server that shares the prefix `prod` is not billed as that id on production. The history list still queries `mg_user_{pk}` and, on Bayi, the previous `{prefix}_mg_user_{pk}` threads. Each developer sets their own `dev_<name>` (`dev_roy`, `dev_alice`) and does not copy someone else's. A school install uses a stable name such as `bayi`, not a `dev_` name. Leave the value unchanged after chats exist under it. Bayi vendor UUIDs are not prefixed. Library save accepts `mg_user_{pk}` and this install's prefixed form, and rejects another install's prefix.

When `/api/generate_dingtalk` cannot resolve that key, the HTTP body carries a home-library handoff: the Dify user key, the numeric account id when the key ends in `mg_user_<id>`, and the diagram spec. Web MindMate, seminar, and MindBot on the server that owns the person remove the block before it is shown and save the diagram there. A carried account id is saved only for that account. A seminar room id or a MindBot staff id has no account number, so the person whose turn it is owns the diagram. No extra Dify workflow variable is required. The HTTP node already sends `dify_user_id` from `{{sys.user_id}}`.

## Binding table

`dingtalk_staff_links`: one MindGraph user ↔ one DingTalk `senderStaffId` per organization.

- Mint bind/unbind codes on web; MindBot claims via [`dingtalk_bind_service.py`](../../services/auth/dingtalk_bind_service.py).
- On successful bind, historical `mindbot_usage_events.linked_user_id` rows are backfilled for that staff.

## Unified conversation list

[`unified_conversations.py`](../../services/dify/unified_conversations.py) merges:

- Web MindMate threads (`channel: web`)
- Bound MindBot threads (`channel: mindbot`), including historical staff IDs after rebind
- Cross-org group threads only when the current Dify app still lists them. Export still adds usage-only threads the live inbox leaves out.

Each list row carries `dify_user`, `server`, and `mindbot_config_id` for message/delete/rename routing.

**Not included** in per-user inbox: unbound MindBot staff (by design). Org export/admin views use `include_unbound=True`.

## Generation session registry

When MindMate or MindBot opens a Dify chat, MindGraph records in Redis (~`GEN_SESSION_TTL_SECONDS`, default 600):

- `conversation_id` → `{ user_id, dify_user_id, channel, organization_id }`
- `dify_user_id` → same payload

`/api/generate_dingtalk` (Dify HTTP tool, no browser cookies) resolves library save via:

1. JWT / API token (direct callers)
2. Header `X-MG-Dify-User`, then body `dify_user_id` / `mg_dify_user` (DingTalk bind for `mindbot_*`)
3. Session registry lookup by `conversation_id` / `mg_conversation_id` / Dify key
4. Solo recent MindBot session fallback (MindBot-only)

See [`docs/ops/dify_generate_dingtalk_header.md`](../ops/dify_generate_dingtalk_header.md).

## Diagram provenance

`diagrams` optional columns (nullable for legacy rows):

- `source_channel` — e.g. `mindgraph`, `mindmate`, `dingtalk`, `chrome_extension`
- `conversation_id` — Dify conversation when saved from chat tool flow
- `dify_user_key` — Dify `user` string at save time

Authoritative owner remains `diagrams.user_id`.

## Pinned conversations

`pinned_conversations` stores optional routing metadata (`dify_user`, `channel`, `server`, `mindbot_config_id`) so pinned MindBot threads remain openable when they scroll off the merged list page.

## Chrome extension

Uses the same `mg_user_{pk}` via Bearer auth. Fetches unified history from `GET /api/dify/conversations` and loads messages with Dify routing query params. Continues a selected MindBot thread using that row's `dify_user` for streaming.

## API client source (`X-MG-Client`)

mgat_ clients send `X-MG-Client` (`chrome-extension`, `edge-extension`, `openclaw`, `workbuddy`, `file-reader`). The server sanitizes the label, binds it on `request.state.mg_client`, emits `[TokenAudit]` lines, and records `client_source` on Redis activity sessions / history (admin realtime). Browser JWT sessions bind as `web`. See [`utils/auth/mg_client.py`](../../utils/auth/mg_client.py).

## Related docs

- [DingTalk account binding](dingtalk_account_binding.md)
- [MindBot tool ingress](mindbot_tool_ingress.md)
- [generate_dingtalk ops](../ops/dify_generate_dingtalk_header.md)
