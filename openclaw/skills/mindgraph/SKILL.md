---
name: mindgraph
description: Open MindGraph in the WorkBuddy browser and operate the live canvas and library by voice through the MindGraph MCP connector. Interactive HTML diagrams start from the canvas-only teacher handout. PNG spec-authoring is only for when the user asks for a picture.
metadata: {"openclaw": {"emoji": "🧠"}}
---

# MindGraph

**WorkBuddy:** Auth lives **in this skill folder**, not in host env and not in `SKILL.md`. After the user installs a zip from **账户信息 → WorkBuddy技能包**, `account.json`, `.env`, and `mcp.json` are already filled. **Do not** ask them to set `MINDGRAPH_*` environment variables.

**First action (every session):**
1. Read `account.json` next to this `SKILL.md`. If `MINDGRAPH_TOKEN` contains `paste_token`, or `MINDGRAPH_ACCOUNT` is `13800138000`, this folder is unconfigured — tell the user to download **WorkBuddy技能包** and replace this folder. Ignore leftover `demo.json` if present.
2. If MindGraph MCP tools (`open_diagram`, `create_diagram`, `canvas_command`, `save_course_resource`, `save_interactive_diagram`, …) are missing, stop and show the filled `mcp.json` from this folder. Tell the user to paste it into WorkBuddy custom connectors, then start a **new** WorkBuddy task.
3. Keep the MindGraph tab open in the WorkBuddy in-app browser. Edit that tab only — do not also own the same diagram in Chrome.

Never echo token/account. Human setup: see `README.md`.

## Live canvas (default)

Voice edits go to MCP canvas tools, **not** `PATCH /api/diagrams/{id}/nodes`.

1. 打开 / 新建: `open_diagram` (id or title) or `create_diagram`. Print `markdown_link`. If the tab did not open, ask the user to click it.
2. Wait until `read_diagram` succeeds on the live owner before editing. Keep that canvas tab open. If `no_owner`, remint with `open_diagram` (handoff lasts 60s) and retry. Do not PATCH `/api/diagrams/{id}/nodes` while the live canvas is the target. Do not poll or run a background watcher. At the start of every edit turn, call `read_diagram` once. Every snapshot includes `rev`, `node_ids`, and each node's `id`, `role`, and `parent_id` when it has a parent. After each mutation, use the returned snapshot (`read-your-writes`) and its new `rev`.
3. Spoken edits: `add_node` / `update_node` / `delete_node` / `move_node` / `canvas_command`. Always target nodes by `node_id` from the latest snapshot. Pass `expected_rev` from that snapshot (If-Match). Use spoken text only to look up the id. If two nodes share a label, the tool returns `node_ambiguous` with candidate ids — retry with one of those ids. If the canvas changed under you, the tool returns `stale_snapshot` plus a fresh snapshot — take ids and `rev` from that snapshot and retry once. Fill blank template slots with `update_node`. Add a new slot with `insert` for that diagram type — do not reuse mind-map `child` on a thinking map.
   - `circle_map`: topic `topic`, boundary `outer-boundary`; `insert` adds a context node.
   - `bubble_map`: topic `topic`; `insert` adds an attribute.
   - `double_bubble_map`: `left-topic` / `right-topic`; `insert=similarity` for 相同点; `insert=difference` with `left` and `right` for a 不同点 pair; `insert=left_difference` or `right_difference` when only one side is new. Library title is `rename_diagram`, not the left topic.
   - `tree_map`: topic `tree-topic`; `insert=branch` (category) or `insert=leaf` with the category `parent_id`.
   - `brace_map`: whole `brace-whole`; `insert=part` or `insert=subpart` with the part `parent_id`.
   - `flow_map`: topic `flow-topic`; `insert=step` or `insert=substep` with the step `parent_id`.
   - `multi_flow_map`: event `event`; `insert=cause` or `insert=effect`.
   - `bridge_map`: dimension `dimension-label`; `insert=pair` with `left` and `right`. Pair nodes come in left/right ids.
   - `mind_map`: topic `topic`; `insert=child` or `insert=sibling` with `parent_id` / `node_id`. Association lines are not parents.
   - `concept_map`: topic `topic`; `insert` adds a concept. Relationships are in `snapshot.groups.relationships` and `snapshot.connections`.
