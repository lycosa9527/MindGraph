# 思维导图节点身份

**中文** · [English](../../architecture/mindmap_node_identity.md)

画布 `node.id` 是思维导图分支的稳定身份。位置从树派生，
不编码在 id 中。

该约定由 [`DiagramCommandBus`](diagram_edit_tool.md)
上的每个 agent 共享（Kitty、智绘、MindBot、课堂、Word 加载项）。

## 字段

| 字段 | 含义 | 示例 |
|---|---|---|
| `id` / `node_id` | 持久身份（UUID，与 `data.mindMapUid` 相同的值） | `3f2a…` |
| `path` | 仅当前位置 | `r/0/1` |
| `type` | `topic` 与 `branch` | `branch` |
| `data.mindMapSide` | 盖章的左/右 | `right` |
| `data.mindMapDepth` | 盖章的距 topic 跳数 | `2` |

Topic 保持 `id: "topic"`。

过渡期间 `data.mindMapUid` 等于 `node.id`，以便旧的水合和
指纹仍能匹配。不要把 `path` 或大纲 `1.1.1` 当作键。

## Agent 规则

| 字段 | Agent 可以 | Agent 不得 |
|---|---|---|
| `id` / `node_id` | 作为目标、存储、串联（`created_node_ids`） | 为新节点编造 id |
| `path` / 大纲 `1.1.1` | 与用户交谈（“右边第一个”） | 用作持久键 |
| `type` | 区分 `topic` 与 `branch` | 假定 id 前缀编码类型 |

每个节点动作提示的紧凑快照：`{id, text, type, path}`。
`id` 是 UUID。`path` 仅是当前位置。

`add_node` 从不编造 id。画布分配 UUID 并在
`created_node_ids` 中返回，以便下一次工具调用（自动补全、填充）可以指向
新分支。

## 解析顺序（前端 + 后端）

1. 精确 `node.id`（UUID，或 `"topic"`）
2. `data.mindMapUid`
3. 唯一标签
4. 残留的编造 id（`branch-r-1-0`、`branch_1`，…）**仅**作为通过 `mindMapLegacyId` / 迁移映射的别名 — 从不作为实时 `node.id`

## 加载迁移

已保存的成果库 spec、hub `live_spec` 和软加载
（`preferLaidOutMindMapNodes`）把位置 id 改写为已有 uid
（或新签发的 UUID），然后改写 connections、`_node_styles` 键，以及
持久化的课堂 / 智绘 `focus_node_ids`。

## 验证

删除和更新后置条件以 `node.id` 为目标。更新证明**该 id 的**
文本已更改。回收的 `branch-*` 地址从不作为验证键。

思维图使用相同的解析顺序
（[`thinking_map_node_identity.md`](thinking_map_node_identity.md)）。

这与账号身份是不同的一层
（[`identity_unification.md`](identity_unification.md)）。
