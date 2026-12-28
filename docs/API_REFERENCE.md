# MindGraph API Reference

**English** · [中文](zh/API_REFERENCE.md)

## Overview

MindGraph provides a RESTful API for generating AI-powered data visualizations from natural language prompts. The API features intelligent LLM-based classification, supports 10 diagram types, and provides both interactive graph generation and direct PNG export.

**Base URL**: `https://www.mindspringedu.com` (or your deployed server URL)  
**App version**: 5.180.299
**Architecture**: FastAPI with LLM classification

**Key Features**:
- **Smart Classification**: LLM-based diagram type detection
- **10 Diagram Types**: Thinking Maps (8), Mind Maps, and Concept Maps
- **Multi-language**: prompt output follows the request `language` (149 codes in `data/prompt_language_registry.json`). UI language is separate
- **Secure Authentication**: API key support for external integrations (`X-API-Key`)

External routes are mounted under `/api`.

## Authentication | 身份验证

MindGraph uses **API key authentication** for external service integrations (e.g., Dify, partners).  
MindGraph使用**API密钥认证**用于外部服务集成（如Dify、合作伙伴）。

```http
X-API-Key: your_generated_api_key_here
```

**How to get an API key | 如何获取API密钥:**
API keys are generated through the admin panel at `/admin` (admin account required).  
API密钥通过管理面板 `/admin` 生成（需要管理员账户）。

**Supported endpoints | 支持的端点:**
- ✅ `/api/generate_png` - PNG generation
- ✅ `/api/generate_graph` - Graph generation
- ✅ `/api/generate_dingtalk` - DingTalk integration
- ✅ `/api/generate-text-to-image` - ZhiHui text-to-image (Dify)
- ✅ `/api/zhihui/diagram-lesson` - ZhiHui mind-map → Wan lesson deck (Celery)
- ✅ `/api/zhihui/conversations` - ZhiHui conversation list/detail/delete
- ✅ `/api/generate_multi_*` - Multi-generation endpoints

**Example | 示例:**
```bash
# Production server
curl -X POST https://www.mindspringedu.com/api/generate_png \
  -H "Content-Type: application/json" \
  -H "X-API-Key: mg_example_REPLACE_WITH_YOUR_OWN_API_KEY" \
  -d '{"prompt": "Compare cats and dogs", "language": "en"}'

# Local development (localhost:9527)
# curl -X POST http://localhost:9527/api/generate_png ...
```

**Important Notes | 重要说明:**
- API keys have quotas and expiration dates (configurable in admin panel)  
  API密钥有配额和过期时间（可在管理面板配置）

---

### LLM Service Configuration | LLM服务配置

The API also requires LLM service API keys configured via environment variables:

- **QWEN_API_KEY**: Required for core functionality
- **DEEPSEEK_API_KEY**: Optional for enhanced features

## Endpoints

### 1. PNG Generation

Generates a PNG image directly from a text prompt.

```http
POST /api/generate_png
POST /generate_png
```

**Authentication**: Required (API key) | 必需（API密钥）  
**Note**: Both endpoints are supported for backward compatibility.

#### Request

**Headers:**
```
Content-Type: application/json
X-API-Key: your_api_key_here
```

**Body:**
```json
{
  "prompt": "Compare cats and dogs",
  "language": "zh",
  "style": {
    "theme": "modern",
    "colors": {
      "primary": "#4e79a7",
      "secondary": "#f28e2c"
    }
  }
}
```

#### Parameters

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `prompt` | string | ✅ | Natural language description of what to visualize |
| `language` | string | ❌ | Language code (`en` or `zh`). Defaults to `zh` (Chinese) |
| `style` | object | ❌ | Visual styling options |

#### Default Values

- **`language`**: Defaults to `"zh"` (Chinese) if not specified
- **`style`**: Uses professional default theme and color scheme if not specified
- **`prompt`**: **Required** - cannot be omitted or left blank

#### Style Options

```json
{
  "theme": "modern|classic|minimal|dark|light",
  "colors": {
    "primary": "#hex_color",
    "secondary": "#hex_color",
    "accent": "#hex_color"
  }
}
```

#### Response

Returns a PNG image file that can be displayed directly in a web browser, downloaded, or embedded in documents.

### 2. ZhiHui text-to-image (Dify)

Generates an image via DashScope Qwen Image 3.0 (`MultiModalConversation` / multimodal-generation), stores it on COS (Showcase-style private objects), records history for the admin **智绘** module, and returns markdown `![](url)`.

Supported models: `qwen-image-3.0-pro` (default), `qwen-image-3.0`, `qwen-image-2.1-pro`.

Uses DashScope `MultiModalConversation` (multimodal-generation). Failures map Bailian codes via the shared DashScope error parser (e.g. `DataInspectionFailed` → 400, throttling/arrears → 429); logs include DashScope `request_id` for model-monitor lookup.