4. 拖拽练习: `start_drag_practice` then `drop_drag_practice_chip`. During practice, 「挪到旁边」 means place a chip.
5. 学习单: if the user did not name 全部留空 / 随机留空 / 自定义, ask once, then `start_learning_sheet`. Open a saved sheet with `open_learning_sheet`.
6. Library: `list_diagrams`, `search_diagrams`, `open_library`, `open_gallery`, `open_share`, rename/duplicate/pin/delete, folders, `list_snapshots`, `export_diagram`, `export_diagram_png`.
7. Interactive pages (互动网页): make the HTML, then `save_course_resource`. That one call uploads it to 我的作品库 and returns the same `share_url` as 复制链接. Do not ask the user to download and upload. When the page is a MindGraph diagram, use **Interactive diagram HTML**. **Do not** invent canvas `{nodes, connections}` or mind-map `_layout` for the live editor. Frontend lays out.
8. `canvas_command` covers native ribbon ops: insert_action, collapse/expand, format painter, icon/link/image/formula/summary/delete_summary/clear_adornments/association, outline, numbering, appearance, flow structure, classroom, share, presentation next/prev/exit, import_spec / import_mg, worksheet PDF/DOCX, knowledge folder, document/web generate. Destructive commands need `confirm=true`.
9. Allow AI (`canvas_command` `auto_complete`, subgraph, 学习单, 联想推荐) when the user asks to generate or fill.
10. Destructive actions (`delete_diagram`, `delete_folder`, `reset_template`, exit learning sheet) need `confirm=true` after the user agrees.

Keep the old PNG path only when the user asks for an image and does not want the canvas or an interactive HTML diagram.

## Interactive diagram HTML

When the user wants an **interactive diagram** (互动图示) instead of a picture, build it from the teacher handout `mindgraph-teacher.html`. That local HTML is the real MindGraph canvas. Do not invent a second canvas.

This skill folder contains `examples/mindgraph-canvas.html` and `mindgraph-teacher.html`. The canvas file is the same handout with gallery, sidebar, landing, and other unused chrome already stripped. Prefer that file. If you start from the full handout, strip that unused chrome yourself. Keep the canvas.

**Build a new diagram:**

1. Pick `diagram_type` with the table below.
2. Author `spec` with the cookbook below. Same shapes as PNG save.
3. Copy `examples/mindgraph-canvas.html`, or copy `mindgraph-teacher.html` and strip gallery, sidebar, landing, and other unused chrome.
4. Put the diagram in `#mindgraph-teacher-boot`: `title`, `diagram_type`, `spec`, `language`. Keep `"canvasOnly": true`. Give `storageId` a new unique value. If the full handout has no boot tag, insert this tag in `<head>`:

```html
<script type="application/json" id="mindgraph-teacher-boot">
{"canvasOnly":true,"storageId":"unique-id","diagramId":"teacher-boot","title":"…","diagram_type":"mind_map","spec":{},"language":"zh"}
</script>
```

5. Do not rewrite the canvas engine, and do not paste the whole HTML into chat.
6. `save_course_resource` with that HTML. Give the user `share_url` and `markdown_link`.

If the example file is missing, call `save_interactive_diagram` with `title`, `diagram_type`, `spec_json`, and `language`. That writes the same canvas-only page.

**Full handout:** only when the user asks for gallery and history. Then start from `mindgraph-teacher.html` without stripping, or call `save_interactive_diagram` with `canvas_only=false`.

If they want the live MindGraph editor, use canvas tools instead of this HTML path.

## Interactive pages (互动网页)

Creating the page, uploading it, and sharing it is one process. `save_course_resource` writes the same 我的作品库 row as 上传, and `share_url` is the same `/c/{token}` link as 复制链接.

When the user asks for an interactive course page, HTML lesson, or WorkBuddy site:

1. If the page is only a MindGraph diagram, use **Interactive diagram HTML**. Other lessons stay ordinary HTML.
2. Prefer one **self-contained** HTML file whenever the lesson can live on a single page. Put CSS in `<style>` and JS in `<script>`. Embed small images, icons, and fonts as `data:` URIs. Keep CSS, JS, and fonts inside the file. Pass that page as `html`.
3. Use a multi-file site when the page needs video, audio, wasm, sqlite, or images too large to inline. Then ship `index.html` plus relative assets.
4. Call `save_course_resource` immediately. Pass `html` for one file. Pass `files_json` for a site: a JSON object of relative path → text, or base64 for images, fonts, audio, video, wasm, and sqlite. The page lands in **我的作品库 → 互动网页**.
5. Share settings match 复制链接. On `save_course_resource`, default `share_expire` is `1d` and `share_max_viewers` is `0` (不限制). Pass `1d`, `7d`, `30d`, or `never`, and a viewer cap when the user asks. Later, call `share_course_resource` and omit those fields to keep the remaining expiry and viewer cap. Pass them only to change the link.
6. Give the user `share_url` and `markdown_link`. Say the expiry and viewer cap. `open_url` only opens the page in the WorkBuddy browser.
7. Open a saved page with `open_course_resource` (id, title, or `/c/{token}`). List them with `list_course_resources`.

