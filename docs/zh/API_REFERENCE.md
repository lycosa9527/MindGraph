# MindGraph API 参考

**中文** · [English](../API_REFERENCE.md)

## 概述

MindGraph 提供 RESTful API，可根据自然语言提示生成由 AI 驱动的数据可视化。该 API 具备基于 LLM 的智能分类，支持 10 种图示类型，并同时提供交互式图形生成与直接 PNG 导出。

**基础 URL**：`https://www.mindspringedu.com`（或你部署的服务器 URL）  
**应用版本**：5.180.299
**架构**：FastAPI，配合 LLM 分类

**主要特性**：
- **智能分类**：基于 LLM 的图示类型检测
- **10 种图示类型**：思维图（8 种）、思维导图与概念图
- **多语言**：提示词输出跟随请求中的 `language`（`data/prompt_language_registry.json` 中有 149 个代码）。界面语言另行设置
- **安全认证**：为外部集成提供 API 密钥支持（`X-API-Key`）

外部路由挂载在 `/api` 下。

## 身份验证

MindGraph 对外部服务集成（例如 Dify、合作伙伴）使用 **API 密钥认证**。

```http
X-API-Key: your_generated_api_key_here
```

**如何获取 API 密钥：**
API 密钥通过管理面板 `/admin` 生成（需要管理员账户）。

**支持的端点：**
- ✅ `/api/generate_png` - PNG 生成
- ✅ `/api/generate_graph` - 图形生成
- ✅ `/api/generate_dingtalk` - 钉钉集成
- ✅ `/api/generate-text-to-image` - 智绘文生图（Dify）
- ✅ `/api/zhihui/diagram-lesson` - 智绘思维导图 → 万相课件（Celery）
- ✅ `/api/zhihui/conversations` - 智绘会话列表/详情/删除
- ✅ `/api/generate_multi_*` - 多模型生成端点

**示例：**
```bash
# 生产服务器
curl -X POST https://www.mindspringedu.com/api/generate_png \
  -H "Content-Type: application/json" \
  -H "X-API-Key: mg_example_REPLACE_WITH_YOUR_OWN_API_KEY" \
  -d '{"prompt": "Compare cats and dogs", "language": "en"}'

# 本地开发（localhost:9527）
# curl -X POST http://localhost:9527/api/generate_png ...
```

**重要说明：**
- API 密钥有配额和过期时间（可在管理面板配置）

---

### LLM 服务配置

API 还需要通过环境变量配置 LLM 服务 API 密钥：

- **QWEN_API_KEY**：核心功能必需
- **DEEPSEEK_API_KEY**：增强功能可选

## 端点

### 1. PNG 生成

根据文本提示直接生成 PNG 图像。

```http
POST /api/generate_png
POST /generate_png
```

**认证**：必需（API 密钥）  
**说明**：为向后兼容，两个端点均受支持。

#### 请求

**请求头：**
```
Content-Type: application/json
X-API-Key: your_api_key_here
```

**请求体：**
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

#### 参数

| 参数 | 类型 | 必需 | 说明 |
|-----------|------|----------|-------------|
| `prompt` | string | ✅ | 要可视化内容的自然语言描述 |
| `language` | string | ❌ | 语言代码（`en` 或 `zh`）。默认为 `zh`（中文） |
| `style` | object | ❌ | 视觉样式选项 |

#### 默认值

- **`language`**：未指定时默认为 `"zh"`（中文）
- **`style`**：未指定时使用专业默认主题与配色
- **`prompt`**：**必需** — 不可省略或留空

#### 样式选项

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

#### 响应

返回 PNG 图像文件，可直接在网页浏览器中显示、下载或嵌入文档。

### 2. 智绘文生图（Dify）

通过 DashScope Qwen Image 3.0（`MultiModalConversation` / multimodal-generation）生成图像，存储到 COS（Showcase 风格的私有对象），为管理端 **智绘** 模块记录历史，并返回 markdown `![](url)`。