```http
POST /api/generate-text-to-image
```

**Authentication**: Required (`X-API-Key` or JWT) — same generation API keys as `generate_dingtalk`.

**Production Endpoint**: `https://www.mindspringedu.com/api/generate-text-to-image`

#### Request

**Headers:**
```
Content-Type: application/json
X-API-Key: your_api_key_here
```

**Body:**
```json
{
  "prompt": "{{#sys.query#}}",
  "model": "qwen-image-3.0-pro",
  "language": "zh",
  "conversation_id": "{{#sys.conversation_id#}}",
  "dify_user_id": "{{#sys.user_id#}}"
}
```

#### Response

Plain text (not JSON):

```
![](https://www.mindspringedu.com/api/zhihui/assets/zhihui/generations/<uuid>.png?sig=...&exp=...)
```

Asset URLs are signed (long TTL). Prefer conversation APIs below; legacy admin list: `GET /api/zhihui/history`.

#### ZhiHui conversations (admin UI)

```http
GET /api/zhihui/conversations?offset=0&limit=50
GET /api/zhihui/conversations/{conversation_id}
DELETE /api/zhihui/conversations/{conversation_id}
POST /api/zhihui/conversations/{conversation_id}/resume
```

**Authentication**: Admin JWT. List/detail include `status`, `progress`, and ordered `generations` (poll target for background jobs). Delete cancels in-flight work, removes child generations/COS objects, and best-effort Celery revoke. Resume re-enqueues `failed`/`partial` diagram jobs that still have `lesson_plan_json` (idempotent continue from last slide). List also sweeps jobs stuck active longer than ~60 minutes.

#### ZhiHui diagram lesson (图示生图)

Starts a mind-map → learner PPT deck job: creates a `mode=diagram` conversation (`queued`), enqueues Celery `zhihui.run_diagram_lesson`, returns immediately. Pipeline uses `qwen3.7-plus` for lesson planning and DashScope Wan `wan2.7-image` async 组图; slides land on COS incrementally.

```http
POST /api/zhihui/diagram-lesson
```

**Authentication**: Super-admin JWT.

**Body:**
```json
{
  "diagram_id": "<saved mind map uuid>",
  "language": "zh"
}
```

**Response** `202 Accepted`:
```json
{
  "conversation_id": "<uuid>",
  "status": "queued",
  "celery_task_id": "<optional>"
}
```

Statuses: `queued` → `planning` → `generating` → `complete` | `partial` | `failed` (or `cancelled` on delete while running). Poll `GET /api/zhihui/conversations/{id}`. Pipeline resumes idempotently from persisted `lesson_plan_json` + slide indexes after worker requeue. Max **2** concurrent active diagram jobs per user (`429` when exceeded).

Mind maps only (`mindmap` / `mind_map`). Planner model override: `ZHIHUI_LESSON_PLANNER_MODEL` (default `qwen3.7-plus`).

### 3. DingTalk Integration

Generates a PNG image for DingTalk platform and returns markdown format with image URL.

```http
POST /api/generate_dingtalk
POST /generate_dingtalk
```

**Authentication**: Required (API key) | 必需（API密钥）

**Production Endpoint**: `https://www.mindspringedu.com/api/generate_dingtalk`  
**生产环境端点**: `https://www.mindspringedu.com/api/generate_dingtalk`

**Note**: Both endpoints are supported for backward compatibility.

#### Request

**Headers:**
```
Content-Type: application/json
X-API-Key: your_api_key_here
```

**Body:**
```json
{
  "prompt": "Compare cats and dogs",
  "language": "zh"
}
```

#### Parameters

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `prompt` | string | ✅ | Natural language description of what to visualize |
| `language` | string | ❌ | Language code (`en` or `zh`). Defaults to `zh` |

#### Response

Returns **plain text** in markdown image format (not JSON):

```
Content-Type: text/plain; charset=utf-8

![](https://www.mindspringedu.com/api/temp_images/dingtalk_a1b2c3d4_1692812345.png)
```

**Response Format**: The endpoint returns raw plain text (not JSON) containing markdown image syntax with an empty alt text field. This format is optimized for direct use in DingTalk messages.

**Example Response**:
```
![](https://www.mindspringedu.com/api/temp_images/dingtalk_346703f0_1760217144.png)
```

#### Important Notes

- **Plain Text Output**: Returns `Content-Type: text/plain`, not JSON - can be sent directly to DingTalk
- **Empty Alt Text**: Uses `![]()` format (empty brackets) to prevent duplicate text in DingTalk messages
- **Temporary Storage**: Images are stored temporarily and automatically cleaned up after 24 hours
- **Image Access**: Images are served through the `/api/temp_images/<filename>` endpoint
- **No Persistence**: Images are not permanently stored and will be lost after the cleanup period
- **Default Dimensions**: PNG exports use 1200x800 base dimensions with scale=2 for high quality

