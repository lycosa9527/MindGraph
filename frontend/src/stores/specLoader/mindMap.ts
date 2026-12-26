/**
 * Mind Map Loader
 */
import { DEFAULT_CENTER_X, DEFAULT_CENTER_Y } from '@/composables/diagrams/layoutConfig'
import {
  getMindMapDiagramStyleById,
  mindMapNodeShapeFromPreset,
} from '@/config/mindMapDiagramStyles'
import { MIND_MAP_GEOMETRY, resolveMindMapTopicBorderColor } from '@/config/mindMapGeometry'
import {
  DEFAULT_MIND_MAP_LAYOUT,
  mindMapLayoutFromSpec,
  readMindMapLayoutForMeasure,
  resolveMindMapLayout,
  withMindMapLayoutScope,
} from '@/config/mindMapLayoutOverrides'
import { stackedTextBlock } from '@/diagramBilingual/measure'
import { stampMindMapSecondary } from '@/diagramBilingual/mindMapMirror'
import {
  buildMindMapChildrenMapByConnectionOrder,
  mindMapNodePathKey,
} from '@/stores/diagram/mindMapStylePreservation'
import type { MindMapCanvasMode } from '@/stores/ui'
import type { Connection, DiagramNode } from '@/types'
import {
  isMindMapBranchNumberingEnabled,
  resolveMindMapBranchNumberingNested,
  resolveMindMapBranchNumberingPrefix,
} from '@/utils/mindMapBranchNumbering'
import { readMindMapV2VisualDesignActive } from '@/utils/mindMapCanvasMode'
import { MINDMAP_LEGACY_ID_DATA_KEY } from '@/utils/mindMapIdentityMigrate'
import { isLeftoverMindMapBranchId, mindMapNodeSide } from '@/utils/mindMapLocation'
import { hydrateMindMapBranchTree, readMindMapNodeUid } from '@/utils/mindMapNodeUid'
import type { NodeShape } from '@/utils/nodeShapeStyle'

import {
  learningSheetLayoutSecondary,
  learningSheetLayoutText,
  readLearningSheetBranchFromNode,
  stampLearningSheetBlanksFromBranches,
} from './mindMapLearningSheet'
import { layoutMindMapSideLegacy } from './mindMapLegacyLayout'
import type { MindMapBranchSpec } from './mindMapLegacyLayout'
import {
  estimateNodeWidthForCanvasMode,
  estimateNumberedBranchBoxWidth,
  estimateTopicNodeHeightForCanvasMode,
  estimateTopicNodeWidthForCanvasMode,
  measureBranchNodeHeightForCanvasMode,
  measureMindMapUnderlineBoxMetrics,
  resolveMindMapMeasureShape,
  withMindMapBranchSecondaryBox,
} from './mindMapMeasurements'
import {
  type MindMapMeasureTypography,
  estimateNodeWidthWithTypography,
  estimateTopicNodeHeightWithTypography,
  estimateTopicNodeWidthWithTypography,
  hasCustomMindMapTypography,
  resolveShapeFromMeasureStyle,
} from './mindMapTypographyMeasure'
import { layoutMindMapSideV2 } from './mindMapV2Layout'
import type { SpecLoaderResult } from './types'

export type { MindMapMeasureTypography }
export type MindMapBranch = MindMapBranchSpec

function activeCanvasMode(): 'legacy' | 'v2' {
  return readMindMapV2VisualDesignActive() ? 'v2' : 'legacy'
}

export function estimateNodeWidth(
  text: string,
  nodeId?: string,
  typography?: MindMapMeasureTypography,
  shape?: NodeShape | null
): number {
  const resolvedShape = resolveShapeFromMeasureStyle(typography, shape)
  if (hasCustomMindMapTypography(typography)) {
    return estimateNodeWidthWithTypography(text, nodeId, typography, resolvedShape)
  }
  return estimateNodeWidthForCanvasMode(text, nodeId, activeCanvasMode(), resolvedShape)
}

