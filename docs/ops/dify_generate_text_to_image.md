# Dify HTTP tool: `/api/generate-text-to-image` (智绘)

**English** · [中文](../zh/ops/dify_generate_text_to_image.md)

Replace the standalone MindT2I host (`mindt2i.mindspringedu.com`) with MindGraph.

## Dify node settings

| Field | Value |
|--|--|
| Method | `POST` |
| URL | `https://mg.mindspringedu.com/api/generate-text-to-image` |
| Header | `X-API-Key` = same admin **DingTalk image generation** key as `generate_dingtalk` |
| Body type | JSON |

```json
{
  "prompt": "{{#sys.query#}}",
  "language": "zh",
  "conversation_id": "{{#sys.conversation_id#}}",
  "dify_user_id": "{{#sys.user_id#}}"
}
```

Response is plain text markdown: `![](https://mg.../api/zhihui/assets/...)`.

## Ops notes

- Images are stored on COS under `COS_ZHIHUI_PREFIX` (default `zhihui/mindgraph`), not `temp_images`.
- Admin UI: sidebar **智绘** (`/zhihui`) — super-admin only when `FEATURE_ZHIHUI=true`.
- Env: `IMAGE_MODEL`, `T2I_ENABLE_PROMPT_ENHANCEMENT`, `COS_ZHIHUI_ENABLED`, `COS_ZHIHUI_PREFIX` (see `env.example`).
- Future ZhiHui modalities can follow the same pattern (`generate-text-to-video`, `generate-image-to-video`).