### 3. Interactive Graph Generation

Generates an interactive D3.js visualization with JSON data.

```http
POST /api/generate_graph
POST /generate_graph
```

**Authentication**: Required (API key) | 必需（API密钥）  
**Note**: Both endpoints are supported for backward compatibility.

#### Request

**Headers:**
```
Content-Type: application/json
X-API-Key: your_api_key_here
```

**Body:**
```json
{
  "prompt": "Compare traditional and modern education",
  "language": "en",
  "style": {
    "theme": "modern"
  }
}
```

#### Response

**Success (200):**
```json
{
  "status": "success",
  "data": {
    "type": "double_bubble_map",
    "svg_data": "...",
    "d3_config": {...},
    "metadata": {
      "prompt": "Compare traditional and modern education",
      "language": "en",
      "generated_at": "2024-01-01T00:00:00Z"
    }
  }
}
```

### 4. Multi-Model Generation (Parallel)

Generate diagrams using multiple LLM models in parallel for comparison.

```http
POST /api/generate_multi_parallel
```

**Authentication**: Required (API key) | 必需（API密钥）

#### Request

**Headers:**
```
Content-Type: application/json
X-API-Key: your_api_key_here
```

**Body:**
```json
{
  "prompt": "Compare cats and dogs",
  "language": "en",
  "models": ["qwen-turbo", "qwen-plus"]
}
```

#### Response

Returns results from all models as they complete:

```json
{
  "status": "success",
  "results": [
    {
      "model": "qwen-turbo",
      "data": {...},
      "timing": {"total_time": 2.1}
    },
    {
      "model": "qwen-plus",
      "data": {...},
      "timing": {"total_time": 3.5}
    }
  ]
}
```

### 5. Multi-Model Generation (Progressive)

Progressive parallel generation with Server-Sent Events (SSE) streaming.

```http
POST /api/generate_multi_progressive
```

**Authentication**: Required (API key) | 必需（API密钥）  
**Note**: Uses SSE for real-time progressive results.

#### Request

Same as parallel generation, but results stream as they complete.

### 6. Export PNG

Export existing graph data to PNG format.

```http
POST /api/export_png
```

**Authentication**: Required (API key) | 必需（API密钥）

#### Request

**Body:**
```json
{
  "graph_data": {...},
  "graph_type": "mind_map",
  "options": {
    "width": 1200,
    "height": 800,
    "scale": 2
  }
}
```

### 7. Health Check

Use `/status` for liveness, `/health` for version information, and authenticated `/health/all` for diagnostics.

```http
GET /health
GET /status
```

#### Response

**`/health` Response:**
```json
{
  "status": "ok",
  "version": "4.12.0"
}
```

**`/status` Response:**
```json
{
  "status": "ok"
}
```

## Integration Examples

### Dify Integration | Dify集成

**Integration Direction**: Dify → MindGraph  
**集成方向**: Dify → MindGraph

MindGraph provides seamless integration with Dify through HTTP POST requests. This section covers how to configure Dify (external service) to call MindGraph API endpoints for diagram generation.  
MindGraph通过HTTP POST请求提供与Dify的无缝集成。本节介绍如何配置Dify（外部服务）调用MindGraph API端点进行图表生成。

**Note**: MindGraph also uses Dify API internally for its AI Assistant feature (`/api/ai_assistant/stream`). That configuration is separate and managed via environment variables (`DIFY_API_KEY`, `DIFY_API_URL`, `DIFY_BACKUP_API_KEY`, `DIFY_BACKUP_API_URL`, `DIFY_TIMEOUT`).  
**注意**: MindGraph内部也使用Dify API来实现AI助手功能（`/api/ai_assistant/stream`）。该配置是独立的，通过环境变量（`DIFY_API_KEY`、`DIFY_API_URL`、`DIFY_BACKUP_API_KEY`、`DIFY_BACKUP_API_URL`、`DIFY_TIMEOUT`）进行管理。

#### Step 1: Generate API Key | 步骤1：生成API密钥

**Before integrating with Dify, generate an API key in MindGraph admin panel:**  
**在与Dify集成之前，在MindGraph管理面板中生成API密钥：**

Generate an API key through the admin panel at `/admin` (admin account required).  
通过管理面板 `/admin` 生成API密钥（需要管理员账户）。

---

#### Step 2: Configure Dify HTTP Node | 步骤2：配置Dify HTTP节点

**HTTP Request Node Configuration:**
- **URL**: `https://www.mindspringedu.com/api/generate_png`
- **Method**: `POST`
- **Headers**: 
  - `Content-Type: application/json`
  - **`X-API-Key: mg_xxxxx...`** ← **REQUIRED | 必需**