支持的模型：`qwen-image-3.0-pro`（默认）、`qwen-image-3.0`、`qwen-image-2.1-pro`。

使用 DashScope `MultiModalConversation`（multimodal-generation）。失败时通过共享的 DashScope 错误解析器映射百炼错误码（例如 `DataInspectionFailed` → 400，限流/欠费 → 429）；日志包含 DashScope `request_id`，便于在模型监控中查找。

```http
POST /api/generate-text-to-image
```

**认证**：必需（`X-API-Key` 或 JWT）— 与 `generate_dingtalk` 使用相同的生成 API 密钥。

**生产环境端点**：`https://www.mindspringedu.com/api/generate-text-to-image`

#### 请求

**请求头：**
```
Content-Type: application/json
X-API-Key: your_api_key_here
```

**请求体：**
```json
{
  "prompt": "{{#sys.query#}}",
  "model": "qwen-image-3.0-pro",
  "language": "zh",
  "conversation_id": "{{#sys.conversation_id#}}",
  "dify_user_id": "{{#sys.user_id#}}"
}
```

#### 响应

纯文本（不是 JSON）：

```
![](https://www.mindspringedu.com/api/zhihui/assets/zhihui/generations/<uuid>.png?sig=...&exp=...)
```

资源 URL 已签名（较长 TTL）。优先使用下方的会话 API；旧版管理列表：`GET /api/zhihui/history`。

#### 智绘会话（管理界面）

```http
GET /api/zhihui/conversations?offset=0&limit=50
GET /api/zhihui/conversations/{conversation_id}
DELETE /api/zhihui/conversations/{conversation_id}
POST /api/zhihui/conversations/{conversation_id}/resume
```

**认证**：管理员 JWT。列表/详情包含 `status`、`progress` 以及有序的 `generations`（后台任务的轮询目标）。删除会取消进行中的工作，移除子生成记录/COS 对象，并尽力撤销 Celery 任务。恢复会重新入队仍保留 `lesson_plan_json` 的 `failed`/`partial` 图示任务（从上一张幻灯片幂等继续）。列表还会清理处于活动状态超过约 60 分钟的卡住任务。

#### 智绘图示课件（图示生图）

启动思维导图 → 学习者 PPT 课件任务：创建 `mode=diagram` 会话（`queued`），入队 Celery `zhihui.run_diagram_lesson`，并立即返回。流水线使用 `qwen3.7-plus` 做课件规划，以及 DashScope 万相 `wan2.7-image` 异步组图；幻灯片会逐步写入 COS。

```http
POST /api/zhihui/diagram-lesson
```

**认证**：超级管理员 JWT。

**请求体：**
```json
{
  "diagram_id": "<saved mind map uuid>",
  "language": "zh"
}
```

**响应** `202 Accepted`：
```json
{
  "conversation_id": "<uuid>",
  "status": "queued",
  "celery_task_id": "<optional>"
}
```

状态：`queued` → `planning` → `generating` → `complete` | `partial` | `failed`（运行中删除则为 `cancelled`）。轮询 `GET /api/zhihui/conversations/{id}`。工作进程重新入队后，流水线会从已持久化的 `lesson_plan_json` 与幻灯片索引幂等恢复。每位用户最多同时有 **2** 个活动图示任务（超出时返回 `429`）。

仅支持思维导图（`mindmap` / `mind_map`）。规划模型覆盖：`ZHIHUI_LESSON_PLANNER_MODEL`（默认 `qwen3.7-plus`）。

### 3. 钉钉集成

为钉钉平台生成 PNG 图像，并以带图像 URL 的 markdown 格式返回。

```http
POST /api/generate_dingtalk
POST /generate_dingtalk
```

**认证**：必需（API 密钥）

**生产环境端点**：`https://www.mindspringedu.com/api/generate_dingtalk`

