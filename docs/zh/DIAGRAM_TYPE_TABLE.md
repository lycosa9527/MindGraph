# 图示类型字段映射表

**中文** · [English](../DIAGRAM_TYPE_TABLE.md)

本表展示 `prompt_to_diagram` agent 返回的字段与各渲染器期望字段之间的映射。

| 图示类型 | Prompt 返回 | 渲染器期望 | 规范化状态 | 说明 |
|--------------|----------------|------------------|---------------------|-------|
| **bubble_map** | `topic`, `attributes` | `topic`, `attributes` | ✅ OK | 无需规范化 |
| **circle_map** | `topic`, `context` | `topic`, `context` | ✅ OK | 已规范化：`contexts` → `context` |
| **double_bubble_map** | `left`, `right`, `similarities`, `left_differences`, `right_differences` | `left`, `right`, `similarities`, `left_differences`, `right_differences` | ✅ OK | 已规范化：`left_topic` → `left`，`right_topic` → `right` |
| **brace_map** | `topic`, `parts` | `whole`, `parts` | ✅ FIXED | 已规范化：`topic` → `whole` |
| **bridge_map** | `relating_factor`, `analogies` | `relating_factor`, `analogies` | ✅ OK | 无需规范化 |
| **tree_map** | `topic`, `children` | `topic`, `children` | ✅ OK | 已规范化：`categories` → `children`（带结构变换） |
| **flow_map** | `title`, `steps`, `substeps` | `title`, `steps`, `substeps` | ✅ OK | 无需规范化 |
| **multi_flow_map** | `event`, `causes`, `effects` | `event`, `causes`, `effects` | ✅ OK | 无需规范化 |
| **mind_map** | `topic`, `children` | `topic`, `children`, `_layout` | ✅ HANDLED | 需要 `_layout` 增强（已实现） |
| **concept_map** | `type`, `focus_question`, `nodes`, `connections` | `type`, `focus_question`, `nodes`, `connections` | ✅ HANDLED | 旧的 `{topic, concepts, relationships}` 会编译成连接词节点 |

## 字段详情

### bubble_map
- **主字段**：`topic`（字符串）
- **数组字段**：`attributes`（字符串数组）

### circle_map
- **主字段**：`topic`（字符串）
- **数组字段**：`context`（字符串数组）— 若存在则从 `contexts` 规范化

### double_bubble_map
- **主字段**：`left`（字符串）、`right`（字符串）— 若存在则从 `left_topic`/`right_topic` 规范化
- **数组字段**：`similarities`、`left_differences`、`right_differences`（字符串数组）

### brace_map
- **主字段**：`whole`（字符串）— 若存在则从 `topic` 规范化
- **数组字段**：`parts`（对象数组，含 `name` 和可选 `subparts`）

### bridge_map
- **主字段**：`relating_factor`（字符串，通常为 "as"）
- **数组字段**：`analogies`（对象数组，含 `left`、`right`、`id`）

### tree_map
- **主字段**：`topic`（字符串）
- **数组字段**：`children`（对象数组，含 `id`、`label`、`children`）— 若存在则从 `categories` 规范化

### flow_map
- **主字段**：`title`（字符串）
- **数组字段**：`steps`（字符串数组）、`substeps`（对象数组，含 `step` 和 `substeps`）

### multi_flow_map
- **主字段**：`event`（字符串）
- **数组字段**：`causes`、`effects`（字符串数组）

### mind_map
- **主字段**：`topic`（字符串）
- **数组字段**：`children`（对象数组，含 `id`、`label`、`children`）
- **布局字段**：`_layout`（对象，含 `positions`、`connections`）— **必需**，但 prompt_to_diagram 不返回，必须增强

### concept_map
- **主字段**：`type`（`concept_map`）、`focus_question`（字符串）、`topic`（焦点问题横幅）
- **数组字段**：`nodes`（焦点问题、概念框、连接词节点）、`connections`（概念 ↔ 连接词）
- **兼容**：`{topic, concepts, relationships}` 仍会在加载时编译