**Request Body:**
```json
{
  "prompt": "{{user_input}}"
}
```

**⚠️ Important | 重要提示:**
- You **MUST** include the `X-API-Key` header with your generated API key  
  你**必须**在请求头中包含带有生成的API密钥的`X-API-Key`
- Do **NOT** use `Authorization: Bearer` for Dify → MindGraph requests  
  对于Dify → MindGraph请求，**不要**使用`Authorization: Bearer`
- The API key format is: `X-API-Key: mg_xxxxx...`  
  API密钥格式为：`X-API-Key: mg_xxxxx...`

#### Step 3: Advanced Configuration (Optional) | 步骤3：高级配置（可选）

**With Language Detection:**
```json
{
  "prompt": "{{user_input}}",
  "language": "{{#if contains user_input '中文'}}zh{{else}}en{{/if}}"
}
```

**With Custom Styling:**
```json
{
  "prompt": "{{user_input}}",
  "language": "zh",
  "style": {
    "theme": "dark",
    "colors": {
      "primary": "#1976d2",
      "secondary": "#f28e2c"
    }
  }
}
```

**Complete Dify HTTP Node Example | 完整的Dify HTTP节点示例:**
```
URL: https://www.mindspringedu.com/api/generate_png
Method: POST
Headers:
  Content-Type: application/json
  X-API-Key: mg_example_REPLACE_WITH_YOUR_OWN_API_KEY
Body:
  {
    "prompt": "{{user_input}}",
    "language": "zh"
  }
```

#### Response Handling

**For PNG Images** (`/api/generate_png`): The response is a binary PNG image that can be directly displayed or saved.

**Content-Type**: `image/png`

**Example:**
```bash
# Save PNG response to file
curl -X POST https://www.mindspringedu.com/api/generate_png \
  -H "Content-Type: application/json" \
  -H "X-API-Key: mg_xxxxx" \
  -d '{"prompt": "Compare cats and dogs"}' \
  --output diagram.png
```

**For Interactive Diagrams** (`/api/generate_graph`): Returns JSON with diagram specification for frontend rendering.

**Content-Type**: `application/json`

**Response Format:**
```json
{
  "success": true,
  "spec": {
    "topic": "Climate Change",
    "concepts": [
      {"id": "1", "label": "Global Warming", "x": 100, "y": 200},
      {"id": "2", "label": "Carbon Emissions", "x": 300, "y": 200}
    ],
    "relationships": [
      {"source": "1", "target": "2", "label": "causes"}
    ]
  },
  "diagram_type": "mind_map",
  "language": "en",
  "extracted_topic": "Climate Change"
}
```

**Response Fields:**

| Field | Type | Description |
|-------|------|-------------|
| `success` | boolean | Whether generation succeeded |
| `spec` | object | Diagram specification with nodes, edges, and layout data |
| `diagram_type` | string | Detected/used diagram type (e.g., `mind_map`, `concept_map`, `double_bubble_map`) |
| `language` | string | Language used (`en` or `zh`) |
| `extracted_topic` | string | Main topic extracted from prompt |
| `error` | string | Error message if generation failed |
| `warning` | string | Warning message if partial recovery occurred |

**Note**: The `spec` object contains the complete diagram data structure that can be used to render the diagram in the frontend editor or export to PNG using `/api/export_png`.

## Endpoints

Generates an interactive D3.js visualization with JSON data.

```http
POST /api/generate_graph
POST /generate_graph
```

**Authentication**: Required (API key) | 必需（API密钥）  
**Note**: Both endpoints are supported for backward compatibility.

#### Request

**Headers:**
```
Content-Type: application/json
X-API-Key: your_api_key_here
```

**Body:**
```json
{
  "prompt": "Compare traditional and modern education",
  "language": "en",
  "style": {
    "theme": "modern"
  }
}
```

#### Response

**Success (200):**
```json
{
  "status": "success",
  "data": {
    "type": "double_bubble_map",
    "svg_data": "...",
    "d3_config": {...},
    "metadata": {
      "prompt": "Compare traditional and modern education",
      "language": "en",
      "generated_at": "2024-01-01T00:00:00Z"
    }
  }
}
```

### 5. Multi-Model Generation (Parallel)

Generate diagrams using multiple LLM models in parallel for comparison.

```http
POST /api/generate_multi_parallel
```

**Authentication**: Required (API key) | 必需（API密钥）

#### Request

**Headers:**
```
Content-Type: application/json
X-API-Key: your_api_key_here
```

**Body:**
```json
{
  "prompt": "Compare cats and dogs",
  "language": "en",
  "models": ["qwen-turbo", "qwen-plus"]
}
```

#### Response

Returns results from all models as they complete:

```json
{
  "status": "success",
  "results": [
    {
      "model": "qwen-turbo",
      "data": {...},
      "timing": {"total_time": 2.1}
    },
    {
      "model": "qwen-plus",
      "data": {...},
      "timing": {"total_time": 3.5}
    }
  ]
}
```

### 6. Multi-Model Generation (Progressive)

Progressive parallel generation with Server-Sent Events (SSE) streaming.

```http
POST /api/generate_multi_progressive
```

**Authentication**: Required (API key) | 必需（API密钥）  
**Note**: Uses SSE for real-time progressive results.

#### Request

Same as parallel generation, but results stream as they complete.

### 7. Export PNG

Export existing graph data to PNG format.

```http
POST /api/export_png
```

**Authentication**: Required (API key) | 必需（API密钥）

#### Request

**Body:**
```json
{
  "graph_data": {...},
  "graph_type": "mind_map",
  "options": {
    "width": 1200,
    "height": 800,
    "scale": 2
  }
}
```

### 8. Health Check

Use `/status` for liveness, `/health` for version information, and authenticated `/health/all` for diagnostics.

```http
GET /health
GET /status
```

#### Response

**`/health` Response:**
```json
{
  "status": "ok",
  "version": "4.12.0"
}
```

**`/status` Response:**
```json
{
  "status": "ok"
}
```

## Integration Examples

### Dify Integration | Dify集成

**Integration Direction**: Dify → MindGraph  
**集成方向**: Dify → MindGraph

MindGraph provides seamless integration with Dify through HTTP POST requests. This section covers how to configure Dify (external service) to call MindGraph API endpoints for diagram generation.  
MindGraph通过HTTP POST请求提供与Dify的无缝集成。本节介绍如何配置Dify（外部服务）调用MindGraph API端点进行图表生成。

**Note**: MindGraph also uses Dify API internally for its AI Assistant feature (`/api/ai_assistant/stream`). That configuration is separate and managed via environment variables (`DIFY_API_KEY`, `DIFY_API_URL`, `DIFY_BACKUP_API_KEY`, `DIFY_BACKUP_API_URL`, `DIFY_TIMEOUT`).  
**注意**: MindGraph内部也使用Dify API来实现AI助手功能（`/api/ai_assistant/stream`）。该配置是独立的，通过环境变量（`DIFY_API_KEY`、`DIFY_API_URL`、`DIFY_BACKUP_API_KEY`、`DIFY_BACKUP_API_URL`、`DIFY_TIMEOUT`）进行管理。

#### Step 1: Generate API Key | 步骤1：生成API密钥

**Before integrating with Dify, generate an API key in MindGraph admin panel:**  
**在与Dify集成之前，在MindGraph管理面板中生成API密钥：**

Generate an API key through the admin panel at `/admin` (admin account required).  
通过管理面板 `/admin` 生成API密钥（需要管理员账户）。

---

#### Step 2: Configure Dify HTTP Node | 步骤2：配置Dify HTTP节点

**HTTP Request Node Configuration:**
- **URL**: `https://www.mindspringedu.com/api/generate_png`
- **Method**: `POST`
- **Headers**: 
  - `Content-Type: application/json`
  - **`X-API-Key: mg_xxxxx...`** ← **REQUIRED | 必需**

**Request Body:**
```json
{
  "prompt": "{{user_input}}"
}
```

**⚠️ Important | 重要提示:**
- You **MUST** include the `X-API-Key` header with your generated API key  
  你**必须**在请求头中包含带有生成的API密钥的`X-API-Key`
- Do **NOT** use `Authorization: Bearer` for Dify → MindGraph requests  
  对于Dify → MindGraph请求，**不要**使用`Authorization: Bearer`
- The API key format is: `X-API-Key: mg_xxxxx...`  
  API密钥格式为：`X-API-Key: mg_xxxxx...`

#### Step 3: Advanced Configuration (Optional) | 步骤3：高级配置（可选）

**With Language Detection:**
```json
{
  "prompt": "{{user_input}}",
  "language": "{{#if contains user_input '中文'}}zh{{else}}en{{/if}}"
}
```

**With Custom Styling:**
```json
{
  "prompt": "{{user_input}}",
  "language": "zh",
  "style": {
    "theme": "dark",
    "colors": {
      "primary": "#1976d2",
      "secondary": "#f28e2c"
    }
  }
}
```

**Complete Dify HTTP Node Example | 完整的Dify HTTP节点示例:**
```
URL: https://www.mindspringedu.com/api/generate_png
Method: POST
Headers:
  Content-Type: application/json
  X-API-Key: mg_example_REPLACE_WITH_YOUR_OWN_API_KEY
Body:
  {
    "prompt": "{{user_input}}",
    "language": "zh"
  }
```

#### Response Handling