**说明**：为向后兼容，两个端点均受支持。

#### 请求

**请求头：**
```
Content-Type: application/json
X-API-Key: your_api_key_here
```

**请求体：**
```json
{
  "prompt": "Compare cats and dogs",
  "language": "zh"
}
```

#### 参数

| 参数 | 类型 | 必需 | 说明 |
|-----------|------|----------|-------------|
| `prompt` | string | ✅ | 要可视化内容的自然语言描述 |
| `language` | string | ❌ | 语言代码（`en` 或 `zh`）。默认为 `zh` |

#### 响应

以 markdown 图像格式返回 **纯文本**（不是 JSON）：

```
Content-Type: text/plain; charset=utf-8

![](https://www.mindspringedu.com/api/temp_images/dingtalk_a1b2c3d4_1692812345.png)
```

**响应格式**：该端点返回原始纯文本（不是 JSON），其中包含 alt 文本为空的 markdown 图像语法。此格式针对在钉钉消息中直接使用进行了优化。

**响应示例**：
```
![](https://www.mindspringedu.com/api/temp_images/dingtalk_346703f0_1760217144.png)
```

#### 重要说明

- **纯文本输出**：返回 `Content-Type: text/plain`，不是 JSON — 可直接发送到钉钉
- **空 Alt 文本**：使用 `![]()` 格式（空括号），避免钉钉消息中出现重复文字
- **临时存储**：图像临时存储，24 小时后自动清理
- **图像访问**：图像通过 `/api/temp_images/<filename>` 端点提供
- **不持久化**：图像不会永久存储，清理周期过后即丢失
- **默认尺寸**：PNG 导出使用 1200x800 基础尺寸，scale=2 以保证高质量

### 3. 交互式图形生成

生成带 JSON 数据的交互式 D3.js 可视化。

```http
POST /api/generate_graph
POST /generate_graph
```

**认证**：必需（API 密钥）  
**说明**：为向后兼容，两个端点均受支持。

#### 请求

**请求头：**
```
Content-Type: application/json
X-API-Key: your_api_key_here
```

**请求体：**
```json
{
  "prompt": "Compare traditional and modern education",
  "language": "en",
  "style": {
    "theme": "modern"
  }
}
```

#### 响应

**成功（200）：**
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

### 4. 多模型生成（并行）

并行使用多个 LLM 模型生成图示以便比较。

```http
POST /api/generate_multi_parallel
```

**认证**：必需（API 密钥）

#### 请求

**请求头：**
```
Content-Type: application/json
X-API-Key: your_api_key_here
```

**请求体：**
```json
{
  "prompt": "Compare cats and dogs",
  "language": "en",
  "models": ["qwen-turbo", "qwen-plus"]
}
```

#### 响应

各模型完成后返回全部结果：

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

### 5. 多模型生成（渐进式）

使用服务器发送事件（SSE）流式传输的渐进式并行生成。

```http
POST /api/generate_multi_progressive
```

**认证**：必需（API 密钥）  
**说明**：使用 SSE 实时返回渐进结果。

#### 请求

与并行生成相同，但结果在完成时流式返回。

### 6. 导出 PNG

将现有图形数据导出为 PNG 格式。

```http
POST /api/export_png
```

**认证**：必需（API 密钥）

#### 请求

**请求体：**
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

### 7. 健康检查

使用 `/status` 做存活探测，`/health` 获取版本信息，以及需认证的 `/health/all` 做诊断。

```http
GET /health
GET /status
```

#### 响应

**`/health` 响应：**
```json
{
  "status": "ok",
  "version": "4.12.0"
}
```

**`/status` 响应：**
```json
{
  "status": "ok"
}
```

## 集成示例

### Dify 集成

**集成方向**：Dify → MindGraph

MindGraph 通过 HTTP POST 请求与 Dify 无缝集成。本节说明如何配置 Dify（外部服务）以调用 MindGraph API 端点生成图示。

