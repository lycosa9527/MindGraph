# 图示外观 — 旧规范（彩虹对齐之前）

**中文** · [English](../../architecture/diagram_chrome_legacy_spec.md)

思维图和浮动工具栏外观的快照，时间点是思维图对齐到思维导图 v2 彩虹外观**之前**。思维导图 v2 本身已经是参照，此处不再完整重述。

在回退该对齐时使用本文。机械回退是 `git` 历史。本文件是那些提交所替换的取值目录。

概念图被有意留在此规范上（它们的节点和边回退未被重新指向）。

## 共享调色板

思维图和经典思维导图使用 [`frontend/src/config/mindMapLegacyColors.ts`](../../../frontend/src/config/mindMapLegacyColors.ts) 中的 Material-20，暴露为 `getMindmapBranchColor` / `MINDMAP_BRANCH_COLORS`。

| 索引 | 填充 | 边框 |
|------:|------|--------|
| 0 | `#e3f2fd` | `#0d47a1` |
| 1 | `#e8f5e9` | `#1b5e20` |
| 2 | `#fff3e0` | `#e65100` |
| 3 | `#fce4ec` | `#880e4f` |
| 4 | `#f3e5f5` | `#4a148c` |
| 5 | `#e0f7fa` | `#006064` |
| 6 | `#fff8e1` | `#f57f17` |
| 7 | `#efebe9` | `#3e2723` |
| 8 | `#e8eaf6` | `#283593` |
| 9 | `#f1f8e9` | `#33691e` |
| 10 | `#fbe9e7` | `#bf360c` |
| 11 | `#f5f5f5` | `#212121` |
| 12 | `#e0f2f1` | `#004d40` |
| 13 | `#fffde7` | `#f9a825` |
| 14 | `#ede7f6` | `#4527a0` |
| 15 | `#e1f5fe` | `#01579b` |
| 16 | `#f8bbd0` | `#6a1b9a` |
| 17 | `#dcedc8` | `#1b5e20` |
| 18 | `#cfd8dc` | `#37474f` |
| 19 | `#ffccbc` | `#bf360c` |

思维图上的彩虹意味着“恢复此调色板”，而不是六种思维导图家族。`thinkingMapDisplayedNodeColors` 对主题 `rainbow` 返回 `null`。`resolveThinkingMapConnectorStroke('rainbow', paletteBorder, fallback)` 返回 `paletteBorder`。

连接线为完全不透明。没有共享的 `strokeOpacity: 0.7`。

## 主题默认值（`useTheme.ts` `DEFAULT_THEMES`）

每种类型的画布背景：`#f5f5f5`。

| 类型 | Topic 填充 / 文本 / 描边 / 宽度 | 分组填充 / 文本 / 描边 / 宽度 | 字体 |
|------|--------------------------------------|-------------------------------------|-------|
| circle_map | `#1976d2` / `#ffffff` / `#000000` / 3 | context `#e3f2fd` / `#333333` / `#1976d2` / 2 | topic 20，context 14。边界描边 `#000000` 宽度 2（组件回退 `#666666`） |
| bubble_map | `#1976d2` / `#ffffff` / `#000000` / 2 | attribute `#e3f2fd` / `#333333` / `#000000` / 2 | topic 20，attribute 14 |
| double_bubble_map | central `#1976d2` / `#ffffff` / `#000000` / 3；侧 topic 描边宽度 2 | attribute `#e3f2fd` / `#333333` / `#000000` / 2。Similarities **没有**调色板盖章 | central 18，topic 16，attribute 12 |
| tree_map | root `#1976d2` / `#ffffff` / `#000000` / 3 | branch `#e3f2fd` / `#333333` / `#1976d2` / 1.5；leaf `#ffffff` / `#333333` / `#c8d6e5` / 1 | root 20，branch 16，leaf 14 |
| brace_map | `#1976d2` / `#ffffff` / `#000000` / 3 | part 和 subpart `#e3f2fd` / `#333333` / `#1976d2` / 2。Brace 颜色 `#666666`。维度标签 `#1976d2` | topic 18，part 16，subpart 12 |
| flow_map | 描边 `#000000` 宽度 3 | step `#ffffff` / `#303133` / `#409eff` / 2 | step 13 |
| multi_flow_map | 描边 `#000000` 宽度 3 | step `#ffffff` / `#303133` / `#409eff` / 2 | step 13 |
| bridge_map | 第一对 `#1976d2` / `#ffffff` / `#0d47a1` / 2 | 线 `#666666`，类比文本 `#333333` | analogy 14，维度标签 `#1976d2` |

`getNodeStyle` 硬回退（主题字段缺失时使用）：topic `#1976d2` / `#0d47a1` / 宽度 3 / 18px；branch `#e3f2fd` / `#4e79a7` / 2 / 16px；attribute 描边 `#000000`；subpart 宽度 1 且字体 12；root 字体 20；step `#409eff` / 13px；context 描边 `#1976d2`。

V2 思维导图回退主题（仅当节点没有样式时）：topic `#3b82f6` / `#ffffff` / `#2563eb` / 1.5。矢量导出默认圆角半径为 **10**（`diagramMindMapVectorNodes.ts`）。V2 节点回退包含 `#1976d2`、`#0d47a1`、`#e3f2fd`、`#4e79a7`。