function numberedFontFromTypography(typography?: MindMapMeasureTypography): {
  fontSize?: number
  fontWeight?: string
  fontFamily?: string
} {
  const custom = typography?.fontSize
  let fontSize: number | undefined
  if (custom != null) {
    const parsed = typeof custom === 'number' ? custom : parseFloat(String(custom))
    if (Number.isFinite(parsed) && parsed > 0) fontSize = parsed
  }
  return {
    fontSize,
    fontWeight: typography?.fontWeight != null ? String(typography.fontWeight) : undefined,
    fontFamily: typography?.fontFamily,
  }
}

/** Box width for prefix chrome + body (``1.`` vs ``第一章`` use different advances). */
export function estimateNumberedBranchWidth(
  label: string,
  prefix: string,
  nodeId?: string,
  typography?: MindMapMeasureTypography,
  shape?: NodeShape | null
): number {
  if (!prefix) {
    return estimateNodeWidth(label, nodeId, typography, shape)
  }
  return estimateNumberedBranchBoxWidth(
    label,
    prefix,
    nodeId,
    resolveShapeFromMeasureStyle(typography, shape),
    numberedFontFromTypography(typography)
  )
}

export function measureNumberedBranchHeight(
  label: string,
  prefix: string,
  nodeId?: string,
  typography?: MindMapMeasureTypography
): number {
  if (!prefix) {
    return measureBranchNodeHeight(label, nodeId, typography)
  }
  return measureBranchNodeHeightForCanvasMode(
    label,
    nodeId,
    'v2',
    numberedFontFromTypography(typography),
    prefix
  )
}

export function measureNumberedBranchUnderlineHeight(
  label: string,
  prefix: string,
  nodeId?: string,
  typography?: MindMapMeasureTypography
): number {
  return measureMindMapUnderlineBoxMetrics(
    label,
    nodeId,
    numberedFontFromTypography(typography),
    prefix
  ).totalHeight
}

export function measureBranchNodeHeight(
  text: string,
  nodeId?: string,
  typography?: MindMapMeasureTypography
): number {
  const mode = hasCustomMindMapTypography(typography) ? 'v2' : activeCanvasMode()
  return measureBranchNodeHeightForCanvasMode(
    text,
    nodeId,
    mode,
    numberedFontFromTypography(typography)
  )
}

export function estimateTopicNodeWidth(
  text: string,
  typography?: MindMapMeasureTypography,
  shape?: NodeShape | null
): number {
  const resolvedShape = resolveShapeFromMeasureStyle(typography, shape)
  if (hasCustomMindMapTypography(typography)) {
    return estimateTopicNodeWidthWithTypography(text, typography, resolvedShape)
  }
  return estimateTopicNodeWidthForCanvasMode(text, activeCanvasMode(), resolvedShape)
}

export function estimateTopicNodeHeight(
  text: string,
  typography?: MindMapMeasureTypography
): number {
  if (hasCustomMindMapTypography(typography)) {
    return estimateTopicNodeHeightWithTypography(text, typography)
  }
  return estimateTopicNodeHeightForCanvasMode(text, activeCanvasMode())
}

/**
 * Distribute branches clockwise matching Python agent logic.
 */
export function distributeBranchesClockwise(branches: MindMapBranch[]): {
  rightBranches: MindMapBranch[]
  leftBranches: MindMapBranch[]
} {
  const total = branches.length
  const midPoint = Math.ceil(total / 2)

  const rightBranches = branches.slice(0, midPoint)
  const leftBranches = branches.slice(midPoint).reverse()

  return { rightBranches, leftBranches }
}

/**
 * Rebuild clockwise order from side arrays (inverse of distributeBranchesClockwise).
 */
export function mindMapBranchesClockwiseOrder(
  rightBranches: MindMapBranch[],
  leftBranches: MindMapBranch[]
): MindMapBranch[] {
  return [...rightBranches, ...leftBranches.slice().reverse()]
}