**For PNG Images** (`/api/generate_png`): The response is a binary PNG image that can be directly displayed or saved.

**Content-Type**: `image/png`

**Example:**
```bash
# Save PNG response to file
curl -X POST https://www.mindspringedu.com/api/generate_png \
  -H "Content-Type: application/json" \
  -H "X-API-Key: mg_xxxxx" \
  -d '{"prompt": "Compare cats and dogs"}' \
  --output diagram.png
```

**For Interactive Diagrams** (`/api/generate_graph`): Returns JSON with diagram specification for frontend rendering.

**Content-Type**: `application/json`

**Response Format:**
```json
{
  "success": true,
  "spec": {
    "topic": "Climate Change",
    "concepts": [
      {"id": "1", "label": "Global Warming", "x": 100, "y": 200},
      {"id": "2", "label": "Carbon Emissions", "x": 300, "y": 200}
    ],
    "relationships": [
      {"source": "1", "target": "2", "label": "causes"}
    ]
  },
  "diagram_type": "mind_map",
  "language": "en",
  "extracted_topic": "Climate Change"
}
```

**Response Fields:**

| Field | Type | Description |
|-------|------|-------------|
| `success` | boolean | Whether generation succeeded |
| `spec` | object | Diagram specification with nodes, edges, and layout data |
| `diagram_type` | string | Detected/used diagram type (e.g., `mind_map`, `concept_map`, `double_bubble_map`) |
| `language` | string | Language used (`en` or `zh`) |
| `extracted_topic` | string | Main topic extracted from prompt |
| `error` | string | Error message if generation failed |
| `warning` | string | Warning message if partial recovery occurred |

**Note**: The `spec` object contains the complete diagram data structure that can be used to render the diagram in the frontend editor or export to PNG using `/api/export_png`.

### Python Integration

**With API Key Authentication:**
```python
import requests

def generate_png(prompt, api_key, language="zh", style=None):
    # Production server
    url = "https://www.mindspringedu.com/api/generate_png"
    # Local development: url = "http://localhost:9527/api/generate_png"
    
    headers = {
        "Content-Type": "application/json",
        "X-API-Key": api_key  # API Key authentication
    }
    
    payload = {
        "prompt": prompt,
        "language": language
    }
    
    if style:
        payload["style"] = style
    
    response = requests.post(url, json=payload, headers=headers)
    
    if response.status_code == 200:
        with open("generated_graph.png", "wb") as f:
            f.write(response.content)
        return "generated_graph.png"
    else:
        error = response.json()
        raise Exception(f"API Error: {error['error']}")

# Usage
api_key = "mg_example_REPLACE_WITH_YOUR_OWN_API_KEY"  # Your generated API key
filename = generate_png("Compare cats and dogs", api_key, "zh", {"theme": "modern"})
print(f"Graph saved as: {filename}")
```

### JavaScript/Node.js Integration

**With API Key Authentication:**
```javascript
const axios = require('axios');
const fs = require('fs');

async function generatePNG(prompt, apiKey, language = 'zh', style = null) {
    const payload = { prompt, language };
    if (style) payload.style = style;
    
    // Production server
    const response = await axios.post('https://www.mindspringedu.com/api/generate_png', payload, {
    // Local development: const response = await axios.post('http://localhost:9527/api/generate_png', payload, {
        headers: {
            'Content-Type': 'application/json',
            'X-API-Key': apiKey  // API Key authentication
        },
        responseType: 'arraybuffer'
    });
    
    fs.writeFileSync('generated_graph.png', response.data);
    return 'generated_graph.png';
}

// Usage
const apiKey = 'mg_example_REPLACE_WITH_YOUR_OWN_API_KEY';  // Your generated API key
generatePNG('Compare cats and dogs', apiKey, 'en', { theme: 'modern' })
    .then(filename => console.log(`Graph saved as: ${filename}`))
    .catch(error => console.error('Error:', error));
```


## Supported Visualization Types

MindGraph supports 10 diagram types with intelligent LLM-based classification.

### Smart Classification

The system correctly distinguishes between what users want to **create** vs what the diagram is **about**:

| User Input | Detected Type | Topic | Explanation |
|------------|---------------|--------|-------------|
| `"生成一个关于概念图的思维导图"` | `mind_map` | concept maps | User wants to CREATE a mind map ABOUT concept maps |
| `"生成一个关于思维导图的概念图"` | `concept_map` | mind maps | User wants to CREATE a concept map ABOUT mind maps |
| `"create a bubble map about double bubble maps"` | `bubble_map` | double bubble maps | User wants to CREATE a bubble map ABOUT double bubbles |
| `"compare cats and dogs"` | `double_bubble_map` | cats vs dogs | Comparison intent automatically detected |

### Thinking Maps