**注意**：MindGraph 内部也使用 Dify API 实现 AI 助手功能（`/api/ai_assistant/stream`）。该配置是独立的，通过环境变量（`DIFY_API_KEY`、`DIFY_API_URL`、`DIFY_BACKUP_API_KEY`、`DIFY_BACKUP_API_URL`、`DIFY_TIMEOUT`）进行管理。

#### 步骤 1：生成 API 密钥

**在与 Dify 集成之前，在 MindGraph 管理面板中生成 API 密钥：**

通过管理面板 `/admin` 生成 API 密钥（需要管理员账户）。

---

#### 步骤 2：配置 Dify HTTP 节点

**HTTP 请求节点配置：**
- **URL**：`https://www.mindspringedu.com/api/generate_png`
- **方法**：`POST`
- **请求头**： 
  - `Content-Type: application/json`
  - **`X-API-Key: mg_xxxxx...`** ← **必需**

**请求体：**
```json
{
  "prompt": "{{user_input}}"
}
```

**⚠️ 重要提示：**
- 你**必须**在请求头中包含带有生成的 API 密钥的 `X-API-Key`
- 对于 Dify → MindGraph 请求，**不要**使用 `Authorization: Bearer`
- API 密钥格式为：`X-API-Key: mg_xxxxx...`

#### 步骤 3：高级配置（可选）

**带语言检测：**
```json
{
  "prompt": "{{user_input}}",
  "language": "{{#if contains user_input '中文'}}zh{{else}}en{{/if}}"
}
```

**带自定义样式：**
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

**完整的 Dify HTTP 节点示例：**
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

#### 响应处理

**对于 PNG 图像**（`/api/generate_png`）：响应是二进制 PNG 图像，可直接显示或保存。

**Content-Type**：`image/png`

**示例：**
```bash
# 将 PNG 响应保存到文件
curl -X POST https://www.mindspringedu.com/api/generate_png \
  -H "Content-Type: application/json" \
  -H "X-API-Key: mg_xxxxx" \
  -d '{"prompt": "Compare cats and dogs"}' \
  --output diagram.png
```

**对于交互式图示**（`/api/generate_graph`）：返回 JSON，其中包含供前端渲染的图示规格。

**Content-Type**：`application/json`

**响应格式：**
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

**响应字段：**

| 字段 | 类型 | 说明 |
|-------|------|-------------|
| `success` | boolean | 生成是否成功 |
| `spec` | object | 包含节点、边与布局数据的图示规格 |
| `diagram_type` | string | 检测到/使用的图示类型（例如 `mind_map`、`concept_map`、`double_bubble_map`） |
| `language` | string | 使用的语言（`en` 或 `zh`） |
| `extracted_topic` | string | 从提示词中提取的主题 |
| `error` | string | 生成失败时的错误信息 |
| `warning` | string | 发生部分恢复时的警告信息 |

**说明**：`spec` 对象包含完整的图示数据结构，可用于在前端编辑器中渲染图示，或通过 `/api/export_png` 导出为 PNG。

## 端点

生成带 JSON 数据的交互式 D3.js 可视化。

```http
POST /api/generate_graph
POST /generate_graph
```

**认证**：必需（API 密钥）  
**说明**：为向后兼容，两个端点均受支持。

#### 请求

**请求头：**
```
Content-Type: application/json
X-API-Key: your_api_key_here
```

**请求体：**
```json
{
  "prompt": "Compare traditional and modern education",
  "language": "en",
  "style": {
    "theme": "modern"
  }
}
```

#### 响应

**成功（200）：**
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

### 5. 多模型生成（并行）

并行使用多个 LLM 模型生成图示以便比较。

```http
POST /api/generate_multi_parallel
```

**认证**：必需（API 密钥）

#### 请求

**请求头：**
```
Content-Type: application/json
X-API-Key: your_api_key_here
```

