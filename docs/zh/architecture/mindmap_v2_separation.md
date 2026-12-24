# 思维导图画布 — 经典与 v2 分离

**中文** · [English](../../architecture/mindmap_v2_separation.md)

新（v2）思维导图画布是唯一的产品画布（`mindMapCanvasMode: v2`）。
没有功能开关，也没有设置选项。浏览器迁移
（`mindgraph_mindmap_canvas_legacy_archived`）把每个已存储的 Classic 偏好
移到 New，包括较早的
`mindgraph_mindmap_canvas_v2_default_migrated` 标记留下的显式 Classic 选择。经典引擎仍留在
树中，供传入会话模式 `legacy` 的测试使用。

## 画布组件拆分

思维导图通过 **`DiagramCanvasHost`** → **`MindMapCanvasRouter`** 挂载，后者
始终加载 `MindMapV2Canvas`。残留的已存储 `v3` 使用同一外壳
（与 New 画布相同的 `:key`）。未使用的 `MindMapLegacyCanvas` 外壳已去掉；
经典节点、边和布局仍留给传入会话模式
`legacy` 的测试。

| 外壳 | Chunk | 边注册表 | 叠加层 |
|-------|-------|---------------|----------|
| `MindMapV2Canvas` | v2（残留 `v3` 钳制到这里） | `diagramCanvasEdgeTypesMindMapV2`（+ 正交） | `MindMapV2CanvasOverlays` |

v2 外壳把 `mindMapVariant` 传入 `DiagramCanvas`，并 **`provide`
`MIND_MAP_CANVAS_VARIANT_KEY`**，以便 `TopicNode` / `BranchNode` 使用
`useMindMapCanvasVisuals()`，而不是在首次绘制时从 store 重新解析。

非思维导图类型仍直接挂载 `DiagramCanvas`（showcase 和其他宿主）。`/export-render` 使用 `DiagramCanvasHost`，因此思维导图走 v2 外壳。

### 节点组件拆分（懒加载）

`TopicNode` 和 `BranchNode` 仍是 Vue Flow 注册表入口，但是薄路由器：

| 路由器 | Legacy chunk | V2 chunk | 其他类型 |
|--------|--------------|----------|-------------|
| `TopicNode.vue` | `mindMap/MindMapLegacyTopicNode.vue` | `mindMap/MindMapV2TopicNode.vue` | `TopicNodeDiagram.vue` |
| `BranchNode.vue` | `mindMap/MindMapLegacyBranchNode.vue` | `mindMap/MindMapV2BranchNode.vue` | `BranchNodeDiagram.vue` |

变体文件硬编码样式（没有运行时 legacy/v2 分支）。`useMindMapCanvasVisuals()` 从画布外壳读取
`MIND_MAP_CANVAS_VARIANT_KEY`，仅用于路由器决策。

## 中央门禁

- `useMindMapV2Chrome()` — New 画布 UI 外观（功能区 + 状态栏）
- `readMindMapV2VisualDesignActive()` — store/spec 加载器中的布局、几何、主题、描边同步
- `effectiveMindMapCanvasMode(mode)` — 残留的已存储 `v3` 变为 `v2`

## 布局拆分（经典基线 c2611060e）

| 模式 | 初始加载器 | 响应式重算 |
|------|----------------|-----------------|
| Legacy | [`mindMapLegacyLayout.ts`](../../../frontend/src/stores/specLoader/mindMapLegacyLayout.ts) — 每层深度的列 X，自上而下的 Y | [`mindMapLayoutLegacy.ts`](../../../frontend/src/stores/diagram/mindMapLayoutLegacy.ts) |
| V2 | [`mindMapV2Layout.ts`](../../../frontend/src/stores/specLoader/mindMapV2Layout.ts) — 相对子树的 X，对称根堆叠 | [`mindMapLayout.ts`](../../../frontend/src/stores/diagram/mindMapLayout.ts) |

