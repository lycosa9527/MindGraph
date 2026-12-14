/**
 * Brace Map Loader
 *
 * Custom column-based layout (like mind map) using actual DOM-measured
 * dimensions from Pinia store. No Dagre dependency.
 *
 * X: Each depth level forms a left-aligned column. Column X chains outward
 *    from the root using max-width-per-depth + rank gap.
 * Y: Bottom-up recursive stacking -- leaf nodes stack with sibling gap,
 *    parents vertically center on their children.
 */
import {
  BRACE_MAP_LEVEL_WIDTH,
  BRACE_MAP_NODE_SPACING,
  BRACE_NODE_CONTENT_MAX_WIDTH,
  BRACE_NODE_MAX_WIDTH,
  DEFAULT_NODE_HEIGHT,
  DEFAULT_NODE_WIDTH,
  DEFAULT_PADDING,
  NODE_MIN_DIMENSIONS,
} from '@/composables/diagrams/layoutConfig'
import { heightWithSecondaryLine } from '@/diagramBilingual/measure'
import type { Connection, DiagramNode, MindMapAdornmentsByPath } from '@/types'
import {
  BRACE_MAP_UID_DATA_KEY,
  BRACE_WHOLE_NODE_ID,
  isLeftoverBraceMapId,
  takeBraceMapStableId,
} from '@/utils/braceMapIdentity'
import { measuredBoxExtent } from '@/utils/measuredBoxExtent'
import { textWithIconAdornment } from '@/utils/mindMapAdornments'
import { measureThinkingMapLabelBlockPx } from '@/utils/mindMapTextWrap'
import { thinkingMapStampedBranchColor } from '@/utils/thinkingMapChrome'
import { resolveBraceMapDimensionLabelWidth } from '@/utils/treeMapLabelLayout'

import { learningSheetLayoutSecondary, learningSheetLayoutText } from './mindMapLearningSheet'
import {
  diagramLabelLikelyNeedsRenderedMeasure,
  measureRenderedDiagramLabelHeight,
} from './textMeasurement'
import type { SpecLoaderResult } from './types'

interface BraceNode {
  id?: string
  text: string
  textSecondary?: string
  parts?: BraceNode[]
}

const BRACE_TOPIC_FONT_SIZE = 18
const BRACE_PART_FONT_SIZE = 16
const BRACE_SUBPART_FONT_SIZE = 14
const BRACE_TOPIC_PADDING_X = 36 + 3 // 18px each side + 1.5px border
const BRACE_PILL_PADDING_X = 36 + 3 // 18px each side + 1.5px border
const BRACE_NODE_BASE_MAX_TEXT_WIDTH = 350
const BRACE_TOPIC_BASE_MAX_TEXT_WIDTH = 300
/** Gap between the topic's bottom edge and the dimension label under it. */
const BRACE_DIMENSION_LABEL_GAP = 20

function braceDimensionLabelPosition(
  rootPos: { x: number; y: number } | undefined,
  rootW: number,
  rootH: number,
  labelWidth: number
): { x: number; y: number } {
  const topicCenterX = (rootPos?.x ?? DEFAULT_PADDING) + rootW / 2
  return {
    x: topicCenterX - labelWidth / 2,
    y: (rootPos?.y ?? DEFAULT_PADDING) + rootH + BRACE_DIMENSION_LABEL_GAP,
  }
}

function getBraceFontSize(depth: number): number {
  if (depth === 0) return BRACE_TOPIC_FONT_SIZE
  if (depth === 1) return BRACE_PART_FONT_SIZE
  return BRACE_SUBPART_FONT_SIZE
}

interface BraceTypography {
  fontSize: number
  fontWeight: string
  fontFamily?: string
}

function braceTypographyFromNode(
  diagramNode: DiagramNode | undefined,
  depth: number
): BraceTypography {
  const baseSize = getBraceFontSize(depth)
  const fs =
    typeof diagramNode?.style?.fontSize === 'number' ? diagramNode.style.fontSize : baseSize
  const defaultWeight = depth === 0 ? 'bold' : 'normal'
  const fontWeight = (diagramNode?.style?.fontWeight as string | undefined) ?? defaultWeight
  const fontFamily = diagramNode?.style?.fontFamily
  return { fontSize: fs, fontWeight, fontFamily }
}