**请求体：**
```json
{
  "prompt": "Compare cats and dogs",
  "language": "en",
  "models": ["qwen-turbo", "qwen-plus"]
}
```

#### 响应

各模型完成后返回全部结果：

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

### 6. 多模型生成（渐进式）

使用服务器发送事件（SSE）流式传输的渐进式并行生成。

```http
POST /api/generate_multi_progressive
```

**认证**：必需（API 密钥）  
**说明**：使用 SSE 实时返回渐进结果。

#### 请求

与并行生成相同，但结果在完成时流式返回。

### 7. 导出 PNG

将现有图形数据导出为 PNG 格式。

```http
POST /api/export_png
```

**认证**：必需（API 密钥）

#### 请求

**请求体：**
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

### 8. 健康检查

使用 `/status` 做存活探测，`/health` 获取版本信息，以及需认证的 `/health/all` 做诊断。

```http
GET /health
GET /status
```

#### 响应

**`/health` 响应：**
```json
{
  "status": "ok",
  "version": "4.12.0"
}
```

**`/status` 响应：**
```json
{
  "status": "ok"
}
```

## 集成示例

### Dify 集成

**集成方向**：Dify → MindGraph

MindGraph 通过 HTTP POST 请求与 Dify 无缝集成。本节说明如何配置 Dify（外部服务）以调用 MindGraph API 端点生成图示。

**注意**：MindGraph 内部也使用 Dify API 实现 AI 助手功能（`/api/ai_assistant/stream`）。该配置是独立的，通过环境变量（`DIFY_API_KEY`、`DIFY_API_URL`、`DIFY_BACKUP_API_KEY`、`DIFY_BACKUP_API_URL`、`DIFY_TIMEOUT`）进行管理。

#### 步骤 1：生成 API 密钥

**在与 Dify 集成之前，在 MindGraph 管理面板中生成 API 密钥：**

通过管理面板 `/admin` 生成 API 密钥（需要管理员账户）。

---

#### 步骤 2：配置 Dify HTTP 节点

**HTTP 请求节点配置：**
- **URL**：`https://www.mindspringedu.com/api/generate_png`
- **方法**：`POST`
- **请求头**： 
  - `Content-Type: application/json`
  - **`X-API-Key: mg_xxxxx...`** ← **必需**

**请求体：**
```json
{
  "prompt": "{{user_input}}"
}
```

**⚠️ 重要提示：**
- 你**必须**在请求头中包含带有生成的 API 密钥的 `X-API-Key`
- 对于 Dify → MindGraph 请求，**不要**使用 `Authorization: Bearer`
- API 密钥格式为：`X-API-Key: mg_xxxxx...`

#### 步骤 3：高级配置（可选）

**带语言检测：**
```json
{
  "prompt": "{{user_input}}",
  "language": "{{#if contains user_input '中文'}}zh{{else}}en{{/if}}"
}
```

**带自定义样式：**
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

**完整的 Dify HTTP 节点示例：**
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

#### 响应处理

**对于 PNG 图像**（`/api/generate_png`）：响应是二进制 PNG 图像，可直接显示或保存。

**Content-Type**：`image/png`

**示例：**
```bash
# 将 PNG 响应保存到文件
curl -X POST https://www.mindspringedu.com/api/generate_png \
  -H "Content-Type: application/json" \
  -H "X-API-Key: mg_xxxxx" \
  -d '{"prompt": "Compare cats and dogs"}' \
  --output diagram.png
```

**对于交互式图示**（`/api/generate_graph`）：返回 JSON，其中包含供前端渲染的图示规格。

**Content-Type**：`application/json`

**响应格式：**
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

**响应字段：**