尺寸估算：[`mindMapMeasurements.ts`](../../../frontend/src/stores/specLoader/mindMapMeasurements.ts) 按模式分支。Legacy 使用 [`mindMapLegacyGeometry.ts`](../../../frontend/src/config/mindMapLegacyGeometry.ts)；v2 使用 `MIND_MAP_GEOMETRY`。

### V2 布局所有权（生产）

| 关注点 | 所有者 |
|---------|--------|
| 唯一布局计算 | [`vueFlowIntegration.ts`](../../../frontend/src/stores/diagram/vueFlowIntegration.ts) 中的 `mindMapV2LayoutResult` → `computeMindMapDisplayLayout('v2')` → `recalculateMindMapV2ColumnPositions` |
| 画布节点 | `vueFlowNodes` 映射 `mindMapV2LayoutNodes`（没有第二套布局引擎） |
| Pinia 回写 | `scheduleMindMapRecalc` → `writeBackMindMapV2LayoutFromComputed`（把位置合并进 `data.nodes`） |
| Topic 宽度 SoT | 通过 `resolveMindMapTopicLayoutWidth` 的 `mindMapTopicActualWidth`（布局 + topic→L1 边） |

**`mindMapPreserveIncomingY`（粘性 L1 Enter）：**

- **设置**于 v2 L1 原地兄弟提交，使首次绘制保留插入 Y（仅 settle：扇形中心、重叠推开、侧向打包）。
- **保持**跨越测量 / 文本编辑结束 / L1 高度增量（测量时完整重堆叠曾导致延迟的 L1 位移）。
- **清除**于折叠/展开、图示样式形状切换，以及完整重载（`commitMindMapReload` / `loadSpec` / store 重置），以便这些操作可以运行 `correctYPositions`。

## 颜色拆分

Material 填充/边框/默认文本的基线：提交 `7c7df0d3`（v2 布局移植之前）。

| 模式 | 分支 | Topic | 连线 |
|------|----------|-------|-------------|
| Legacy | 20 种 Material 色相 — 默认 `getMindmapBranchColor(i)` / `LEGACY_MINDMAP_BRANCH_COLORS`（`MINDMAP_BRANCH_COLORS` 的别名） | 通过 `LEGACY_MINDMAP_THEME` 的蓝色胶囊（`#1976d2` / `#ffffff`）；经典应用路径从不播种 v2 主题 `textColor` | 按分支调色板，曲线边；topic 手柄按侧索引，**在胶囊上均匀分布**（`classicMindMapTopicHandles.ts`）；**Add branch** 顺时针重新分配并播种两个子节点 |
| V2 | 节点绘制使用统一的 `mindMapThemes` 预设；仅当仍需要分支索引调用方时，通过 `getMindmapBranchColor(i, 'v2')` 使用 Radix-12 | 主题强调色 | 统一 topic 边框，正交边 |

其他图示类型（树形图、流程图、气泡图、双气泡图，…）使用与经典思维导图相同的 Material-20 默认值。

## 仅 V2 的表面

- **视觉设计**：统一连线描边、`mindMapThemes`、节点形状、`MIND_MAP_GEOMETRY`
- 组件：`MindMapDocumentSummaryPanel`（Document Summary 门户；替换未挂载的 `FileCenterPanel`）、`MindMapDirectionalAddOverlay`、子图/折叠叠加。左侧栏图标位于功能区标签中（`useMindMapSideToolbarState`）。
- Store 操作（有门禁）：`toggleMindMapCollapse`、`performMindMapDirectionalAdd`、子图预览恢复/应用

## 共享路径（两种模式）

- 树变更：`addMindMapBranch`、`moveMindMapBranch`，通过 `nodesAndConnectionsToMindMapSpec` 的 spec 往返
- `useAutoComplete`、`generateGraphStream`、后端 agent
- 经典思维图工具栏上的内联推荐（工具栏应用中对 v2 跳过）

## 持久化数据（双桶）

`_mindmap_canvas.legacy` 和 `_mindmap_canvas.v2` 存储独立的、按 path 为键的节点样式。