function estimateBraceNodeWidth(text: string, depth: number, typo?: BraceTypography): number {
  const trimmed = (text || '').trim()
  const fontSize = typo?.fontSize ?? getBraceFontSize(depth)
  const fontWeight = typo?.fontWeight ?? (depth === 0 ? 'bold' : 'normal')
  const fontFamily = typo?.fontFamily
  const paddingX = depth === 0 ? BRACE_TOPIC_PADDING_X : BRACE_PILL_PADDING_X
  const maxTextW = depth === 0 ? BRACE_TOPIC_BASE_MAX_TEXT_WIDTH : BRACE_NODE_BASE_MAX_TEXT_WIDTH
  const block = measureThinkingMapLabelBlockPx(trimmed || ' ', fontSize, maxTextW, {
    fontWeight,
    fontFamily,
    columnCeiling: BRACE_NODE_CONTENT_MAX_WIDTH,
  })
  const width = Math.ceil(block.width + paddingX)
  const minWidth =
    depth === 0 ? NODE_MIN_DIMENSIONS.topic.minWidth : NODE_MIN_DIMENSIONS.brace.minWidth
  return Math.max(minWidth, Math.min(BRACE_NODE_MAX_WIDTH, width || DEFAULT_NODE_WIDTH))
}

/**
 * Estimate node height accounting for text wrapping and KaTeX formulas.
 * Uses the shared thinking-map wrap at the depth column. CSS text-wrap: balance
 * handles the painted lines; this is the matching layout-pass size.
 * For KaTeX labels the rendered DOM height is measured directly so the
 * layout doesn't rely on inaccurate plain-text heuristics.
 */
function estimateBraceNodeHeight(text: string, depth: number, typo?: BraceTypography): number {
  const trimmed = (text || '').trim()
  if (!trimmed || typeof document === 'undefined') return DEFAULT_NODE_HEIGHT

  const fontSize = typo?.fontSize ?? getBraceFontSize(depth)
  const fontWeight = typo?.fontWeight ?? (depth === 0 ? 'bold' : 'normal')
  const fontFamily = typo?.fontFamily
  const maxTextWidth =
    depth === 0 ? BRACE_TOPIC_BASE_MAX_TEXT_WIDTH : BRACE_NODE_BASE_MAX_TEXT_WIDTH
  const paddingY = 18

  if (diagramLabelLikelyNeedsRenderedMeasure(trimmed)) {
    const contentH = measureRenderedDiagramLabelHeight(
      trimmed,
      fontSize,
      Math.min(maxTextWidth, BRACE_NODE_CONTENT_MAX_WIDTH),
      {
        fontWeight,
        fontFamily,
      }
    )
    return Math.max(DEFAULT_NODE_HEIGHT, Math.ceil(contentH + paddingY))
  }

  const block = measureThinkingMapLabelBlockPx(trimmed, fontSize, maxTextWidth, {
    fontWeight,
    fontFamily,
    columnCeiling: BRACE_NODE_CONTENT_MAX_WIDTH,
  })
  if (block.lineCount <= 1) return DEFAULT_NODE_HEIGHT
  return Math.max(DEFAULT_NODE_HEIGHT, Math.ceil(block.height + paddingY))
}

// ---------------------------------------------------------------------------
// Flatten tree
// ---------------------------------------------------------------------------

interface FlatNode {
  id: string
  text: string
  depth: number
  width: number
  height: number
}

function refreshBraceFlatNodesFromDiagram(
  flatNodes: FlatNode[],
  diagramById: Map<string, DiagramNode>,
  adornments: MindMapAdornmentsByPath = {}
): void {
  for (const fn of flatNodes) {
    const diagramNode = diagramById.get(fn.id)
    const typo = braceTypographyFromNode(diagramNode, fn.depth)
    fn.text = diagramNode
      ? textWithIconAdornment(learningSheetLayoutText(diagramNode), adornments[diagramNode.id])
      : fn.text
    fn.width = estimateBraceNodeWidth(fn.text, fn.depth, typo)
    fn.height = heightWithSecondaryLine(
      estimateBraceNodeHeight(fn.text, fn.depth, typo),
      diagramNode ? learningSheetLayoutSecondary(diagramNode) : undefined,
      typo.fontSize
    )
  }
}

