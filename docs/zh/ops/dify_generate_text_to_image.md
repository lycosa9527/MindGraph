# Dify HTTP 工具：`/api/generate-text-to-image`（智绘）

**中文** · [English](../../ops/dify_generate_text_to_image.md)

用 MindGraph 替换独立的 MindT2I 主机（`mindt2i.mindspringedu.com`）。

## Dify 节点设置

| 字段 | 值 |
|--|--|
| Method | `POST` |
| URL | `https://mg.mindspringedu.com/api/generate-text-to-image` |
| Header | `X-API-Key` = 与 `generate_dingtalk` 相同的管理端 **钉钉图片生成** 密钥 |
| Body type | JSON |

```json
{
  "prompt": "{{#sys.query#}}",
  "language": "zh",
  "conversation_id": "{{#sys.conversation_id#}}",
  "dify_user_id": "{{#sys.user_id#}}"
}
```

响应是纯文本 markdown：`![](https://mg.../api/zhihui/assets/...)`。

## 运维说明

- 图片存储在 COS 的 `COS_ZHIHUI_PREFIX` 下（默认 `zhihui/mindgraph`），不是 `temp_images`。
- 管理界面：侧边栏 **智绘**（`/zhihui`）— 仅当 `FEATURE_ZHIHUI=true` 时对超级管理员可见。
- 环境变量：`IMAGE_MODEL`、`T2I_ENABLE_PROMPT_ENHANCEMENT`、`COS_ZHIHUI_ENABLED`、`COS_ZHIHUI_PREFIX`（见 `env.example`）。
- 未来的智绘模态可以沿用同一模式（`generate-text-to-video`、`generate-image-to-video`）。