/**
 * When every top-level branch sits on the left (right empty), redistributes
 * clockwise so the map is balanced again. Right-only maps are left alone —
 * that matches the intentional "right" structure mode.
 */
export function rebalanceMindMapBranchesIfLeftOnly(
  leftBranches: MindMapBranch[],
  rightBranches: MindMapBranch[]
): {
  leftBranches: MindMapBranch[]
  rightBranches: MindMapBranch[]
  redistributed: boolean
} {
  if (rightBranches.length > 0 || leftBranches.length === 0) {
    return { leftBranches, rightBranches, redistributed: false }
  }
  const distributed = distributeBranchesClockwise(
    mindMapBranchesClockwiseOrder(rightBranches, leftBranches)
  )
  return {
    leftBranches: distributed.leftBranches,
    rightBranches: distributed.rightBranches,
    redistributed: true,
  }
}

function sameMindMapBranchList(left: MindMapBranch[], right: MindMapBranch[]): boolean {
  if (left.length !== right.length) return false
  return left.every((branch, index) => {
    const other = right[index]
    if (!other) return false
    if (branch === other) return true
    const uid = typeof branch.uid === 'string' ? branch.uid : ''
    const otherUid = typeof other.uid === 'string' ? other.uid : ''
    return uid === otherUid && branch.text === other.text
  })
}

/**
 * After an L1 delete: if the map was two-sided, redistribute remaining branches
 * clockwise (5→4 keeps 1–2 right and 3+5 left). Right-only structure mode is
 * unchanged; left-only still splits across both sides.
 */
export function rebalanceMindMapBranchesAfterL1Delete(
  leftBranches: MindMapBranch[],
  rightBranches: MindMapBranch[],
  hadBothSidesBefore: boolean
): {
  leftBranches: MindMapBranch[]
  rightBranches: MindMapBranch[]
  redistributed: boolean
} {
  if (!hadBothSidesBefore) {
    return rebalanceMindMapBranchesIfLeftOnly(leftBranches, rightBranches)
  }
  const distributed = distributeBranchesClockwise(
    mindMapBranchesClockwiseOrder(rightBranches, leftBranches)
  )
  const redistributed =
    !sameMindMapBranchList(distributed.leftBranches, leftBranches) ||
    !sameMindMapBranchList(distributed.rightBranches, rightBranches)
  return {
    leftBranches: distributed.leftBranches,
    rightBranches: distributed.rightBranches,
    redistributed,
  }
}

/** The same painted box for edits, numbering, preset changes and canvas restacks. */
export function measureMindMapNodeBox(
  node: DiagramNode,
  prefix: string,
  style: MindMapMeasureTypography,
  shape: NodeShape
): { width: number; height: number } {
  const text = learningSheetLayoutText(node)
  const topic = node.id === 'topic' || node.type === 'topic'
  const width = topic
    ? estimateTopicNodeWidth(text, style, shape)
    : estimateNumberedBranchWidth(text, prefix, node.id, style, shape)
  const height = topic
    ? estimateTopicNodeHeight(text, style)
    : shape === 'underline'
      ? measureNumberedBranchUnderlineHeight(text, prefix, node.id, style)
      : measureNumberedBranchHeight(text, prefix, node.id, style)
  return withMindMapBranchSecondaryBox(
    { width, height },
    text,
    prefix,
    learningSheetLayoutSecondary(node),
    { nodeId: node.id, shape, font: numberedFontFromTypography(style) }
  )
}