/**
 * `mint` — spec load. `takeBraceMapStableId` keeps a live UUID and mints
 * when the slot id is a leftover alias (`brace-part-0`, `brace-1-0`, …).
 * `live` — layout. The canvas id is already the dual-id result. Minting
 * again writes coordinates onto an id the canvas does not have.
 */
type BraceFlattenMode = 'mint' | 'live'

function resolveBraceFlattenId(
  node: BraceNode,
  depth: number,
  claimedIds: Set<string>,
  mode: BraceFlattenMode
): string {
  if (mode === 'live' && node.id) {
    claimedIds.add(node.id)
    return node.id
  }
  const preferred =
    depth === 0
      ? BRACE_WHOLE_NODE_ID
      : node.id && !isLeftoverBraceMapId(node.id)
        ? node.id
        : undefined
  const nodeId =
    preferred === BRACE_WHOLE_NODE_ID
      ? BRACE_WHOLE_NODE_ID
      : takeBraceMapStableId(claimedIds, preferred)
  claimedIds.add(nodeId)
  return nodeId
}

function flattenTree(
  node: BraceNode,
  depth: number,
  parentId: string | null,
  nodes: FlatNode[],
  edges: { source: string; target: string }[],
  claimedIds: Set<string>,
  mode: BraceFlattenMode = 'mint'
): string {
  const nodeId = resolveBraceFlattenId(node, depth, claimedIds, mode)
  const nodeWidth = estimateBraceNodeWidth(node.text, depth)
  const nodeHeight = heightWithSecondaryLine(
    estimateBraceNodeHeight(node.text, depth),
    node.textSecondary,
    getBraceFontSize(depth)
  )

  nodes.push({ id: nodeId, text: node.text, depth, width: nodeWidth, height: nodeHeight })

  if (parentId) {
    edges.push({ source: parentId, target: nodeId })
  }

  if (node.parts && node.parts.length > 0) {
    node.parts.forEach((part) => {
      flattenTree(part, depth + 1, nodeId, nodes, edges, claimedIds, mode)
    })
  }

  return nodeId
}

// ---------------------------------------------------------------------------
// Custom column layout (replaces Dagre)
// ---------------------------------------------------------------------------

interface LayoutResult {
  positions: Map<string, { x: number; y: number }>
}

function braceChildrenMap(edges: readonly { source: string; target: string }[]) {
  const childrenMap = new Map<string, string[]>()
  for (const e of edges) {
    const kids = childrenMap.get(e.source)
    if (kids) kids.push(e.target)
    else childrenMap.set(e.source, [e.target])
  }
  return childrenMap
}

function braceRootId(
  flatNodes: readonly FlatNode[],
  edges: readonly { source: string; target: string }[]
): string | undefined {
  const targetIds = new Set(edges.map((e) => e.target))
  return flatNodes.find((n) => !targetIds.has(n.id))?.id
}

