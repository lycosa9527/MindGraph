# MindGraph WorkBuddy / OpenClaw skill

This folder is versioned with the MindGraph app. It teaches WorkBuddy (OpenClaw) how to open the live canvas and library through the MindGraph MCP connector.

**Agent behavior (`SKILL.md`):** Open the MindGraph tab, then edit the live canvas with MCP tools. When the user wants an interactive diagram instead of a picture, WorkBuddy builds it from `mindgraph-teacher.html`, copies `examples/mindgraph-canvas.html` when that stripped canvas is in the zip, replaces the boot spec, and saves the page. Interactive HTML courses should be self-contained when possible. `save_course_resource` uploads them into 我的成果库 and returns the same share link as 复制链接. PNG spec-authoring is only for when the user asks for a picture. Credentials come from **`account.json`** (filled when the user downloads the zip from 账户信息).

## Install (end users)

1. In MindGraph: **账户信息 → WorkBuddy技能包** (downloads a zip).
2. Unzip. **`account.json` and `.env`** already have your phone, `mgat_` token, and server URL.
3. Copy the `mindgraph` folder to WorkBuddy `skills/` (e.g. `%USERPROFILE%\.workbuddy\skills\mindgraph`).
4. Paste the filled `mcp.json` into WorkBuddy custom connectors (`timeout` ≥ 180s). Start a new WorkBuddy task so the tools load.
5. Ready — no env UI, no pasting token in chat.

If the user has **no token yet**, download **creates one** and writes it into `account.json`. If they already have a live token, download **reuses** it so the zip matches **账户信息**. Regenerating the token in the account modal invalidates old skill folders and the Chrome extension. Tokens last 90 days.

## Files in this bundle

| File | Role |
|------|------|
| `SKILL.md` | Live canvas + library playbook, teacher-handout interactive diagrams, PNG fallback cookbook, auth |
| `examples/mindgraph-canvas.html` | Canvas-only teacher handout. WorkBuddy copies this file and replaces the boot spec. Built by `npm run build:teacher-canvas-html`; the download zip includes it when that file exists |
| `mindgraph-teacher.html` | Full teacher handout with gallery. Built by `npm run build:teacher-html`; the download zip includes it when that file exists |
| `account.json` | Credentials (JSON). Download zip is filled; the repo copy is placeholders |
| `.env` | Same three keys, for hosts that load a skill-folder env file |
| `mcp.json` | WorkBuddy connector snippet. Download zip is filled; the repo copy is placeholders |
| `README.md` | Install notes |

## Manual / ClawHub

The ClawHub and git copies are **not ready to go**. `account.json` is placeholders (`13800138000` / `mgat_paste_token_…`). The agent must treat those as unconfigured.

If you did not download from 账户信息, put the three keys in `account.json` (or `skills.entries.mindgraph.env`). Never commit a real token. Regenerating the token in 账户信息 invalidates old skill folders and the Chrome extension.

A download from production writes `https://www.mindspringedu.com`. A download from the test server writes `https://test.mindspringedu.com`. The git placeholder below stays on the test server so an unconfigured copy does not call production.

```json
{
  "MINDGRAPH_BASE_URL": "https://test.mindspringedu.com",
  "MINDGRAPH_ACCOUNT": "138xxxxxxxx",
  "MINDGRAPH_TOKEN": "mgat_..."
}
```

**HTTP timeouts:** PNG render often needs **~180 seconds**.

## Publish updates (maintainers)

```bash
npm i -g clawhub
clawhub login
clawhub skill publish ./openclaw/skills/mindgraph --slug mindgraph --name "MindGraph" --version 1.9.0 --tags latest
```

Publish target: **1.9.0**. Keep `account.json` as placeholders in git.
