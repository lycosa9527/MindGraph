<p align="center">
  <img src="docs/assets/readme-hero.jpg" alt="MindGraph — cute black cat learning with diagrams" width="100%">
</p>

<h1 align="center">MindGraph</h1>

<p align="center">
  <strong>Diagrams for cat lovers who love to learn</strong><br>
  Turn a thought into Thinking Maps, Mind Maps, and Concept Maps — with a little help from AI.
</p>

<p align="center">
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/Python-3.13+-blue.svg" alt="Python"></a>
  <a href="https://fastapi.tiangolo.com/"><img src="https://img.shields.io/badge/FastAPI-0.104+-green.svg" alt="FastAPI"></a>
  <a href="https://vuejs.org/"><img src="https://img.shields.io/badge/Vue-3.5+-42b883.svg" alt="Vue"></a>
  <a href="CHANGELOG.md"><img src="https://img.shields.io/badge/Version-5.180.299-brightgreen.svg" alt="Version"></a>
</p>

---

Welcome in. **MindGraph** is an AI-powered diagram studio for classrooms and curious minds: describe an idea in plain language, watch it become a structured map, then play with it on an interactive canvas — alone or with classmates.

Built for teachers, learners, and anyone who thinks better with pictures (especially if a black cat on the desk helps).

<p align="center">
  <img src="docs/assets/readme-diagrams.jpg" alt="Cute black cat guides Circle, Bubble, Tree, and Concept Maps" width="72%">
</p>

<p align="center"><em>Meet the maps: Circle, Bubble, Tree, and Concept — same learning tools teachers know, wrapped in a friendlier face.</em></p>

<p align="center">
  <img src="docs/assets/readme-canvas.jpg" alt="Black cat teacher introducing MindGraph mind map in class" width="88%">
</p>

<p align="center"><em>From “Ideas” to Stories, Questions, and Feelings — MindGraph turns brainstorming into a shareable, editable canvas.</em></p>

> README art generated with DashScope **qwen-image-2.0** (cute black-cat education theme). Regenerate via `scripts/generate_readme_images.py`.

---

## Features

**Diagram Types**

- **Thinking Maps** (8 types): Circle, Bubble, Double Bubble, Tree, Brace, Flow, Multi-Flow, Bridge
- **Tree Map**: Center-aligned vertical group layout with DOM-measured adaptive column widths
- **Mind Map**: Radial brainstorming with DOM-measured branch layout, drag-to-reparent, five diagram styles (classic, formal, bubble, underline, soft), curated color themes, and post-add inline edit
- **Concept Map**: Relationship mapping with AI-generated labels, focus questions, and root concept suggestions

**AI Capabilities**

- Natural language to diagram generation
- AI brainstorm: AI-suggested nodes with streaming
- Inline AI Recommendations: double-click any node for context-aware auto-completion (all diagram types)
- Concept Map focus question validation and SSE suggestion streams
- Multi-LLM support: Qwen, DeepSeek, Kimi, Doubao (Volcengine)
- Output in 149+ languages (ISO/BCP-47, filterable prompt-language picker)
- **Thinking coins** (思维币): optional trial-school wallet for LLM usage metering; daily login bucket expires at Beijing midnight (no rollover) — see [docs/architecture/thinking_coins.md](docs/architecture/thinking_coins.md)

**MindMate, MindBot & Kitty**

- **Kitty Agent**: voice and canvas control on the desktop canvas and mobile `/m/kitty` (always on)
- **MindMate**: Dify-backed AI chat with SSE streaming, diagram preview cache, and canvas navigation handoff
- **MindBot**: DingTalk HTTP robot → Dify per-organization config; pair-code account binding; unified conversation history with web MindMate
- **Document Summary** (文档总结): canvas panel that ingests documents, images, web URLs, and chat transcripts into a session package and generates RAG-backed mind maps
- **Chat handoff**: pairing codes on the 聊天记录 tab; Windows desktop helper at [clients/file-reader/](clients/file-reader/) for WeChat/DingTalk export ingest

**Canvas Editor**

- Interactive canvas with export (PNG, SVG, PDF, JSON)
- KaTeX math rendering in diagram labels (mhchem for chemistry notation)
- Branch drag-and-drop (long-press to reparent or swap nodes)
- Presentation mode with pointer, hand, laser, spotlight (size presets), highlighter, pen, and countdown timer
- 思维讲堂: canvas tour and slide lecture (幻灯片讲解 is always available)
- Learning sheet float bar: custom pick and random blank sessions
- Auto-save with dirty/saving indicators and relative timestamps
- Diagram snapshots: up to 10 point-in-time versions per diagram with click-to-recall
- Canvas history baseline: first edit is undoable; session reset clears ephemeral state
- Text alignment and rich text-style toolbar
- Mind map canvas: ribbon + status-bar chrome, orthogonal edges, adaptive branch gaps, e-blackboard chrome, Document Summary panel
- Mobile web shell (`/m/*`) with touch pinch-zoom and pane pan