| 桶 | 内容 |
|--------|----------|
| `legacy` | 仅 `node_styles_by_path`（已消毒） |
| `v2` | `node_styles_by_path`、`theme`、`diagram_style`、`collapsed_paths` |

Live-spec extras（两者都随保存 / 协作传输，仅 v2 外观）：

| Extra | 内容 |
|-------|----------|
| `_mindmap_summaries` | XMind 风格 概要：`id`、`text`、`coveredPaths`、可选 `children`、外观（`kind`、`lineStyle`、`strokeColor`、`strokeWidth`） |
| `_mindmap_adornments` | 按 path 为键的 `{ icon?, href?, imageUrl? }` |

Legacy 消毒会去掉 `nodeShape`、`backgroundColor`、`borderColor`、`fontFamily` 和 `borderWidth`（经典渲染使用 Material 调色板 + `LEGACY_MINDMAP_THEME`）。保留用户文本格式（`textColor`、字号/字重/字形）。
在 legacy 加载/切换时，实时 `_mindmap_theme` 和 `_mindmap_diagram_style` 被清除；回到 v2 时从 v2 桶恢复它们。经典应用从不调用 `buildMindMapStyleForNewBranchNode`。

模式切换：`reconcileMindMapCanvasModeSwitch` — 快照离开的模式，重新加载 spec，恢复目标桶，同步描边。

## 运行时门禁清单

| 行为 | 门禁 |
|----------|------|
| 侧栏工具栏 + Document Summary | `useMindMapV2Chrome` + `FEATURE_KNOWLEDGE_SPACE` |
| 初始布局加载器 | `readMindMapV2VisualDesignActive` → legacy 与 v2 布局文件 |
| 连线描边颜色 | Legacy：`syncLegacyMindMapConnectionStrokeColors`。V2：`syncMindMapConnectionStrokeColors` |
| 正交边 | `getEdgeTypeForDiagram(..., mode)` |
| 列 vs 子树重算 | `vueFlowIntegration` + `effectiveMindMapCanvasMode` |
| 节点形状、主题预设 | 仅 v2 |
| 折叠 / 定向添加 / 子图 | 仅 v2（`mindMapOps`） |

## 维护者 grep（回归检查）

```bash
rg "readMindMapV2VisualDesignActive|useMindMapV2Chrome|MIND_MAP_GEOMETRY|getMindMapThemeForDiagram" \
  frontend/src/stores/specLoader/mindMap.ts \
  frontend/src/stores/diagram/nodeManagement.ts
```

这些文件中的经典路径应对 v2 导入/调用加门禁。测试：`frontend/tests/mindMapSeparation.spec.ts`、`mindMapColorPalettes.spec.ts`。

## 共享功能区

过时的 V3 外观 **mode** 已去掉（没有语言设置 V3 分段，没有
`FEATURE_MINDMAP_V3_CANVAS`，没有气泡工具栏 / Word V3 功能区 / 属性停靠）。
残留的已存储 `v3` 钳制到 New 画布（`v2`），并且仍使用 `MindMapV2Canvas`。

New 画布功能区和状态栏仍位于
[`frontend/src/canvas-ribbon/`](../../../frontend/src/canvas-ribbon/)（`MindMapRibbonTabs`、
`MindMapStatusBar`、功能区 state/actions）。标题行协作在 `CanvasTopBar` 上。

| 关注点 | 所有者 |
|---------|--------|
| 功能区标签 + 状态 | [`frontend/src/canvas-ribbon/`](../../../frontend/src/canvas-ribbon/) |
| 图示 | 通过 `MindMapCanvasRouter` 的 `MindMapV2Canvas` |
| 设置 | 仅 New 画布；没有画布选择 |
| 残留 `v3` | `parseMindMapCanvasMode` / 培训 `normalize_mindmap_canvas_mode` → `v2` |
| Showcase / export-render | 保持在 **v2** |
| 外观门禁 | `useMindMapV2Chrome()`；布局/主题使用 `isSessionMindMapV2VisualDesignActive` |