function computeColumnLayout(
  flatNodes: FlatNode[],
  edges: { source: string; target: string }[],
  nodeDimensions: Record<string, { width: number; height: number }> = {},
  topicColumnMinWidth = 0
): LayoutResult {
  const nodeMap = new Map<string, FlatNode>()
  for (const n of flatNodes) nodeMap.set(n.id, n)

  const childrenMap = braceChildrenMap(edges)

  const getW = (id: string): number =>
    measuredBoxExtent(
      nodeDimensions[id]?.width,
      nodeMap.get(id)?.width ?? DEFAULT_NODE_WIDTH,
      NODE_MIN_DIMENSIONS.brace.minWidth
    )
  const getH = (id: string): number =>
    measuredBoxExtent(
      nodeDimensions[id]?.height,
      nodeMap.get(id)?.height ?? DEFAULT_NODE_HEIGHT,
      NODE_MIN_DIMENSIONS.brace.minHeight
    )

  // --- X: column positions (left-aligned per depth) ---
  const maxDepth = flatNodes.reduce((m, n) => Math.max(m, n.depth), 0)
  // The dimension label sits under the topic, so the topic column clears it.
  const maxWidthByDepth = new Map<number, number>([[0, topicColumnMinWidth]])
  for (const n of flatNodes) {
    const w = getW(n.id)
    maxWidthByDepth.set(n.depth, Math.max(maxWidthByDepth.get(n.depth) ?? 0, w))
  }

  const columnX = new Map<number, number>()
  let x = DEFAULT_PADDING
  for (let d = 0; d <= maxDepth; d++) {
    columnX.set(d, x)
    x += (maxWidthByDepth.get(d) ?? DEFAULT_NODE_WIDTH) + BRACE_MAP_LEVEL_WIDTH
  }

  // --- Y: bottom-up recursive stacking ---
  const newY = new Map<string, number>()
  const childrenTotals = new Map<string, number>()

  function computeSubtreeSpan(nodeId: string): number {
    const h = getH(nodeId)
    const kids = childrenMap.get(nodeId)
    if (!kids || kids.length === 0) return h
    const childrenTotal =
      kids.reduce((sum, kid) => sum + computeSubtreeSpan(kid), 0) +
      (kids.length - 1) * BRACE_MAP_NODE_SPACING
    childrenTotals.set(nodeId, childrenTotal)
    return Math.max(h, childrenTotal)
  }

  function assignSubtreeY(nodeId: string, startY: number): number {
    const h = getH(nodeId)
    const kids = childrenMap.get(nodeId)

    if (!kids || kids.length === 0) {
      newY.set(nodeId, startY)
      return startY + h
    }

    const childrenTotal = childrenTotals.get(nodeId) ?? 0

    if (childrenTotal >= h) {
      let y = startY
      for (let i = 0; i < kids.length; i++) {
        if (i > 0) y += BRACE_MAP_NODE_SPACING
        y = assignSubtreeY(kids[i], y)
      }
      // Center on the subtree block. Child node boxes sit in the middle of
      // their own subparts, so using those boxes drops the parent when the
      // last branch is taller than the first.
      const childCenter = (startY + y) / 2
      newY.set(nodeId, childCenter - h / 2)
      return y
    }

    newY.set(nodeId, startY)
    const shift = (h - childrenTotal) / 2
    let y = startY + shift
    for (let i = 0; i < kids.length; i++) {
      if (i > 0) y += BRACE_MAP_NODE_SPACING
      y = assignSubtreeY(kids[i], y)
    }
    return startY + h
  }

  const rootId = braceRootId(flatNodes, edges) ?? flatNodes[0]?.id
  if (rootId) {
    computeSubtreeSpan(rootId)
    assignSubtreeY(rootId, DEFAULT_PADDING)
  }

  // Build final positions
  // Leaf (children) nodes → left-aligned within their column
  // Non-leaf (brace/part) nodes and the topic → center-aligned within their column
  const positions = new Map<string, { x: number; y: number }>()
  for (const n of flatNodes) {
    const baseX = columnX.get(n.depth) ?? DEFAULT_PADDING
    const kids = childrenMap.get(n.id)
    const isLeaf = !kids || kids.length === 0
    let nodeX: number
    if (isLeaf && n.depth > 0) {
      nodeX = baseX
    } else {
      const w = getW(n.id)
      const maxW = maxWidthByDepth.get(n.depth) ?? DEFAULT_NODE_WIDTH
      nodeX = baseX + (maxW - w) / 2
    }
    positions.set(n.id, {
      x: nodeX,
      y: newY.get(n.id) ?? DEFAULT_PADDING,
    })
  }

  return { positions }
}

// ---------------------------------------------------------------------------
// Group index (color scheme)
// ---------------------------------------------------------------------------

function computeGroupIndices(
  flatNodes: FlatNode[],
  edges: { source: string; target: string }[]
): Map<string, number> {
  const rootId = braceRootId(flatNodes, edges)
  const childrenMap = braceChildrenMap(edges)

  const groupIndexMap = new Map<string, number>()
  if (!rootId) return groupIndexMap

  const rootChildren = childrenMap.get(rootId) ?? []
  rootChildren.forEach((childId, idx) => {
    groupIndexMap.set(childId, idx)
  })

  // Propagate parent group index to descendants
  function propagate(nodeId: string): void {
    const kids = childrenMap.get(nodeId) ?? []
    const parentGroup = groupIndexMap.get(nodeId)
    for (const kid of kids) {
      if (parentGroup !== undefined && !groupIndexMap.has(kid)) {
        groupIndexMap.set(kid, parentGroup)
      }
      propagate(kid)
    }
  }

  for (const child of rootChildren) {
    propagate(child)
  }

  return groupIndexMap
}

