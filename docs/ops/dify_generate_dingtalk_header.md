# Dify `generate_dingtalk` identity (library save)

**English** · [中文](../zh/ops/dify_generate_dingtalk_header.md)

`POST /api/generate_dingtalk` is called by a Dify HTTP tool without browser cookies. MindGraph still needs a user to save the diagram into the library (图库) and return `![mg:uuid](…)` for “Edit in canvas”.

## Recommended tool wiring

Pass at least one of:

| Field | Suggested Dify value | Notes |
|-------|----------------------|--------|
| Header `X-MG-Dify-User` | `{{inputs.mg_dify_user}}` or `{{sys.user_id}}` | Highest priority |
| Body `mg_dify_user` / `dify_user_id` | `{{inputs.mg_dify_user}}` | MindMate SSE injects `inputs.mg_dify_user` |
| Body `conversation_id` / `mg_conversation_id` | `{{sys.conversation_id}}` | Session registry bridge when the user key is omitted |

Web MindMate (logged in) also registers a short-lived Redis generation session keyed by conversation / Dify user so library save can succeed even if the tool forgets the header.

## Resolution order

1. JWT / API key on the HTTP request (direct callers)
2. `X-MG-Dify-User`, then body `dify_user_id` / `mg_dify_user`
3. Generation session registry (`conversation_id` / Dify key)
4. DingTalk bind table for `mindbot_{org}_{staff}` keys

## Preview-only replies

When identity cannot be resolved, the API still returns a temp PNG plus a short end-user notice (MindMate / guest / DingTalk wording). Ops-oriented `X-MG-Dify-User` text is not embedded in chat replies; check server logs (`Library save skipped reason=no_user`) when debugging tool config.

See also: [identity unification](../architecture/identity_unification.md).