export function nodesAndConnectionsToMindMapSpec(
  nodes: DiagramNode[],
  connections: Connection[]
): {
  topic: string
  topicSecondary?: string
  leftBranches: MindMapBranch[]
  rightBranches: MindMapBranch[]
} {
  const topicNode = nodes.find((n) => n.id === 'topic')
  const topic = topicNode?.text ?? ''
  const topicSecondary = (topicNode?.textSecondary ?? '').trim()

  const childrenMap = buildMindMapChildrenMapByConnectionOrder(connections)
  const nodeMap = new Map(nodes.map((n) => [n.id, n]))

  function buildBranch(nodeId: string): MindMapBranch | null {
    const node = nodeMap.get(nodeId)
    if (!node || nodeId === 'topic' || node.type === 'summary') return null
    const childIds = childrenMap.get(nodeId) ?? []
    const children = childIds
      .map((id) => buildBranch(id))
      .filter((b): b is MindMapBranch => b !== null)
    const storedUid = readMindMapNodeUid(node)
    const leftover = isLeftoverMindMapBranchId(nodeId)
    const uid = storedUid ?? (leftover ? undefined : nodeId)
    const storedLegacy = node.data?.[MINDMAP_LEGACY_ID_DATA_KEY]
    const legacyId =
      typeof storedLegacy === 'string' && storedLegacy.trim()
        ? storedLegacy.trim()
        : leftover
          ? nodeId
          : undefined
    const sheet = readLearningSheetBranchFromNode(node)
    return {
      text: sheet.text,
      ...(sheet.textSecondary ? { textSecondary: sheet.textSecondary } : {}),
      uid,
      legacyId,
      ...(sheet.hidden === true
        ? {
            hidden: true,
            hiddenAnswer: sheet.hiddenAnswer,
            ...(sheet.hiddenAnswerSecondary
              ? { hiddenAnswerSecondary: sheet.hiddenAnswerSecondary }
              : {}),
          }
        : {}),
      children: children.length > 0 ? children : undefined,
    }
  }

  const topicChildIds = childrenMap.get('topic') ?? []
  const rightIds = topicChildIds.filter(
    (id) => mindMapNodeSide(id, { nodes, connections }) === 'right'
  )
  const leftIds = topicChildIds.filter(
    (id) => mindMapNodeSide(id, { nodes, connections }) === 'left'
  )

  const rightBranches = rightIds
    .map((id) => buildBranch(id))
    .filter((b): b is MindMapBranch => b !== null)
  const leftBranches = leftIds
    .map((id) => buildBranch(id))
    .filter((b): b is MindMapBranch => b !== null)

  return {
    topic,
    ...(topicSecondary ? { topicSecondary } : {}),
    leftBranches,
    rightBranches,
  }
}

export interface FindBranchResult {
  branch: MindMapBranch
  parentArray: MindMapBranch[]
  indexInParent: number
}

function buildMindMapChildrenMap(connections: Connection[]): Map<string, string[]> {
  return buildMindMapChildrenMapByConnectionOrder(connections)
}

function findBranchByPathKey(
  rightBranches: MindMapBranch[],
  leftBranches: MindMapBranch[],
  pathKey: string
): FindBranchResult | null {
  const slash = pathKey.indexOf('/')
  if (slash < 0) return null
  const side = pathKey.slice(0, slash)
  if (side !== 'l' && side !== 'r') return null
  const indexParts = pathKey
    .slice(slash + 1)
    .split('/')
    .filter((part) => part.length > 0)
  const indices = indexParts.map((part) => parseInt(part, 10))
  if (indices.length === 0 || indices.some((n) => Number.isNaN(n))) return null

  let parentArray = side === 'l' ? leftBranches : rightBranches
  let branch: MindMapBranch | null = null
  for (let depth = 0; depth < indices.length; depth += 1) {
    const idx = indices[depth]
    if (idx < 0 || idx >= parentArray.length) return null
    branch = parentArray[idx]
    if (depth < indices.length - 1) {
      const children = branch.children
      if (!children || children.length === 0) return null
      parentArray = children
    }
  }
  if (!branch) return null
  return { branch, parentArray, indexInParent: indices[indices.length - 1] }
}

