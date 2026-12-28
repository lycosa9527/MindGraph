# MindAgent routing and MindMate workflow audit

The `MindMate_1016.ifpkg` export contains 53 nodes and 53 edges. Its 22 model-backed
nodes are five classifiers and 17 answer templates, not 22 autonomous agents.
The other 31 nodes are a start, a conditional, six retrieval steps, two document
extractors, two HTTP calls and 19 answer endpoints. The export is a reference,
not a runtime dependency. Do not copy its credentials, headers or dataset IDs.

## What the three roles own

- **Coordinator** replaces the general, diagram-intent, image, document and
  canvas classifiers for supported inputs. It returns a focus, a search query
  and an action. Code checks the action against the actual thread state.
- **Teaching** writes prose. The ten modes in `services/mindagent/skills.py`
  select system guidance, not additional model calls. Map advice, review and
  student explanations do not propose edits.
- **Diagram** returns a structured `create_map` or `edit_map` proposal. Only
  confirmation changes the current map. A pending proposal blocks another
  proposal. A request to create over an existing tree or edit a missing tree
  falls back to teaching unless the explicit map control selects the valid action.

A normal turn calls the coordinator and one responder. Memory reads preferences
when enabled, then Retrieval searches accessible materials when the query is
nonempty. Neither service invokes a specialist. No responder delegates to another.
All three roles use the platform `qwen` alias, not the export's per-node models.

## Mapping the 17 answer templates

The export checks image, document and `mg_diagram` inputs before ordinary text.
These are input routes, not different identities for the same teaching task.

- **Text (7):** misconception → `misconception`; variation → `variation`;
  lesson planning → `lesson`; tool advice → `thinking_tools`; both general and
  teaching Q&A → `general`; introduction → `greeting`. `comparison` remains a
  MindAgent mode for comparisons within Q&A.
- **Image (4):** problem solving → `explanation`; rubric → `map_review`;
  Q&A → `general`; activity design → `lesson`. These mappings apply to a
  supplied text description or native map, not image pixels.
- **Document (2):** lesson evaluation → `lesson_review`; grounded questions
  → `general`. A pasted plan or retrieved passage can supply evidence.
- **Canvas (4):** activity → `lesson`; rubric → `map_review`; student
  walkthrough → `explanation`; contextual Q&A → `general`. The native tree
  supplies nodes and relationships. The review rubric is shared with the
  corresponding image task.

Five retrieval nodes used the same dataset pair; the misconception branch
used a single dataset. MindAgent has one scoped library search, not a copy of
those datasets or their ranking policy. Bulk ingestion, corpus equivalence
and misconception-specific filtering must be verified separately.

## Reading Backend / LLMOps

The dashed graph shows possible data paths. The call-order strip lists only
recorded calls at the replay cursor, in first-seen order. A selected responder
has not necessarily run. Routing time ends at the decision checkpoint; the
coordinator's terminal event covers the entire turn, including persistence.
Only a completed responder and successful save produce a completed output.
For maps this means a saved proposal, not user approval.

`GET /api/mindagent/ops/cluster` lists the current role and mode catalog for
superadmins. Historical runs without a decision event show only observed
stages. The decision stores fixed identifiers and two service flags, never
queries, preferences, messages, map content or model reasoning. Prompt releases
pin editable templates; task guidance is code-versioned. Replay uses stored
events, not a rerun with today's prompts.

## Remaining differences

MindAgent does not accept image or document attachments, extract documents,
generate images, or import arbitrary Dify canvas payloads. Its editable
diagram contract is a mind-map tree, not every diagram type supported by the
original HTTP tool. These capabilities require input adapters, permission
checks and separate tests, not extra copies of the teaching agent.