| 字段 | 类型 | 说明 |
|-------|------|-------------|
| `success` | boolean | 生成是否成功 |
| `spec` | object | 包含节点、边与布局数据的图示规格 |
| `diagram_type` | string | 检测到/使用的图示类型（例如 `mind_map`、`concept_map`、`double_bubble_map`） |
| `language` | string | 使用的语言（`en` 或 `zh`） |
| `extracted_topic` | string | 从提示词中提取的主题 |
| `error` | string | 生成失败时的错误信息 |
| `warning` | string | 发生部分恢复时的警告信息 |

**说明**：`spec` 对象包含完整的图示数据结构，可用于在前端编辑器中渲染图示，或通过 `/api/export_png` 导出为 PNG。

### Python 集成

**使用 API 密钥认证：**
```python
import requests

def generate_png(prompt, api_key, language="zh", style=None):
    # 生产服务器
    url = "https://www.mindspringedu.com/api/generate_png"
    # 本地开发：url = "http://localhost:9527/api/generate_png"
    
    headers = {
        "Content-Type": "application/json",
        "X-API-Key": api_key  # API 密钥认证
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

# 用法
api_key = "mg_example_REPLACE_WITH_YOUR_OWN_API_KEY"  # 你生成的 API 密钥
filename = generate_png("Compare cats and dogs", api_key, "zh", {"theme": "modern"})
print(f"Graph saved as: {filename}")
```

### JavaScript/Node.js 集成

**使用 API 密钥认证：**
```javascript
const axios = require('axios');
const fs = require('fs');

async function generatePNG(prompt, apiKey, language = 'zh', style = null) {
    const payload = { prompt, language };
    if (style) payload.style = style;
    
    // 生产服务器
    const response = await axios.post('https://www.mindspringedu.com/api/generate_png', payload, {
    // 本地开发：const response = await axios.post('http://localhost:9527/api/generate_png', payload, {
        headers: {
            'Content-Type': 'application/json',
            'X-API-Key': apiKey  // API 密钥认证
        },
        responseType: 'arraybuffer'
    });
    
    fs.writeFileSync('generated_graph.png', response.data);
    return 'generated_graph.png';
}

// 用法
const apiKey = 'mg_example_REPLACE_WITH_YOUR_OWN_API_KEY';  // 你生成的 API 密钥
generatePNG('Compare cats and dogs', apiKey, 'en', { theme: 'modern' })
    .then(filename => console.log(`Graph saved as: ${filename}`))
    .catch(error => console.error('Error:', error));
```


## 支持的可视化类型

MindGraph 支持 10 种图示类型，并具备基于 LLM 的智能分类。

### 智能分类

系统能正确区分用户想要**创建**什么，以及图示**关于**什么：

| 用户输入 | 检测到的类型 | 主题 | 说明 |
|------------|---------------|--------|-------------|
| `"生成一个关于概念图的思维导图"` | `mind_map` | 概念图 | 用户想要创建一张关于概念图的思维导图 |
| `"生成一个关于思维导图的概念图"` | `concept_map` | 思维导图 | 用户想要创建一张关于思维导图的概念图 |
| `"create a bubble map about double bubble maps"` | `bubble_map` | 双气泡图 | 用户想要创建一张关于双气泡图的气泡图 |
| `"compare cats and dogs"` | `double_bubble_map` | 猫与狗 | 自动检测到比较意图 |

### 思维图

| 类型 | 说明 | 最适合 | 示例提示 |
|------|-------------|----------|----------------|
| **气泡图** | 中心主题连接若干属性 | 描述特征 | "Define artificial intelligence" |
| **圆圈图** | 外边界包围中心主题 | 在语境中定义主题 | "What is climate change?" |
| **双气泡图** | 两个主题及其共有/独有特征 | 比较与对比 | "Compare cats and dogs" |
| **括号图** | 整体与部分的关系 | 拆解概念 | "Parts of a computer" |
| **流程图** | 事件顺序 | 过程与时间线 | "How to make coffee" |
| **复流程图** | 因果与结果关系 | 分析后果 | "Effects of climate change" |
| **桥形图** | 类比关系 | 展示相似性 | "Learning is like building" |