## 加载器度量

| 图 | 字体 | 用于测量的内边距 |
|-----|-------|--------------------------|
| circle / bubble | `TOPIC_FONT_SIZE` 18，`CONTEXT_FONT_SIZE` 14。`textMeasurement.ts` `TOPIC_DEFAULT_FONT_SIZE` **20**，`CONTEXT_DEFAULT_FONT_SIZE` 14 | 按文本测量的半径 |
| double bubble | similarities 未着色；diffs 盖上 Material 对 | 胶囊高度 `min(diameter * 0.56, 65)`，宽度 `diameter * 1.22` |
| tree | branch 和 leaf 按 **16** 测量。Topic 18。内边距 X **32**（每侧 16），Y **8**。Topic 内边距 X **24**，Y **16** | `treeMap.ts`、`treeMapTopicLayout.ts` |
| brace | topic 18，part 16，subpart **12**。Topic pad X `48 + 6`（px-6 加 3px 边框）。Pill pad X `40 + 4`。高度 pad Y 32（topic）/ 16（pills） | `braceMap.ts` |
| flow | topic 18，step **13**，substep **12**。Topic pad X **48**，step pad X **40** | `flowMap.ts` |
| multi-flow | topic 18（`MULTI_FLOW_TOPIC_FONT_SIZE`），cause/effect **13**，pad X **40**。Topic pad X **48**（`MULTI_FLOW_TOPIC_PADDING_X`） | `multiFlowMap.ts`、`layoutConfig.ts` |

与这些内边距匹配的节点 CSS：topic `px-6`（24px），tree/brace branch `px-4 py-2`（16 / 8），flow `px-5 py-3`（20 / 12）。Flow 最小高度 **48px**。圆角矩形 **8px**（`nodeShapeBorderRadius(..., false)` 以及若干 `\|\| 8` / `\|\| 6` 回退）。`paintNodeShape` 始终以 `isMindMap: false` 调用 `applyNodeShapeToStyle`。

## 边与叠加

| 绘制器 | 回退描边 | 宽度 |
|---------|-----------------|-------|
| RadialEdge | `#888888` | 2 |
| CurvedEdge | `#94a3b8`（relationship `#666666`） | 2 |
| StraightEdge | `#3b82f6` | 2 |
| StepEdge | `#bbb` | 2 |
| TreeEdge | `#ccc` | 2 |
| HorizontalStepEdge | `#888` | **1.5** |
| BraceEdge | `#64748b` | 2 |
| Brace overlay | 通过 `getMindmapBranchColor` 的 Material 边框 | 2，完全不透明。备选芯片 `#1976d2` |
| Bridge overlay | 线 `#666`，分隔符和芯片 `#1976d2`，“as” 标签 `#606266`，**12px** | 线 2，完全不透明 |
| Circle boundary | `#666666` | 2，完全不透明 |
| LabelNode | `#1976d2` | 14px |

## 浮动工具栏

`FLOATING_TOOLBAR_COLORS`（功能区节点样式簇、概要栏、关联栏和培训文本颜色也使用）：

`#ffffff`、`#f8fafc`、`#e2e8f0`、`#94a3b8`、`#475569`、`#1e293b`、`#dbeafe`、`#93c5fd`、`#3b82f6`、`#1d4ed8`、`#dcfce7`、`#86efac`、`#22c55e`、`#166534`、`#fef3c7`、`#fcd34d`、`#f59e0b`、`#b45309`、`#fce7f3`、`#f9a8d4`、`#ec4899`、`#9d174d`、`#ede9fe`、`#a78bfa`。

字号：`12, 13, 14, 15, 16, 18, 20, 24, 28, 32`。

工具栏回读初始 ref：字体 14，文本 `#000000`，边框 `#000000`，填充 `#ffffff`，形状 `rounded`。它只复制已经存储的样式字段。边框颜色选择只为思维导图 **topic** 同步连接线。工具栏上的圆角在思维导图上是 4.5px，在思维图上是 8px。

## 回退必须放回的内容

1. `thinkingMapDisplayedNodeColors` 在 rainbow 上返回 `null`；`restoreThinkingMapDefaultNodeColors` 写入 Material `fill` / `border`。
2. `resolveThinkingMapConnectorStroke` 在 rainbow 上返回已存储的调色板边框。
3. 上表中的 `DEFAULT_THEMES` 行、加载器字体和内边距常量，以及 CSS 内边距（`px-6`、`px-4 py-2`、`px-5 py-3`）。
4. 边表中的边回退和宽度，不透明度为 1。Brace/bridge/boundary/label 十六进制值。
5. `nodeShapeBorderRadius` / `paintNodeShape`：非思维导图圆角 = `8px`。
6. 上面的 `FLOATING_TOOLBAR_COLORS` 列表，包括若已拆到独立常量的培训字段。
7. 若同一工作中改过，V2 思维导图 topic 回退 `#3b82f6` / `#2563eb` 以及矢量半径 `10`。