| Type | Description | Best For | Example Prompt |
|------|-------------|----------|----------------|
| **Bubble Map** | Central topic with connected attributes | Describing characteristics | "Define artificial intelligence" |
| **Circle Map** | Outer boundary with central topic | Defining topics in context | "What is climate change?" |
| **Double Bubble Map** | Two topics with shared/unique characteristics | Comparing and contrasting | "Compare cats and dogs" |
| **Brace Map** | Whole-to-part relationships | Breaking down concepts | "Parts of a computer" |
| **Flow Map** | Sequence of events | Processes and timelines | "How to make coffee" |
| **Multi-Flow Map** | Cause and effect relationships | Analyzing consequences | "Effects of climate change" |
| **Bridge Map** | Analogical relationships | Showing similarities | "Learning is like building" |

#### Flow Map Enhancements

The Flow Map features optimized layout with adaptive spacing and professional design:

**Key Features:**
- **Adaptive Spacing**: Canvas dimensions automatically adjust to content
- **Smart Positioning**: Substeps positioned first, then main steps align to their groups
- **Professional Design**: Clean, compact layout without sacrificing readability

**Example Flow Map Prompt:**
```json
{
  "prompt": "制作咖啡的流程图",
  "language": "zh"
}
```

### Mind Maps & Concept Maps

| Type | Description | Best For | Example Prompt |
|------|-------------|----------|----------------|
| **Mind Map** | Clockwise branch positioning with smart alignment | Brainstorming and topic exploration | "Create a mind map about climate change" |
| **Concept Map** | Advanced relationship mapping with optimized spacing | Complex concept relationships | "Show relationships in artificial intelligence" |
| **Tree Map** | Hierarchical rectangles for nested data | Organizational structures and hierarchies | "Company organization structure" |

### Diagram Specification Formats

Each diagram type has a specific JSON structure. The API automatically normalizes field names to match renderer expectations.

#### Field Mapping Table

| Diagram Type | API Returns | Renderer Expects | Normalization |
|--------------|-------------|------------------|---------------|
| **bubble_map** | `topic`, `attributes` | `topic`, `attributes` | None needed |
| **circle_map** | `topic`, `context` | `topic`, `context` | `contexts` → `context` (if present) |
| **double_bubble_map** | `left`, `right`, `similarities`, `left_differences`, `right_differences` | `left`, `right`, `similarities`, `left_differences`, `right_differences` | `left_topic` → `left`, `right_topic` → `right` |
| **brace_map** | `topic`, `parts` | `whole`, `parts` | `topic` → `whole` |
| **bridge_map** | `relating_factor`, `analogies` | `relating_factor`, `analogies` | None needed |
| **tree_map** | `topic`, `children` | `topic`, `children` | `categories` → `children` (fallback normalization if present) |
| **flow_map** | `title`, `steps`, `substeps` | `title`, `steps`, `substeps` | None needed |
| **multi_flow_map** | `event`, `causes`, `effects` | `event`, `causes`, `effects` | None needed |
| **mind_map** | `topic`, `children` | `topic`, `children`, `_layout` | Requires `_layout` enhancement (automatic) |
| **concept_map** | `type`, `focus_question`, `nodes`, `connections` | `type`, `focus_question`, `nodes`, `connections` | Leftover `{topic, concepts, relationships}` compiles to the Novak canvas |

#### Detailed Spec Formats

**Bubble Map** (`bubble_map`):
```json
{
  "topic": "Artificial Intelligence",
  "attributes": ["intelligent", "adaptive", "learning", "automated"]
}
```

**Circle Map** (`circle_map`):
```json
{
  "topic": "Climate Change",
  "context": ["global warming", "carbon emissions", "rising sea levels"]
}
```

**Double Bubble Map** (`double_bubble_map`):
```json
{
  "left": "Cats",
  "right": "Dogs",
  "similarities": ["mammals", "pets", "carnivores"],
  "left_differences": ["independent", "nocturnal"],
  "right_differences": ["social", "diurnal"]
}
```

**Brace Map** (`brace_map`):
```json
{
  "whole": "Computer",
  "parts": [
    {"name": "CPU", "subparts": [{"name": "Processor"}, {"name": "Cache"}]},
    {"name": "Memory", "subparts": [{"name": "RAM"}, {"name": "ROM"}]}
  ]
}
```
*Note: API accepts `topic` field which is automatically converted to `whole`*

**Bridge Map** (`bridge_map`):
```json
{
  "relating_factor": "as",
  "analogies": [
    {"left": "Book", "right": "Library", "id": 0},
    {"left": "Song", "right": "Album", "id": 1}
  ]
}
```

**Tree Map** (`tree_map`):
```json
{
  "topic": "Food Categories",
  "children": [
    {"id": "cat-1", "label": "Fruits", "children": [
      {"id": "item-1", "label": "Apple"},
      {"id": "item-2", "label": "Banana"}
    ]},
    {"id": "cat-2", "label": "Vegetables", "children": [
      {"id": "item-3", "label": "Carrot"}
    ]}
  ]
}
```