/** Resolve a branch spec entry by the diagram's actual node id (not a regenerated counter). */
export function findBranchByNodeId(
  rightBranches: MindMapBranch[],
  leftBranches: MindMapBranch[],
  nodeId: string,
  connections: Connection[]
): FindBranchResult | null {
  const childrenMap = buildMindMapChildrenMap(connections)
  let result: FindBranchResult | null = null

  function walkLevel(
    nodeIds: string[],
    branches: MindMapBranch[],
    parentArray: MindMapBranch[]
  ): boolean {
    const limit = Math.min(nodeIds.length, branches.length)
    for (let i = 0; i < limit; i++) {
      const currentId = nodeIds[i]
      if (currentId === nodeId) {
        result = { branch: branches[i], parentArray, indexInParent: i }
        return true
      }
      const childIds = childrenMap.get(currentId) ?? []
      const childBranches = branches[i].children
      if (childIds.length > 0 && childBranches && childBranches.length > 0) {
        if (walkLevel(childIds, childBranches, childBranches)) {
          return true
        }
      }
    }
    return false
  }

  const topicChildIds = childrenMap.get('topic') ?? []
  const rightIds = topicChildIds.filter((id) => mindMapNodeSide(id, { connections }) === 'right')
  const leftIds = topicChildIds.filter((id) => mindMapNodeSide(id, { connections }) === 'left')

  if (walkLevel(rightIds, rightBranches, rightBranches)) return result
  if (walkLevel(leftIds, leftBranches, leftBranches)) return result

  const pathKey = mindMapNodePathKey(nodeId, connections)
  if (pathKey && pathKey !== 'topic') {
    return findBranchByPathKey(rightBranches, leftBranches, pathKey)
  }
  return null
}

type LoadMindMapSpecOptions = {
  /**
   * Session-owned canvas mode. When omitted, falls back to the viewer UI preference
   * (editor mutation paths). Showcase / export must pass the session mode.
   */
  canvasMode?: MindMapCanvasMode
}

export function loadMindMapSpec(
  spec: Record<string, unknown>,
  options?: LoadMindMapSpecOptions
): SpecLoaderResult {
  const canvasMode: MindMapCanvasMode =
    options?.canvasMode ?? (readMindMapV2VisualDesignActive() ? 'v2' : 'legacy')
  const layout =
    canvasMode === 'v2'
      ? resolveMindMapLayout(mindMapLayoutFromSpec(spec))
      : DEFAULT_MIND_MAP_LAYOUT
  return withMindMapLayoutScope(layout, () => loadMindMapSpecInScope(spec, canvasMode))
}