Do not tell the user to download the HTML and upload it in 作品库. Do not send `open_url` as the link for other people.

## PNG fallback

Use this path only when the user asks for a **picture**. If they want an interactive diagram, use **Interactive diagram HTML**.

Never call `POST /api/generate_graph`, `/api/generate_graph/stream`, `/api/generate_dingtalk`, `/api/web_content_mindmap_png`, or any other prompt-to-diagram route.

Intent → `diagram_type` → author `spec` (cookbook) → `POST /api/diagrams` → `GET …/png`.

Edit an existing diagram for PNG only: `GET /api/diagrams/{id}` → `PATCH …/nodes` with a full `spec` → PNG.

## Pick `diagram_type`

You must choose the type. MindGraph will not guess.

**Order:**

1. User **names a type** (中文名 or English) → use that. The *topic* may mention another type — ignore that.  
   「生成一个关于思维导图的气泡图」→ `bubble_map` (topic = 思维导图).
2. Else match **thinking intent** (table + lookalikes). Prefer the **most specific** type.
3. Topic only / “做个图” / unclear → `mind_map`. Say the type in one short line.
4. Two types equally good → ask **once**, then draw.

Named-type aliases: `mindmap` → `mind_map`; 类比图 → `bridge_map`; 复流程图 / 多重流程图 → `multi_flow_map`.

| `diagram_type` | 中文名 | Use when | Not when | Cues |
|----------------|--------|----------|----------|------|
| `circle_map` | 圆圈图 | Define a thing **in context**: what comes to mind, examples, observations around one topic | Adjectives only (use bubble); nested branches (use mind/tree) | 定义、联想、围绕…想到什么、上下文、例子 |
| `bubble_map` | 气泡图 | **Describe one** thing with qualities (adjectives / attributes) | Two things to compare (double bubble); context words that are not traits | 描述、特征、属性、特点、品质 |
| `double_bubble_map` | 双气泡图 | **Compare two** named things: same + different | Analogy “A is to B as C is to D” (bridge); more than two items to classify (tree) | 比较、对比、相同点、不同点、A和B / vs |
| `tree_map` | 树形图 | **Classify kinds**: categories and sub-kinds (taxonomy) | Physical parts of one object (brace); free brainstorm (mind) | 分类、归纳、类别、分组、种类 |
| `brace_map` | 括号图 | **Whole → parts** of one object (anatomy / composition) | Kinds/categories (tree); steps in time (flow) | 组成、部分、结构、拆解、构件 |
| `flow_map` | 流程图 | **Order in time**: steps, how-to, process | Why it happened (multi-flow); parts of a thing (brace) | 步骤、流程、顺序、先…再…、如何 |
| `multi_flow_map` | 复流程图 | **Cause ↔ effect** around one event (many reasons / many results) | Ordered how-to (flow); two-item compare (double bubble) | 原因、结果、导致、因为、所以、为何 |
| `bridge_map` | 桥形图 | **Analogy pairs** that share one relation (A:B as C:D) | Side-by-side compare of two topics (double bubble) | 类比、正如、好像、之于、像…一样 |
| `mind_map` | 思维导图 | **Organize / diverge** from a center: themes and sub-ideas | Labeled “A —rel→ B” network (concept); one-ring context (circle) | 导图、分支、梳理、发散 |
| `concept_map` | 概念图 | **Network of concepts** with **labeled links** (propositions) | Simple star of branches (mind); adjective list (bubble) | 概念关系、是、导致、属于、连接词 |

### Lookalikes (do not mix)

