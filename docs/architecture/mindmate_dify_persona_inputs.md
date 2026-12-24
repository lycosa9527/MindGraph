# MindMate — Dify persona inputs

**English** · [中文](../zh/architecture/mindmate_dify_persona_inputs.md)

School persona lives on the organization row. One shared Dify chatflow receives the persona Start variables and the output-language pair on every chat. Conversation remap and API-key cutover stay parked.

Dify Start-node variables sent by MindGraph: `mg_agent_name`, `mg_agent_alias`, `mg_school_name`, plus the output-language pair below. Do not send `mg_school_blurb`. The two school clones (`远二启慧星`, `八一思行者`) only differ by `env.name` (formal name plus 小名) and `env.school`. `env.strategictools` and `env.visualizationtools` stay on the workflow. Extra `inputs` keys are ignored by clone apps that have no Start vars.

## What we send

| Dify Start variable | Source | 体验版 | Paid school version |
|---------------------|--------|------------------------------------------|------------|
| `mg_agent_name` | `mindmate_agent_name` | `"MindMate"` | saved name |
| `mg_agent_alias` | `mindmate_agent_alias` | `"MindMate"` | saved alias, else agent name |
| `mg_school_name` | `display_name` or `name` | always school name | same |

Gate: [`organization_is_privatized`](../../utils/auth/org_privatization.py) reads only the effective school version. 体验版, including an expired subscription, sends `MindMate`. 基础教研版, 标准教研版, and 校本共建版 send the saved name and alias. Agent name, avatar, and Dify credentials do not decide the gate.

Keep existing `mg_dify_user` / `mg_conversation_id`. Overwrite the persona keys and the output-language name after MindBot `dify_inputs_json` and after any browser `inputs`.

## Output language

| Dify Start variable | Value |
|---------------------|--------|
| `mg_output_language_name` | English name from the registry (`English`, `Traditional Chinese`, …) |

Source is the signed-in user: `prompt_language`, or the interface language when `match_prompt_to_ui` is on (`zh-tw` maps to `zh-hant`). Overseas accounts never receive Simplified Chinese; `zh` is sent as `Traditional Chinese`. Web chat, the canvas panel (including 讲给学生), and seminar (the sender) send the account's name; a caller without a user drops the key so the chatflow follows the question. MindBot serves mainland DingTalk schools and always sends `Simplified Chinese`, linked or not. The registry code `mg_output_language` is retired and never sent; the Start node should not declare it. Reply text streams through unchanged: the chatflow must read `mg_output_language_name` in its system prompt. Converting streamed chunks one at a time breaks words that span a chunk boundary. The chatflow's HTTP Request node passes the same name as `language` to `/api/generate_dingtalk`; the endpoint maps English names to registry codes and treats blank as `zh`. Dify calls it with an API key, so the endpoint loads the resolved account and applies its overseas rule to the diagram text and the saved title.

Canvas MindMate sends one more Start variable, `mg_diagram`, only when the side panel **图示信息** control is **包括**. The value is the typed diagram brief, capped at 48,000 characters and cut on a whole line. The chat `query` stays the teacher's sentence. Full-page MindMate and **不包括** omit the key. The chatflow Start node needs an optional paragraph variable named `mg_diagram`, and the system prompt reads `{{#mg_diagram#}}`. A required variable makes those omitted turns fail. Until the variable exists, Dify ignores the extra key.

```mermaid
flowchart LR
  Admin[Admin MindMate tab] --> Org[(organizations)]
  Org --> Helper[org_dify_inputs]
  Helper --> Web[sse_streaming]
  Helper --> Bot[MindBot callback]
  Helper --> Collab[collab dify_stream]
```

## Schema + admin

Alembic [`rev_0137`](../../alembic/versions/rev_0137_organization_mindmate_agent_alias.py):

- `organizations.mindmate_agent_alias` — `String(10)`, nullable

Wired on [`Organization`](../../models/domain/auth.py). Save/list through [`organization_mindmate_branding.py`](../../routers/auth/admin/organization_mindmate_branding.py). The update gate in [`organizations.py`](../../routers/auth/admin/organizations.py) includes the alias.

组织管理 → 编辑 → MindMate鉴权 ([`AdminSchoolDifySettings.vue`](../../frontend/src/components/admin/AdminSchoolDifySettings.vue)) sets 智能体名称, 智能体别名, 学校名称 (`display_name`), and the avatar. School name is the same column as 常规 tab 「更改组织名字」. i18n keys live in [`zh/admin.ts`](../../frontend/src/locales/messages/zh/admin.ts) and [`en/admin.ts`](../../frontend/src/locales/messages/en/admin.ts); other locales were filled from English.

Chat paths load the organization row. The Redis org cache ([`redis_org_cache.py`](../../services/redis/cache/redis_org_cache.py)) also stores the alias and avatar so a later cache read does not drop them. A hash written before that field existed is a cache miss and is reloaded. Persona injection loads the organization row directly.

## Inject helper

[`services/dify/org_dify_inputs.py`](../../services/dify/org_dify_inputs.py): `persona_inputs_for_org`, `apply_persona_inputs`, `apply_persona_inputs_for_organization_id`.

Merged after `mg_dify_user` / `mg_conversation_id` in:

- [`routers/api/sse_streaming.py`](../../routers/api/sse_streaming.py)
- [`services/mindbot/pipeline/callback.py`](../../services/mindbot/pipeline/callback.py)
- [`services/features/mindmate_seminar/dify_stream.py`](../../services/features/mindmate_seminar/dify_stream.py)

Org-linked MindBot turns open the Dify client with [`resolve_mindmate_dify_client`](../../services/dify/org_mindmate_client.py), the same live resolver as web chat (active server, failover, org timeout). A bot set to custom Dify keeps its own URL and key, and still receives the persona keys and, when a MindGraph user is linked, the output-language pair.

Login and `/me` omit the saved name and avatar for 体验版, so the sidebar, MindMate page, and ribbon show MindMate. Chat inputs still come from the server, not the browser.

## Checklist

- [x] Alembic 0137 + `Organization.mindmate_agent_alias` (≤10). No blurb column.
- [x] Save/list/i18n + MindMate鉴权 fields: agent name, alias, school name, avatar
- [x] `org_dify_inputs` helper; inject sse_streaming, MindBot callback, collab stream
- [x] Unit tests for defaults (MindMate vs privatized) and inputs merge

## Parked (not this slice)

- Dify Docker conversation remap (old `conversation_id`s onto the unified app **before** any mass key cutover)
- Mass `DIFY_API_KEY` / org key cutover
- Editing Dify YAML in this repo
