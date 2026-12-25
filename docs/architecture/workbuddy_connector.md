# WorkBuddy connector

**English** · [中文](../zh/architecture/workbuddy_connector.md)

WorkBuddy voice fills the chat box. MindGraph control goes through the skill pack plus the MCP connector at `/api/mcp`.

## Enable

```bash
FEATURE_MCP_HTTP=True
```

Default is `False`. Connector timeout must be at least 180s.

## Auth

Same as the skill zip: `Authorization: Bearer mgat_…`, `X-MG-Account`, `X-MG-Client: workbuddy`.

The download zip from **账户信息 → WorkBuddy技能包** writes filled `account.json`, `.env`, and `mcp.json`. Paste `mcp.json` into WorkBuddy custom connectors, then start a new task.

## Open the canvas

`open_diagram` / `create_diagram` mint a 60s embed handoff:

`/api/auth/embed/complete?handoff=…&next=/canvas?diagramId=…&embed=workbuddy`

Complete keeps `diagramId` and `type`, allowlists `/my-library`, `/l/`, and `/c/`, and sets `embed=workbuddy` so the in-app browser stays on desktop layout. `open_share` mints a handoff to `/l/:token`. `save_course_resource` stores an interactive HTML page in 我的成果库 and returns the same `/c/{token}` share link as 复制链接. `share_course_resource` keeps the remaining expiry and viewer cap unless those fields are passed. When the user wants an interactive diagram instead of a PNG, WorkBuddy builds it from `mindgraph-teacher.html`. The zip ships `examples/mindgraph-canvas.html` and `mindgraph-teacher.html` when those files have been built on the server. WorkBuddy replaces the boot spec, may strip leftover unused chrome, and saves the page. `save_interactive_diagram` writes the same canvas-only file when the example is missing.

## Live edits

Tools resolve the desktop canvas owner by `user_id` + library scope. The owner WebSocket may live on another Uvicorn worker: Redis presence is enough, one `workbuddy_canvas_command` goes to the owner tab (Kitty WS if local, desktop-wake SSE if remote), and the tab applies it immediately so the side-by-side canvas updates. The ack is stored in Redis and relayed on the Kitty control channel. The tab dedups `command_id` so a retry cannot apply twice. Practice and other locks are enforced on the tab.

`read_diagram` asks the owner tab for a live snapshot: node UUIDs, diagram-specific roles (`similarity`, `left_difference`, `cause`, …), optional `groups` for double-bubble / multi-flow / bridge maps, type, capabilities, selection, drag-practice blanks/chips, learning-sheet state, generate source, and save state. `add_node` / `insert_action` need `insert` for that type (`similarity`, `difference`, `left_difference`, `cause`, `leaf`, …). Node edits refuse while drag practice, presentation, homework, write-lock, or a foreign collab lock is active. Collab guests cannot start AI. Explain waits until the node text is confirmed.

Backend logs use the `[WorkBuddy]` prefix for owner wait, canvas command result, canvas ack timeout, REST failures, and handoff mint errors. Tokens and account phones are not logged. The owner tab toasts native success and lock failures for WorkBuddy commands. Save, export, and format-painter keep their existing canvas toasts.

Closed canvas → `no_owner`. Remint the handoff link. Do not PATCH the library while claiming the open canvas changed.

## Out of scope

Admin, training builder, 智绘, public `/library` books, MindMate chats, file picker, MindGraph mic, printer.
