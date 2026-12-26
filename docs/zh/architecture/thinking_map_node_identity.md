# 思维图节点身份

**中文** · [English](../../architecture/thinking_map_node_identity.md)

八种思维图使用与
[思维导图节点身份](mindmap_node_identity.md) 相同的解析约定：

1. 精确 `node.id`（UUID 或保留根）
2. `data.*MapUid`
3. 唯一标签（恰好一个文本匹配）
4. 残留的编造 id（`context-0`、`context_0`、`flow-step-N`，…）**仅**作为别名

保留根保持固定：`topic`、`outer-boundary`、`left-topic` / `right-topic`、
`tree-topic`、`brace-whole`、`flow-topic`、`event`、`dimension-label`。

`brace-0-0` 改写为 `brace-whole`。Kitty 从不编造 `context_0` 风格的实时 id。
画布分配 UUID；残留前缀存放在 `data.*LegacyId`。