#### 流程图增强

流程图采用优化布局，具备自适应间距与专业设计：

**主要特性：**
- **自适应间距**：画布尺寸随内容自动调整
- **智能定位**：先定位子步骤，再将主步骤对齐到对应分组
- **专业设计**：布局干净紧凑，同时保持可读性

**流程图提示示例：**
```json
{
  "prompt": "制作咖啡的流程图",
  "language": "zh"
}
```

### 思维导图与概念图

| 类型 | 说明 | 最适合 | 示例提示 |
|------|-------------|----------|----------------|
| **思维导图** | 顺时针分支定位与智能对齐 | 头脑风暴与主题探索 | "Create a mind map about climate change" |
| **概念图** | 高级关系映射与优化间距 | 复杂概念关系 | "Show relationships in artificial intelligence" |
| **树状图** | 用于嵌套数据的层级矩形 | 组织结构与层级 | "Company organization structure" |

### 图示规格格式

每种图示类型都有特定的 JSON 结构。API 会自动规范化字段名，以匹配渲染器的期望。

#### 字段映射表

| 图示类型 | API 返回 | 渲染器期望 | 规范化 |
|--------------|-------------|------------------|---------------|
| **bubble_map** | `topic`, `attributes` | `topic`, `attributes` | 无需处理 |
| **circle_map** | `topic`, `context` | `topic`, `context` | `contexts` → `context`（若存在） |
| **double_bubble_map** | `left`, `right`, `similarities`, `left_differences`, `right_differences` | `left`, `right`, `similarities`, `left_differences`, `right_differences` | `left_topic` → `left`，`right_topic` → `right` |
| **brace_map** | `topic`, `parts` | `whole`, `parts` | `topic` → `whole` |
| **bridge_map** | `relating_factor`, `analogies` | `relating_factor`, `analogies` | 无需处理 |
| **tree_map** | `topic`, `children` | `topic`, `children` | `categories` → `children`（若存在则回退规范化） |
| **flow_map** | `title`, `steps`, `substeps` | `title`, `steps`, `substeps` | 无需处理 |
| **multi_flow_map** | `event`, `causes`, `effects` | `event`, `causes`, `effects` | 无需处理 |
| **mind_map** | `topic`, `children` | `topic`, `children`, `_layout` | 需要 `_layout` 增强（自动） |
| **concept_map** | `type`, `focus_question`, `nodes`, `connections` | `type`, `focus_question`, `nodes`, `connections` | 旧的 `{topic, concepts, relationships}` 会编译成 Novak 画布 |

#### 详细规格格式

**气泡图**（`bubble_map`）：
```json
{
  "topic": "Artificial Intelligence",
  "attributes": ["intelligent", "adaptive", "learning", "automated"]
}
```

**圆圈图**（`circle_map`）：
```json
{
  "topic": "Climate Change",
  "context": ["global warming", "carbon emissions", "rising sea levels"]
}
```

**双气泡图**（`double_bubble_map`）：
```json
{
  "left": "Cats",
  "right": "Dogs",
  "similarities": ["mammals", "pets", "carnivores"],
  "left_differences": ["independent", "nocturnal"],
  "right_differences": ["social", "diurnal"]
}
```

**括号图**（`brace_map`）：
```json
{
  "whole": "Computer",
  "parts": [
    {"name": "CPU", "subparts": [{"name": "Processor"}, {"name": "Cache"}]},
    {"name": "Memory", "subparts": [{"name": "RAM"}, {"name": "ROM"}]}
  ]
}
```
*说明：API 接受 `topic` 字段，并会自动转换为 `whole`*

**桥形图**（`bridge_map`）：
```json
{
  "relating_factor": "as",
  "analogies": [
    {"left": "Book", "right": "Library", "id": 0},
    {"left": "Song", "right": "Album", "id": 1}
  ]
}
```

