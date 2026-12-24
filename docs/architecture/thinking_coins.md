# Thinking Coins (思维币)

**English** · [中文](../zh/architecture/thinking_coins.md)

Production economy for **all members of trial-tier organizations** when `FEATURE_THINKING_COINS=true`.

## Eligibility

- Feature flag: `FEATURE_THINKING_COINS` (default off)
- User must belong to an organization (`organization_id` matches org)
- Org effective tier: trial (`SCHOOL_TIER_TRIAL`)
- Role-agnostic: teacher, school admin, platform roles, and other org members on trial all qualify

## Architecture

```mermaid
flowchart LR
  action[UserAction] --> hub[event_hub.py]
  hub --> wallet[(PostgreSQL wallet)]
  hub --> footer[API/SSE footer]
  footer --> fe[useThinkingCoinSync]
```

- **Awaited path:** LLM pre-flight, post-success debit, client-event earn when the HTTP/SSE response must include balance.
- **Async path:** structured mutation audit logs via `asyncio.create_task` (never blocks callers).

## Daily login coins (no rollover)

- Daily check-in (`daily_checkin`) credits go into a **daily bucket** (`thinking_coin_wallets.daily_balance`).
- Unused daily login coins **expire at Beijing midnight** (lazy expiry on wallet read / credit / debit).
- Spend order: daily bucket first, then persistent balance (signup grant, task rewards, etc.).
- Ledger reason for expiry: `daily_expire`.
- Other earn sources remain persistent and do not expire overnight.

## Billing rules

Costs follow recorded token usage. Admin knobs still set the three published prices.

| Tier | Default cost | Typical tokens | Request types |
|------|--------------|----------------|---------------|
| Canvas / light | 4 | under ~1.5k | autocomplete, ai_brainstorm, canvas_translate, canvas_asr, canvas_live_translate, canvas_vision, kitty_asr, kitty_tts, mindmap_node_image, relationship_labels, inline_recommendations, thinkguide, t2i_generation, knowledge_ocr, knowledge_embed, knowledge_wiki, reply_docx_title, course_voiceover, zhihui_teacher_tts |
| Standard turn | 6 | ~2k–7k | mindmate, kitty_agent_loop, one_sentence_chat, voice_omni, mindmap_node_explain, diagram_optimize, voice_notes_asr, showcase copy, teaching_design_export, lesson-plan phases, canvas-tour scripts, clip_lesson_analysis |
| Heavy job | 15 | above ~7k | diagram_generation, mind_classroom_wan_batch, zhihui_wan_batch, clip_lesson_asr, knowledge_file_asr |

Unknown request types use the standard-turn price (6), not the diagram price.

Multi-LLM batches (`stream_progressive`) debit **once** per user gesture using `thinking_coin_mode=batch_inner` on inner streams.

Canvas translate batch/stream endpoints assert once and settle once per action.

WebSocket Omni debits once per session when token usage was recorded.

## API footer schema

Mutating endpoints may include:

```json
{
  "thinking_coins": {
    "eligible": true,
    "balance": 142,
    "credited": 10,
    "debited": 0,
    "earn_events": [{"slug": "daily_diagram_export", "amount": 10}],
    "completed_slugs_today": ["daily_checkin"]
  }
}
```

Frontend: `applyThinkingCoinMutation()` in `frontend/src/composables/auth/useThinkingCoinSync.ts`.

## Deferred features

- **Referral** (`referral_register`): inactive until invite attribution exists.
- **Publish case** (`publish_case`): shown as coming soon; no moderation credit path yet.
- **custom_cta** admin tasks: rejected until a runtime handler exists.

## Rollout

1. Deploy with flag off.
2. Enable in staging; smoke earn/spend flows.
3. Enable production flag; monitor 402 rate and ledger errors.