**Flow Map** (`flow_map`):
```json
{
  "title": "Coffee Making Process",
  "steps": ["Prepare", "Brew", "Serve"],
  "substeps": [
    {"step": "Prepare", "substeps": ["Grind beans", "Heat water"]},
    {"step": "Brew", "substeps": ["Pour water", "Steep"]}
  ]
}
```

**Multi-Flow Map** (`multi_flow_map`):
```json
{
  "event": "Climate Change",
  "causes": ["Carbon emissions", "Deforestation"],
  "effects": ["Rising temperatures", "Sea level rise"]
}
```

**Mind Map** (`mind_map`):
```json
{
  "topic": "Climate Change",
  "children": [
    {
      "label": "Causes",
      "children": [
        {"label": "Carbon emissions"},
        {"label": "Deforestation"}
      ]
    }
  ],
  "_layout": {
    "positions": {...},
    "connections": [...]
  }
}
```
*Note: `_layout` is automatically generated by the API for mind maps*

**Concept Map** (`concept_map`):
```json
{
  "type": "concept_map",
  "focus_question": "What is artificial intelligence?",
  "topic": "Focus question: What is artificial intelligence?",
  "nodes": [
    {"id": "focus-question", "type": "topic", "text": "Focus question: What is artificial intelligence?"},
    {"id": "c0", "type": "branch", "text": "Machine Learning"},
    {"id": "lp0", "type": "linking_phrase", "text": "includes"},
    {"id": "c1", "type": "branch", "text": "Neural Networks"}
  ],
  "connections": [
    {"source": "c0", "target": "lp0"},
    {"source": "lp0", "target": "c1"}
  ]
}
```

### Diagram Classification Intelligence

The LLM classification system uses semantic understanding with robust fallback:

1. **Primary**: LLM-based semantic classification using qwen-turbo (1.5s avg)
2. **Fallback**: Intelligent keyword-based detection with priority patterns
3. **Edge Cases**: Handles complex prompts like "生成关于X的Y图" correctly

**Supported Languages**: 
- **English**: Full support with native prompts
- **Chinese**: Complete localization with cultural context understanding

## Error Handling

### HTTP Status Codes

| Code | Description | Common Causes |
|------|-------------|---------------|
| **200** | Success | Request processed successfully |
| **400** | Bad Request | Invalid prompt, missing parameters, or unsupported language |
| **401** | Unauthorized | Missing or invalid API key |
| **403** | Forbidden | Valid authentication but insufficient permissions |
| **500** | Internal Server Error | Server-side processing error, API service unavailable |

### Error Response Format

```json
{
  "error": "Detailed error description",
  "status": "error",
  "code": "ERROR_CODE",
  "timestamp": "2024-01-01T00:00:00Z",
  "details": {
    "parameter": "Additional error context",
    "suggestion": "How to fix the error"
  }
}
```

## API Quotas

API keys support configurable quotas:

- **Quota Limit**: Set per API key (configurable in admin panel)
- **Usage Tracking**: Automatic usage counting per key
- **Expiration**: Optional expiration dates per key
- **Note**: Internal rate limiting applies to external LLM services (Dashscope)

## Best Practices

### Prompt Engineering

- **Be Specific**: "Compare renewable vs fossil fuel energy sources" vs "energy"
- **Include Context**: "Show monthly sales trends for Q4 2023"
- **Specify Chart Type**: "Create a bar chart comparing sales by region"

### Request Body Optimization

- **Start Simple**: Begin with just the `prompt` field, add complexity as needed
- **Use Defaults**: Leverage automatic defaults for language and styling
- **Minimal Requests**: `{"prompt": "your text"}` works perfectly for most use cases

### Error Handling

- Always check HTTP status codes
- Implement retry logic for 5xx errors
- Provide user-friendly error messages

## Troubleshooting

### Common Issues

1. **PNG Generation Fails**
   - Check Playwright browser installation: `python -m playwright install chromium`
   - Verify system has sufficient memory
   - Check logs for detailed error messages

2. **API Timeout**
   - Increase timeout settings for complex prompts
   - Check network connectivity
   - Verify server performance

3. **Image Quality Issues**
   - Adjust D3.js configuration parameters
   - Use higher resolution settings
   - Check browser compatibility

### Getting Help

- Check application logs in the `logs/` directory
- Check dependencies manually: `pip list`, `node --version`, `npm --version`
- Review error messages for specific guidance
- Check system resources and API service status

## Additional Information

For detailed changelog and version history, see the [CHANGELOG.md](../CHANGELOG.md).

For more information, see the [main documentation](../README.md).