**Collaboration & Platform**

- Online canvas collaboration (WebSocket, Redis live-spec merge)
- Workshop Chat (研习社): school-scoped real-time channels, topics, DMs, reactions, and file attachments
- **Showcase** (案例广场): community case gallery with teaching-design / diagram publish, AI copy, Office→PDF preview, cover job manifesto, and admin moderation — see [services/showcase/README.md](services/showcase/README.md)
- International landing page with Chinese / International UI version toggle
- Knowledge Space: personal folders stored as markdown on Aliyun OSS and retrieved through VibeFlow
- Library with image-based document viewing
- Teacher usage tracking

**Internationalization**

- 79 bundled UI locales. Settings → Interface language lists 45 of them. A language that is not Chinese shows its Chinese name beside the native name
- Prompt output language independent of UI language

**Security & Auth**

- Optional **AbuseIPDB** and **Fail2ban** integration — see [docs/FAIL2BAN_SETUP.md](docs/FAIL2BAN_SETUP.md)
- JWT and API key authentication with Redis cache-aside (5-minute TTL, SHA-256 fingerprinting)
- **OAuth QR login** (WeChat on by default once AppID/Secret are set; DingTalk per school) — see [docs/architecture/oauth_qr_login.md](docs/architecture/oauth_qr_login.md)
- **DingTalk pair-code binding** — rotating 6-digit codes via MindBot; see [docs/architecture/dingtalk_account_binding.md](docs/architecture/dingtalk_account_binding.md)
- CSRF double-submit protection; CSP script nonce on SPA shell (no `'unsafe-inline'` for scripts)
- Captcha on password change; sessions revoked on password update
- Per-feature organization/user access rules (DB-backed, Redis-cached)
- Production startup guards: `DATABASE_URL` required; optional `REQUIRE_REDIS_AUTH`, `ALLOWED_HOSTS`, `COLLAB_FANOUT_ORIGIN_SECRET`
- OpenAPI schema served only when `DEBUG=True`
- Health endpoints require JWT; SSE errors do not expose stack traces

---

## Tech Stack

| Layer | Technologies |
|-------|--------------|
| **Frontend** | Vue 3.5, TypeScript, Vite 7, Tailwind CSS 4, Pinia, Vue Flow, KaTeX |
| **Backend** | Python 3.13, FastAPI, Uvicorn, Alembic |
| **Data** | PostgreSQL (JSONB), Redis 8+, Aliyun OSS (VibeFlow for personal knowledge) |
| **AI** | LangGraph, Dashscope (Qwen), Volcengine (Doubao, DeepSeek, Kimi), Dify |

---

## Quick Start

### Prerequisites

- Miniconda (Python 3.13+ env named `mindgraph`)
- Node.js and npm (latest; see [docs/NODE_NVM_SETUP.md](docs/NODE_NVM_SETUP.md))
- Redis 7.0+ (8.6+ recommended for key-memory histograms and VSET)
- PostgreSQL
- Aliyun OSS when Knowledge Space is on (VibeFlow watches the markdown objects; no local vector server)

### Installation

```bash
git clone https://github.com/lycosa9527/MindGraph.git
cd MindGraph

conda create -n mindgraph python=3.13 -y
conda activate mindgraph
pip install -r requirements.txt
python -m playwright install chromium

# Linux system packages: Redis, PostgreSQL, Playwright deps, Tesseract OCR
sudo -E env PATH="$PATH" "$(which python)" scripts/setup/setup.py

# Optional: install dashboard assets (ECharts, China GeoJSON, ip2region)
python scripts/setup/dashboard_install.py

# Frontend
cd frontend && npm install && npm run build && cd ..

# Configuration
cp env.example .env
# Edit .env: set QWEN_API_KEY, REDIS_URL, DATABASE_URL
# Knowledge Space also needs OSS_* (see env.example)
```

### Run

```bash
conda activate mindgraph
python main.py
```

Database schema migrations (Alembic) and PostgreSQL RLS role bootstrap run automatically on startup.

Default: `http://localhost:9527`

### Key Routes

| Route | Description |
|-------|-------------|
| `/` | Redirects based on UI version |
| `/mindmate` | AI chat and landing (Chinese version) |
| `/mindgraph` | Diagram gallery |
| `/canvas` | Interactive diagram editor |
| `/canvas?openDocSummary=1` | Canvas with Document Summary panel open |
| `/library` | Document library |
| `/workshop-chat` | Workshop Chat — real-time teacher collaboration |
| `/showcase` | Showcase — community case gallery |
| `/thinking-coins/upgrade` | Thinking coins upgrade / school consult |
| `/admin` | Admin panel (API keys, users, features, database) |
| `/docs` | API docs (when `DEBUG=True`) |
| `/m/*` | Mobile web shell |