- **Circle vs bubble** — circle = context / examples around a topic. Bubble = traits of that topic (`fierce`, `mane`). “狮子有什么特点” → bubble. “提到光合作用你会想到什么” → circle.
- **Tree vs brace** — tree = *kinds* (动物 → 哺乳类 → 狗). Brace = *parts* (植物 → 根 → 根毛). “电脑有哪些组成部分” → brace. “动物怎么分类” → tree.
- **Flow vs multi-flow** — flow = sequence (煮咖啡：研磨 → 冲泡). Multi-flow = why/what followed (酒精灯爆炸：原因… / 结果…). “怎么做” → flow. “为什么 / 造成什么” → multi-flow.
- **Double bubble vs bridge** — double bubble = Cat vs Dog (same + different). Bridge = bird:plane as fish:submarine (same *relation*). “比较A和B” → double bubble. “A之于B正如…” → bridge.
- **Mind vs concept** — mind = branches from a center, no required link words. Concept = a focus question, concept boxes, and linking-phrase nodes. “梳理知识点” → mind. “概念之间怎么连” → concept.
- **Mind vs circle** — circle is a **flat** ring of associations. Mind has **nested** children. Deep outline → mind.

### Worked picks

| User says | Type | Why |
|-----------|------|-----|
| 比较猫和狗 | `double_bubble_map` | two things, same/different |
| 植物由哪些部分组成 | `brace_map` | one whole, parts |
| 动物分类 | `tree_map` | kinds, not parts |
| 光合作用的步骤 | `flow_map` | order |
| 为什么下雨，会怎样 | `multi_flow_map` | causes + effects |
| 鸟之于飞机，正如… | `bridge_map` | analogy pairs |
| 狮子有什么特点 | `bubble_map` | attributes |
| 提到春天你会想到什么 | `circle_map` | context ring |
| 梳理人工智能 | `mind_map` | default organize |
| 水、H₂O、蒸发之间的关系 | `concept_map` | labeled links |

## Auth (every request)

**Read `account.json` first** (same folder as this file). Resolve `MINDGRAPH_BASE_URL`, `MINDGRAPH_ACCOUNT`, `MINDGRAPH_TOKEN` in this order (first complete, non-placeholder set wins). Do **not** require host env.

Placeholder = token contains `paste_token`, or account is `13800138000`. Treat as missing.

1. This skill folder’s **`account.json`** — top-level keys, or `skills.entries.mindgraph.env`.
2. This skill folder’s **`.env`** (same three keys).
3. Process env only if both files are missing or placeholder.

Headers:

- `Authorization: Bearer {MINDGRAPH_TOKEN}`
- `X-MG-Account: {MINDGRAPH_ACCOUNT}` (**required** with `mgat_`)
- `X-MG-Client: workbuddy` (or `openclaw`)
- `X-Request-Id` (recommended on long PNG calls)

### Change account / token (skill-creator)

When the user says 改账号 / 改 token / 换环境 / 绑定:

1. **Prefer:** tell them to re-download **WorkBuddy技能包** from MindGraph **账户信息** and replace this skill folder. That zip writes `account.json` + `.env` (reuses the visible token, or creates one if they have none).
2. **Never** write phone or `mgat_…` into `SKILL.md`.
3. If they paste account + token in chat, write **`account.json` and `.env`** in this folder (same three keys). Do **not** write `demo.json`. Do not echo the token back.
4. Confirm with `GET {MINDGRAPH_BASE_URL}/api/diagrams?page=1&page_size=1`. Report **HTTP status only**.
5. Restart is optional if you just wrote the files; use the new values on the next request.

Do not publish or commit `account.json` / `.env` that contain a real token.

### HTTP errors (not spec)

Do **not** rewrite the spec or call any generate API for these. Never echo the token.

| Code | Meaning | What to do |
|------|---------|------------|
| **401** | Token missing/wrong, or no `X-MG-Account` | Ask the user to re-download **WorkBuddy技能包** from 账户信息 and replace this folder. Restart WorkBuddy. |
| **403** | School tier lacks `api_token` / `chrome_extension`, or diagram library cap | Tell the user; do not retry. |
| **429** | Rate limit (PNG ~20/min; export ~100/min) | Wait, then retry the **same** call once. |
| **500** on PNG | Draw failed | Retry PNG **once**. If it fails again, tell the user. Keep the saved spec. |

## A. Author spec → save → PNG

### A1. Build `spec`

Match cookbook below. Set `title` from the topic; set `language` to the user’s language (`zh` / `en`). If the user only gave a topic, you still invent a complete, valid spec.

### A2. Save

`POST {MINDGRAPH_BASE_URL}/api/diagrams`