function loadMindMapSpecInScope(
  spec: Record<string, unknown>,
  canvasMode: MindMapCanvasMode
): SpecLoaderResult {
  const stampedTopicSecondary = stampMindMapSecondary(spec)
  const carriedTopicSecondary =
    typeof spec.topicSecondary === 'string' ? spec.topicSecondary.trim() : ''
  const topicSecondary = stampedTopicSecondary || carriedTopicSecondary
  const topic = (spec.topic as string) || (spec.central_topic as string) || ''

  let rightBranches: MindMapBranch[]
  let leftBranches: MindMapBranch[]

  if (spec.preserveLeftRight && spec.leftBranches && spec.rightBranches) {
    rightBranches = spec.rightBranches as MindMapBranch[]
    leftBranches = spec.leftBranches as MindMapBranch[]
  } else if (spec.leftBranches || spec.left || spec.rightBranches || spec.right) {
    const left = (spec.leftBranches as MindMapBranch[]) || (spec.left as MindMapBranch[]) || []
    const right = (spec.rightBranches as MindMapBranch[]) || (spec.right as MindMapBranch[]) || []
    const allBranches = [...left, ...right]
    const distributed = distributeBranchesClockwise(allBranches)
    rightBranches = distributed.rightBranches
    leftBranches = distributed.leftBranches
  } else if (Array.isArray(spec.children)) {
    const allBranches = spec.children as MindMapBranch[]
    const distributed = distributeBranchesClockwise(allBranches)
    rightBranches = distributed.rightBranches
    leftBranches = distributed.leftBranches
  } else {
    rightBranches = []
    leftBranches = []
  }

  const allBranches = [...rightBranches, ...leftBranches]
  hydrateMindMapBranchTree(rightBranches)
  hydrateMindMapBranchTree(leftBranches)
  const v2Visuals = canvasMode === 'v2'
  const diagramStyleId =
    (spec._mindmap_diagram_style as string | undefined) ??
    (spec.mindmap_diagram_style as string | undefined)
  const diagramStyle = getMindMapDiagramStyleById(diagramStyleId)
  const topicShape = v2Visuals
    ? mindMapNodeShapeFromPreset({ id: 'topic', type: 'topic' }, diagramStyle)
    : resolveMindMapMeasureShape(null)

  const centerX = DEFAULT_CENTER_X
  const centerY = DEFAULT_CENTER_Y
  const rankSeparation = v2Visuals
    ? readMindMapLayoutForMeasure().rankSeparation
    : DEFAULT_MIND_MAP_LAYOUT.rankSeparation

  let topicWidth = estimateTopicNodeWidthForCanvasMode(topic, canvasMode, topicShape)
  let topicEstimatedHeight = estimateTopicNodeHeightForCanvasMode(topic, canvasMode)
  if (topicSecondary) {
    const block = v2Visuals
      ? withMindMapBranchSecondaryBox(
          { width: topicWidth, height: topicEstimatedHeight },
          topic,
          '',
          topicSecondary,
          {
            nodeId: 'topic',
            shape: topicShape,
            font: { fontSize: MIND_MAP_GEOMETRY.topicFontSize },
          }
        )
      : stackedTextBlock(
          topicWidth,
          topicEstimatedHeight,
          Math.ceil(topicSecondary.length * 9),
          16,
          topicSecondary
        )
    topicWidth = block.width
    topicEstimatedHeight = block.height
  }

  const nodes: DiagramNode[] = []
  const connections: Connection[] = []

  const topicNode: DiagramNode = {
    id: 'topic',
    text: topic,
    ...(topicSecondary ? { textSecondary: topicSecondary } : {}),
    type: 'topic',
    position: {
      x: centerX - topicWidth / 2,
      y: centerY - topicEstimatedHeight / 2,
    },
    data: {
      totalBranchCount: allBranches.length,
      estimatedWidth: topicWidth,
      estimatedHeight: topicEstimatedHeight,
    },
    ...(v2Visuals ? { style: { nodeShape: topicShape } } : {}),
  }
  nodes.push(topicNode)

  if (v2Visuals) {
    const topicBorderColor = resolveMindMapTopicBorderColor(topicNode)
    const layoutNumbering = {
      enabled: isMindMapBranchNumberingEnabled(spec),
      prefixStyle: resolveMindMapBranchNumberingPrefix(spec._mindmap_branch_numbering_prefix),
      nestedStyle: resolveMindMapBranchNumberingNested(spec._mindmap_branch_numbering_nested),
    }
    layoutMindMapSideV2(
      rightBranches,
      'right',
      centerX,
      centerY,
      topicWidth,
      rankSeparation,
      nodes,
      connections,
      0,
      topicBorderColor,
      diagramStyleId,
      layoutNumbering
    )
    layoutMindMapSideV2(
      leftBranches,
      'left',
      centerX,
      centerY,
      topicWidth,
      rankSeparation,
      nodes,
      connections,
      rightBranches.length,
      topicBorderColor,
      diagramStyleId,
      layoutNumbering
    )
  } else {
    layoutMindMapSideLegacy(
      rightBranches,
      'right',
      centerX,
      centerY,
      topicWidth,
      rankSeparation,
      nodes,
      connections,
      0
    )
    layoutMindMapSideLegacy(
      leftBranches,
      'left',
      centerX,
      centerY,
      topicWidth,
      rankSeparation,
      nodes,
      connections,
      rightBranches.length
    )
  }

  stampLearningSheetBlanksFromBranches([...rightBranches, ...leftBranches], nodes)

  return { nodes, connections }
}