// ---------------------------------------------------------------------------
// Public API
// ---------------------------------------------------------------------------

export function loadBraceMapSpec(spec: Record<string, unknown>): SpecLoaderResult {
  const nodes: DiagramNode[] = []
  const connections: Connection[] = []
  const dimension = spec.dimension as string | undefined

  let wholeNode: BraceNode | undefined

  if (typeof spec.whole === 'object' && spec.whole !== null) {
    wholeNode = spec.whole as BraceNode
  } else if (typeof spec.whole === 'string') {
    const parts = spec.parts as
      Array<{ name: string; subparts?: Array<{ name: string }> }> | undefined
    wholeNode = {
      id: BRACE_WHOLE_NODE_ID,
      text: spec.whole,
      parts: parts?.map((p) => ({
        text: p.name || '',
        parts: p.subparts?.map((sp) => ({
          text: sp.name || '',
        })),
      })),
    }
  }

  if (wholeNode) {
    const flatNodes: FlatNode[] = []
    const edges: { source: string; target: string }[] = []
    flattenTree(
      wholeNode,
      0,
      null,
      flatNodes,
      edges,
      new Set<string>([BRACE_WHOLE_NODE_ID, 'dimension-label'])
    )

    const labelWidth =
      dimension !== undefined ? resolveBraceMapDimensionLabelWidth(dimension || '') : 0
    const layout = computeColumnLayout(flatNodes, edges, {}, labelWidth)
    const groupIndexMap = computeGroupIndices(flatNodes, edges)

    for (const fn of flatNodes) {
      const pos = layout.positions.get(fn.id)
      const groupIndex = groupIndexMap.get(fn.id)
      const node: DiagramNode = {
        id: fn.id,
        text: fn.text || '',
        type: fn.depth === 0 ? 'topic' : 'brace',
        position: pos ?? { x: DEFAULT_PADDING, y: DEFAULT_PADDING },
        data: fn.depth > 0 ? { [BRACE_MAP_UID_DATA_KEY]: fn.id } : {},
      }
      if (groupIndex !== undefined) {
        const color = thinkingMapStampedBranchColor(groupIndex)
        node.data = { ...node.data, groupIndex }
        node.style = { backgroundColor: color.fill, borderColor: color.border }
      }
      nodes.push(node)
    }

    for (const edge of edges) {
      connections.push({
        id: `edge-${edge.source}-${edge.target}`,
        source: edge.source,
        target: edge.target,
      })
    }

    if (dimension !== undefined) {
      const rootNode = flatNodes.find((n) => n.depth === 0)
      const rootPos = rootNode ? layout.positions.get(rootNode.id) : undefined
      const rootW = rootNode?.width ?? DEFAULT_NODE_WIDTH
      const rootH = rootNode?.height ?? DEFAULT_NODE_HEIGHT
      nodes.push({
        id: 'dimension-label',
        text: dimension || '',
        type: 'label',
        position: braceDimensionLabelPosition(rootPos, rootW, rootH, labelWidth),
      })
    }
  }

  return {
    nodes,
    connections,
    metadata: {
      dimension,
      alternativeDimensions: spec.alternative_dimensions as string[] | undefined,
    },
  }
}

/**
 * Drop size stamps from saved brace nodes. Load seeds node dimensions from
 * them as if measured, but the layout sizes every box from its text, so a
 * stamp from an older font or estimator moves the columns after first paint.
 */
export function stripBraceMapSizeStamps(nodes: DiagramNode[]): DiagramNode[] {
  return nodes.map((node) => {
    if (!node.data || !('estimatedWidth' in node.data || 'estimatedHeight' in node.data)) {
      return node
    }
    const { estimatedWidth: _width, estimatedHeight: _height, ...data } = node.data
    return { ...node, data }
  })
}