```json
{
  "title": "Photosynthesis",
  "diagram_type": "mind_map",
  "spec": { },
  "language": "zh"
}
```

Response includes `id`. Server validates `spec`; on failure → **400** (see Spec errors).

### A3. PNG for the user

`GET {MINDGRAPH_BASE_URL}/api/diagrams/{id}/png`

→ `{ "url", "filename" }`. Pass **`url`** to the image tool (signed query; no Bearer on fetch). Long client timeout (Playwright; often >60s).

### Spec errors

- **422** — broken JSON (brackets/commas). Fix syntax; retry.
- **400** `detail.error === "invalid_diagram_spec"` — fix every string in `detail.issues`; retry save. Do **not** call any generate API.

```json
{
  "detail": {
    "error": "invalid_diagram_spec",
    "diagram_type": "bubble_map",
    "issues": ["Missing required field 'attributes' for bubble_map"]
  }
}
```

## Semantic spec cookbook

Required shapes only. Aliases accepted: `contexts`→`context`; `left_topic`/`right_topic`; `categories`→`children`; `topic`→`whole`/`title`/`event` where noted. Nodes need **`text` or `label`** (brace parts use **`name`**).

### `circle_map`

```json
{ "topic": "Photosynthesis", "context": ["sun", "water", "CO2", "chlorophyll"] }
```

### `bubble_map`

```json
{ "topic": "Lion", "attributes": ["fierce", "mane", "predator"] }
```

### `double_bubble_map`

```json
{
  "left": "Cat",
  "right": "Dog",
  "similarities": ["pets"],
  "left_differences": ["meows"],
  "right_differences": ["barks"]
}
```

### `tree_map`

```json
{
  "topic": "Animals",
  "children": [
    { "text": "Mammals", "children": [{ "text": "Dog", "children": [] }] }
  ]
}
```

### `brace_map`

```json
{
  "whole": "Plant",
  "parts": [{ "name": "Root", "subparts": [{ "name": "Hair" }] }]
}
```

### `flow_map`

```json
{
  "title": "Brew coffee",
  "steps": ["Grind", "Brew"],
  "substeps": [{ "step": "Grind", "substeps": ["Measure beans"] }]
}
```

(`substeps` optional.)

### `multi_flow_map`

```json
{ "event": "Rain", "causes": ["Clouds"], "effects": ["Wet ground"] }
```

### `bridge_map`

```json
{
  "relating_factor": "as",
  "analogies": [{ "left": "bird", "right": "plane" }]
}
```

### `mind_map`

```json
{
  "topic": "Central idea",
  "children": [
    {
      "label": "Branch",
      "text": "Branch",
      "children": [
        { "label": "Leaf", "text": "Leaf", "children": [] }
      ]
    }
  ]
}
```

### `concept_map`

```json
{
  "type": "concept_map",
  "focus_question": "What is water?",
  "topic": "Focus question: What is water?",
  "nodes": [
    { "id": "focus-question", "type": "topic", "text": "Focus question: What is water?" },
    { "id": "c0", "type": "branch", "text": "H2O" },
    { "id": "lp0", "type": "linking_phrase", "text": "is" }
  ],
  "connections": [
    { "source": "focus-question", "target": "lp0" },
    { "source": "lp0", "target": "c0" }
  ]
}
```

A leftover `{topic, concepts, relationships}` spec still compiles on save.

## B. Patch existing

`GET {MINDGRAPH_BASE_URL}/api/diagrams/{id}` then **prefer full replace** `{ "spec": { } }` (same validator as create). Then **A3**.

Structured `action` is optional and limited: `update` needs a stored node `id` (cookbook nodes often have none); `add` only appends a top-level `children` item. Prefer rewriting the whole `spec`.

## Optional shortcuts

| Path | When |
|------|------|
| `POST /api/export_png` | Spec → PNG bytes (no library save); body `diagram_data` + `diagram_type` |
| `GET /api/diagrams?page=1&page_size=10` | List (`page` / `page_size`, max 50; not `limit`) |

## Best practices

- You write the spec. MindGraph only validates, saves, and draws.
- Match `language` to the user; use topic as `title`.
- On **400** `invalid_diagram_spec`, fix `issues` and retry; on **422**, fix JSON.
- After any mutation, fetch PNG (**A3**) before replying.
- Tokens last **90 days**. Auth / rate / PNG failures: see **HTTP errors**.
