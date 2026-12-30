# MindAgent

`/mindagent` is a separate, authenticated teaching workspace. Its Vue client lives in
`frontend/src/mindagent`, routes in `routers/api/mindagent`, and runtime here.
The only backend for these conversations is `/api/mindagent`. There is no legacy
thread import, workflow key, fallback provider for conversation state, or seminar mode.

## Deployment

- Apply Alembic revision `0226` after `0225` via the normal migration process. It
  creates six `mindagent_*` tables and their row-level policies. Downgrade removes
  the new data; use an application rollback without dropping tables to retain it.
- Use the existing platform Qwen model route and teacher budgets. A normal turn
  makes one planning call and one teaching or diagram call. The model receives the
  question, recent history and relevant authorized context. A model comparison
  also makes two billable calls, using only the supplied synthetic case.
- The user API is available to authenticated non-students. The operations API
  requires platform superadmin. School administration does not grant this access.
- `FEATURE_MINDAGENT` defaults off. Set `FEATURE_MINDAGENT=True` on a development
  or test server. Production stays closed until the module ships. When the flag
  is off, `/mindagent` and `/api/mindagent` stay hidden.

## Scope and data

- Each thread pins its subject and owns one editable mind map. A four-minute
  lease prevents concurrent turns; the generation deadline is three minutes.
  Only complete question/reply pairs are committed. Up to eight recent exchanges
  fit in a 25,600-character history budget. If the newest exchange alone exceeds
  it, both ends of the reply are kept. Deleting a thread deletes its messages and map.
- Teacher preferences are explicitly saved, private and scoped to the account
  and organization. Exact-subject preferences come before global preferences
  (blank subject) within the 12-record limit. Disabling preference
  recall does not erase saved records or remove existing conversation history.
- Sources are text entries, private unless published to the same school. Search
  checks membership before ranking English words and Chinese terms. Results
  include source titles and character ranges. A long document needs a match in
  the cited excerpt, not just its title. Withdrawal blocks future search;
  it cannot recall text previously quoted into another teacher's saved answer.
- A direct chat request can propose a new mind map or edits to a confirmed map.
  The map toggle explicitly requests a proposal. New maps use JSON trees; the
  server assigns IDs and parent links. Follow-up edits reference confirmed IDs.
  Advice, evaluation and other diagram types stay in chat; a pending proposal
  cannot be overwritten. Confirming or rejecting a
  proposal checks its ID and revision under a database lock. Undo retains up to
  20 prior snapshots. Export a confirmed `.mg` file to use it on another canvas.
- Chat renders dollar-delimited formulas with KaTeX after sanitizing Markdown.
  HTML and remote images are disabled. Code spans and code blocks stay literal.

## Operations

Admin → Settings → MindAgent shows a Vue Flow graph, trace timeline and editable
coordinator, teaching and diagram prompts. The model is never granted tools to
write memories, publish documents or approve edits. Routes and authority are not
editable prompt fields. A release is an append-only bundle; rollback publishes
an earlier bundle as a new version. The active version is read once per turn.

Operational events record stage, sequence, timing, token counts when provided
and result counts. They exclude prompts, conversations, tool payloads and model
reasoning. The panel reads the last 14 days; old rows are pruned per user on
their next run. Replay is read-only. Release history stores the publishing actor,
time, reason and unfilled templates. Do not paste personal data or keys into them.

Design references: [AgentScope events](https://docs.agentscope.io/en/versions/2.0.13/building-blocks/message-and-event)
and [Langfuse prompt versioning](https://langfuse.com/docs/prompt-management/features/prompt-version-control).

## Verification and limits

From the repo root in the WSL Python environment, run
`pg_virtualenv -t env MINDAGENT_TEST_PG=1 python -m pytest -q tests/test_mindagent_*.py`.
This uses an empty temporary PostgreSQL cluster with fixture users and mocked
model responses, not the configured application database.

This first release does not ingest entire textbook collections, index vectors,
edit a separate live canvas, estimate provider spend, or support file/vision
chat. Before scaling the library, add licensed source metadata, background
ingestion, permission-aware indexes and retrieval quality benchmarks. Verify
the provider, localized teaching quality and visual workflow in a test deployment.