/**
 * Recalculate brace map layout using column-based positioning and
 * actual DOM-measured dimensions from Pinia store.
 */
export function recalculateBraceMapLayout(
  nodes: DiagramNode[],
  connections: Connection[],
  nodeDimensions: Record<string, { width: number; height: number }> = {},
  adornments: MindMapAdornmentsByPath = {}
): DiagramNode[] {
  const labelNode = nodes.find((n) => n.type === 'label' || n.id === 'dimension-label')
  const treeNodes = nodes.filter((n) => n.type !== 'label' && n.id !== 'dimension-label')
  if (treeNodes.length === 0) return nodes

  const targetIds = new Set(connections.map((c) => c.target))
  const rootNode =
    treeNodes.find((n) => n.id === BRACE_WHOLE_NODE_ID) ??
    treeNodes.find((n) => !targetIds.has(n.id)) ??
    treeNodes[0]
  const rootId = rootNode.id

  const childrenMap = braceChildrenMap(connections)
  const diagramById = new Map<string, DiagramNode>()
  for (const n of treeNodes) {
    if (n.id) diagramById.set(n.id, n)
  }

  const visited = new Set<string>()
  function buildTree(node: DiagramNode): BraceNode {
    visited.add(node.id)
    const parts: BraceNode[] = []
    for (const id of childrenMap.get(node.id) ?? []) {
      const child = diagramById.get(id)
      if (child && !visited.has(id)) parts.push(buildTree(child))
    }
    return {
      id: node.id,
      text: learningSheetLayoutText(node),
      textSecondary: learningSheetLayoutSecondary(node),
      parts: parts.length > 0 ? parts : undefined,
    }
  }

  const wholeNode = buildTree(rootNode)
  const flatNodes: FlatNode[] = []
  const edges: { source: string; target: string }[] = []
  // Reserved ids only. Do not pre-claim live UUIDs: takeBraceMapStableId
  // treats a claimed id as taken and mints a replacement.
  flattenTree(
    wholeNode,
    0,
    null,
    flatNodes,
    edges,
    new Set<string>([BRACE_WHOLE_NODE_ID, 'dimension-label']),
    'live'
  )

  refreshBraceFlatNodesFromDiagram(flatNodes, diagramById, adornments)

  const labelWidth = labelNode
    ? resolveBraceMapDimensionLabelWidth(
        learningSheetLayoutText(labelNode),
        nodeDimensions[labelNode.id]?.width
      )
    : 0
  const layout = computeColumnLayout(flatNodes, edges, nodeDimensions, labelWidth)
  const groupIndexMap = computeGroupIndices(flatNodes, edges)

  const nodeMap = new Map(treeNodes.map((n) => [n.id, { ...n }]))
  for (const fn of flatNodes) {
    const pos = layout.positions.get(fn.id)
    const node = nodeMap.get(fn.id)
    if (node && pos) {
      node.position = pos
      const groupIndex = groupIndexMap.get(fn.id)
      if (groupIndex !== undefined) {
        const color = thinkingMapStampedBranchColor(groupIndex)
        node.data = { ...node.data, groupIndex }
        node.style = {
          ...node.style,
          backgroundColor: node.style?.backgroundColor || color.fill,
          borderColor: node.style?.borderColor || color.border,
        }
      }
    }
  }

  let result = Array.from(nodeMap.values())

  if (labelNode) {
    const rootFlatNode = flatNodes.find((n) => n.depth === 0)
    const rootPos = rootFlatNode ? layout.positions.get(rootFlatNode.id) : undefined
    const rootW = measuredBoxExtent(
      nodeDimensions[rootId]?.width,
      rootFlatNode?.width ?? DEFAULT_NODE_WIDTH,
      NODE_MIN_DIMENSIONS.brace.minWidth
    )
    const rootH = measuredBoxExtent(
      nodeDimensions[rootId]?.height,
      rootFlatNode?.height ?? DEFAULT_NODE_HEIGHT,
      NODE_MIN_DIMENSIONS.brace.minHeight
    )
    result = [
      ...result,
      {
        ...labelNode,
        position: braceDimensionLabelPosition(rootPos, rootW, rootH, labelWidth),
      },
    ]
  }

  return result
}