---

## Configuration

Required environment variables:

```bash
QWEN_API_KEY=your-api-key
REDIS_URL=redis://localhost:6379/0
DATABASE_URL=postgresql+asyncpg://user:pass@localhost/mindgraph
PORT=9527
DEBUG=False
```

Notable feature flags (see `env.example` for full list):

| Flag | Default | Description |
|------|---------|-------------|
| `FEATURE_MINDBOT` | `True` | DingTalk MindBot → Dify |
| `FEATURE_SHOWCASE` | `True` | Showcase (案例广场) |
| `FEATURE_ZHIHUI` | `True` | ZhiHui text-to-image |
| `FEATURE_STUDENT_LEARNING_SPACE` | `True` | Classroom homework |
| `FEATURE_MINDMATE` | `False` | MindMate AI chat |
| `FEATURE_MINDAGENT` | `False` | MindAgent teaching workspace. Off on production until the module ships. |
| `FEATURE_TEACHING_WORKSPACE` | `False` | AI工作坊. Off: sidebar, canvas studio, `/teaching-workspace`, and `/api/teaching-workspace` stay closed. |
| `FEATURE_KNOWLEDGE_SPACE` | `False` | Personal knowledge (Aliyun OSS + VibeFlow; Celery ingests files) |
| `FEATURE_LIBRARY` | `False` | Library PDF viewer |
| `FEATURE_WORKSHOP_CHAT` | `False` | Workshop Chat (研习社) |
| `FEATURE_WECHAT_LOGIN` | `False` | WeChat QR login (platform-wide; production only — one Open Platform domain) |
| `FEATURE_DINGTALK_LOGIN` | `False` | DingTalk QR login (per school AppKey/Secret; enable on production) |
| `FEATURE_WORD_ADDIN` | `False` | Account Word add-in download + deploy zip (hosted `/word-addin/` shell stays on) |
| `FEATURE_THINKING_COINS` | `False` | Trial-tier org thinking coin wallet |
| `FEATURE_MCP_HTTP` | `False` | MCP Streamable HTTP at `/api/mcp` |
| `FEATURE_TRAINING` | `False` | Org training follow |
| `FEATURE_MIND_CLASSROOM_SLIDE_DECK` | `False` | 思维讲堂 slide lecture (visible but greyed until ready) |
| `FEATURE_VOD` | `False` | Admin online video library |
| `FEATURE_CLIP_TEACHING` | `False` | Sidebar clip teaching (切片式教学) |
| `FEATURE_MARKETS` | `False` | Market catalog. Thinking-coin Alipay packs follow `FEATURE_THINKING_COINS`. |
| `FEATURE_CONCEPT_MAP` | `False` | Concept maps (概念图). Off: gallery still shows the card; new blank canvases stay closed. |

Kitty Agent stays on in every deployment. Full flag list: `config/features_config.py`.

Production hardening: set `COLLAB_FANOUT_ORIGIN_SECRET` (shared across workers), `ALLOWED_HOSTS`, and see [docs/architecture/production_security_deploy.md](docs/architecture/production_security_deploy.md).

---

## API

**Generate PNG diagram (API Key):**

```bash
curl -X POST http://localhost:9527/api/generate_png \
  -H "Content-Type: application/json" \
  -H "X-API-Key: mg_your_key" \
  -d '{"prompt": "Compare cats and dogs", "language": "en"}'
```

API keys are created in the admin panel (`/admin`). See [docs/API_REFERENCE.md](docs/API_REFERENCE.md) for full documentation.

---

## Documentation

Index: [docs/README.md](docs/README.md). Tests: [tests/README.md](tests/README.md).

- [API Reference](docs/API_REFERENCE.md)
- [Changelog](CHANGELOG.md)
- [Canvas workshop architecture](docs/ARCHITECTURE.md)
- [Production Security Deploy](docs/architecture/production_security_deploy.md)
- [OAuth QR Login](docs/architecture/oauth_qr_login.md)
- [Thinking Coins](docs/architecture/thinking_coins.md)
- [Showcase](services/showcase/README.md)
- [Kitty](services/kitty/README.md)
- [DingTalk Account Binding](docs/architecture/dingtalk_account_binding.md)
- [Personal knowledge](docs/PERSONAL_KNOWLEDGE.md)
- [`.mg` file format](docs/MG_FILE_FORMAT.md)

---

## License

Proprietary (All Rights Reserved). See [LICENSE](LICENSE).

**北京思源智教科技有限公司** · Beijing Siyuan Zhijiao Technology Co., Ltd.

---

## Support

- [GitHub Issues](https://github.com/lycosa9527/MindGraph/issues)