**树状图**（`tree_map`）：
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

**流程图**（`flow_map`）：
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

**复流程图**（`multi_flow_map`）：
```json
{
  "event": "Climate Change",
  "causes": ["Carbon emissions", "Deforestation"],
  "effects": ["Rising temperatures", "Sea level rise"]
}
```

**思维导图**（`mind_map`）：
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
*说明：思维导图的 `_layout` 由 API 自动生成*

**概念图**（`concept_map`）：
```json
{
  "type": "concept_map",
  "focus_question": "什么是人工智能？",
  "topic": "焦点问题：什么是人工智能？",
  "nodes": [
    {"id": "focus-question", "type": "topic", "text": "焦点问题：什么是人工智能？"},
    {"id": "c0", "type": "branch", "text": "机器学习"},
    {"id": "lp0", "type": "linking_phrase", "text": "包括"},
    {"id": "c1", "type": "branch", "text": "神经网络"}
  ],
  "connections": [
    {"source": "c0", "target": "lp0"},
    {"source": "lp0", "target": "c1"}
  ]
}
```

### 图示分类智能

LLM 分类系统使用语义理解，并具备稳健的回退：

1. **主路径**：基于 LLM 的语义分类，使用 qwen-turbo（平均 1.5 秒）
2. **回退**：带优先级模式的智能关键词检测
3. **边界情况**：能正确处理诸如「生成关于X的Y图」这类复杂提示

**支持的语言**： 
- **英语**：完整支持，使用原生提示
- **中文**：完整本地化，并理解文化语境

## 错误处理

### HTTP 状态码

| 状态码 | 说明 | 常见原因 |
|------|-------------|---------------|
| **200** | 成功 | 请求处理成功 |
| **400** | 错误请求 | 提示词无效、缺少参数或不支持的语言 |
| **401** | 未授权 | 缺少或无效的 API 密钥 |
| **403** | 禁止访问 | 认证有效但权限不足 |
| **500** | 内部服务器错误 | 服务端处理错误，API 服务不可用 |

### 错误响应格式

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

## API 配额

API 密钥支持可配置配额：

- **配额上限**：按 API 密钥设置（可在管理面板配置）
- **用量跟踪**：按密钥自动统计用量
- **过期**：每个密钥可选设置过期日期
- **说明**：内部速率限制适用于外部 LLM 服务（Dashscope）

## 最佳实践

### 提示词工程

- **具体明确**：「比较可再生能源与化石燃料能源」对比「能源」
- **包含上下文**：「展示 2023 年第四季度月度销售趋势」
- **指定图表类型**：「创建按地区比较销售额的柱状图」

### 请求体优化

- **从简开始**：先只用 `prompt` 字段，再按需增加复杂度
- **使用默认值**：利用语言与样式的自动默认值
- **最小请求**：对大多数场景，`{"prompt": "your text"}` 即可正常工作

### 错误处理

- 始终检查 HTTP 状态码
- 对 5xx 错误实现重试逻辑
- 提供对用户友好的错误信息

## 故障排除

### 常见问题

1. **PNG 生成失败**
   - 检查 Playwright 浏览器安装：`python -m playwright install chromium`
   - 确认系统内存充足
   - 查看日志中的详细错误信息

2. **API 超时**
   - 对复杂提示增大超时设置
   - 检查网络连通性
   - 确认服务器性能

3. **图像质量问题**
   - 调整 D3.js 配置参数
   - 使用更高分辨率设置
   - 检查浏览器兼容性

### 获取帮助

- 查看 `logs/` 目录中的应用日志
- 手动检查依赖：`pip list`、`node --version`、`npm --version`
- 查阅错误信息以获取具体指引
- 检查系统资源与 API 服务状态

## 补充信息

详细变更记录与版本历史见 [CHANGELOG.md](../../CHANGELOG.md)。

更多信息见 [主文档](../../README.md)。
