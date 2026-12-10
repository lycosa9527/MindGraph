import {
  DEFAULT_MINDMAP_RANK_SEPARATION,
  DEFAULT_NODE_HEIGHT,
  DEFAULT_NODE_WIDTH,
} from '@/composables/diagrams/layoutConfig'
import { mindMapAdaptiveBranchGap, mindMapAdaptiveSiblingGap } from '@/config/mindMapAdaptiveGaps'
import { resolveMindMapNodeShape } from '@/config/mindMapDiagramStyles'
import {
  mindMapConnectionAnchorY,
  mindMapNodeTopYForAnchorY,
  resolveMindMapTopicLayoutWidth,
} from '@/config/mindMapGeometry'
import type { Connection, DiagramNode } from '@/types'
import { isMindMapConnectorVerboseDebugEnabled } from '@/utils/mindMapConnectorDebugLevel'
import { logMindMapProcess } from '@/utils/mindMapConnectorDebugVerbose'
import { scheduleMindMapRelayoutWhenFontsLoad } from '@/utils/mindMapFontRelayout'
import {
  markMindMapLoadFirstMeasure,
  markMindMapLoadStage,
  scheduleMindMapLoadSettle,
} from '@/utils/mindMapLoadDebug'
import {
  buildMindMapTreeChildrenMap,
  mindMapNodeSide,
  mindMapSideToChar,
} from '@/utils/mindMapLocation'
import {
  applyMindMapL1HeightDeltaShift,
  centerMindMapSidePacksOnTopic,
  computeSymmetricRootStartYs,
  resolveMindMapSiblingSubtreeOverlaps,
  settleMindMapPreserveYLayout,
} from '@/utils/mindMapSideStacking'
import {
  expandMindMapLayoutSizesForImages,
  mindMapTopicWidthWithImage,
} from '@/utils/nodeImageFrame'
import type { NodeShape } from '@/utils/nodeShapeStyle'

import type { DiagramContext } from './types'

/**
 * Mind map layout width tracking slice.
 * Manages topic-node and per-node measured widths,
 * triggering reactive column-position recalculation.
 *
 * Batch mode (after loadFromSpec): accumulate unique node measure reports, then
 * one recalc when all expected nodes report (or safety timeout). Value-equal
 * reports still count — seeded estimates often match DOM within 1px.
 */
/** After the last unique measure report, flush without waiting for reused nodes. */
const MEASURE_BATCH_QUIET_MS = 64
/**
 * Fallback when mounts never report. Cancelled on the first unique report so a
 * long main-thread stall cannot leave an overdue timer racing quiet flush.
 */
const MEASURE_BATCH_ARM_SAFETY_MS = 1500
/** Fallback after progress has started but quiet/count0 never completes. */
const MEASURE_BATCH_PROGRESS_SAFETY_MS = 750

export function useMindMapLayoutSlice(ctx: DiagramContext) {
  let measureBatchExpected = 0
  let measureBatchReported: Set<string> | null = null
  let measureBatchSafetyTimer: ReturnType<typeof setTimeout> | null = null
  let measureBatchQuietTimer: ReturnType<typeof setTimeout> | null = null
  let numberingLayoutHold = false
  let numberingHoldTimer: ReturnType<typeof setTimeout> | null = null

  function beginMindMapNumberingLayoutHold(): void {
    numberingLayoutHold = true
    if (numberingHoldTimer != null) {
      clearTimeout(numberingHoldTimer)
    }
    numberingHoldTimer = setTimeout(() => {
      numberingHoldTimer = null
      numberingLayoutHold = false
      if (ctx.type.value === 'mindmap' || ctx.type.value === 'mind_map') {
        ctx.scheduleMindMapRecalc()
      }
    }, 120)
  }

  function isStaleNumberingWidth(nodeId: string, width: number): boolean {
    if (!numberingLayoutHold) return false
    const node = ctx.data.value?.nodes?.find((item) => item.id === nodeId)
    const estimate = node?.data?.estimatedWidth
    if (typeof estimate !== 'number') return false
    return Math.abs(width - estimate) > 4
  }

  function clearMindMapMeasureBatchTimers(): void {
    if (measureBatchSafetyTimer != null) {
      clearTimeout(measureBatchSafetyTimer)
      measureBatchSafetyTimer = null
    }
    if (measureBatchQuietTimer != null) {
      clearTimeout(measureBatchQuietTimer)
      measureBatchQuietTimer = null
    }
  }

  function clearMindMapMeasureBatchSafetyTimer(): void {
    if (measureBatchSafetyTimer != null) {
      clearTimeout(measureBatchSafetyTimer)
      measureBatchSafetyTimer = null
    }
  }

  function armMindMapMeasureBatchSafety(ms: number): void {
    clearMindMapMeasureBatchSafetyTimer()
    measureBatchSafetyTimer = setTimeout(() => {
      measureBatchSafetyTimer = null
      flushMindMapMeasureBatch('timeout')
    }, ms)
  }

  function setBulkLoading(active: boolean): void {
    ctx.mindMapBulkLoading.value = active
  }

  function isMeasureBatchActive(): boolean {
    return measureBatchReported != null && measureBatchExpected > 0
  }

  function flushMindMapMeasureBatch(reason: 'count0' | 'quiet' | 'timeout'): void {
    clearMindMapMeasureBatchTimers()
    if (!isMeasureBatchActive()) {
      setBulkLoading(false)
      return
    }
    const reported = measureBatchReported?.size ?? 0
    measureBatchExpected = 0
    measureBatchReported = null
    setBulkLoading(false)
    markMindMapLoadStage('measure:batch:flush', { reason, reported })
    if (ctx.type.value === 'mindmap' || ctx.type.value === 'mind_map') {
      ctx.scheduleMindMapRecalc()
      scheduleMindMapRelayoutWhenFontsLoad(() => ctx.scheduleMindMapRecalc())
    }
    scheduleMindMapLoadSettle(`batch:${reason}`)
  }

  function armMindMapMeasureBatch(count: number): void {
    clearMindMapMeasureBatchTimers()
    measureBatchExpected = Math.max(0, count)
    if (measureBatchExpected <= 0) {
      measureBatchReported = null
      setBulkLoading(false)
      return
    }
    measureBatchReported = new Set()
    setBulkLoading(true)
    markMindMapLoadStage('measure:batch:arm', { pending: measureBatchExpected })
    // Arm-only safety — replaced by progress safety on the first unique report.
    armMindMapMeasureBatchSafety(MEASURE_BATCH_ARM_SAFETY_MS)
  }

  function scheduleAfterMindMapMeasure(changed: boolean, nodeId?: string): void {
    if (ctx.type.value !== 'mindmap' && ctx.type.value !== 'mind_map') return

    if (isMeasureBatchActive() && measureBatchReported) {
      if (nodeId) {
        const wasNew = !measureBatchReported.has(nodeId)
        measureBatchReported.add(nodeId)
        markMindMapLoadFirstMeasure(nodeId)
        if (measureBatchReported.size >= measureBatchExpected) {
          flushMindMapMeasureBatch('count0')
          return
        }
        // Reused Vue Flow nodes often never re-measure; flush shortly after the
        // last unique report instead of waiting for a full unique set.
        if (wasNew) {
          // Reset progress safety on each unique id so a 750ms-from-first
          // timer cannot flush while unique reports are still streaming in.
          armMindMapMeasureBatchSafety(MEASURE_BATCH_PROGRESS_SAFETY_MS)
          if (measureBatchQuietTimer != null) {
            clearTimeout(measureBatchQuietTimer)
          }
          measureBatchQuietTimer = setTimeout(() => {
            measureBatchQuietTimer = null
            flushMindMapMeasureBatch('quiet')
          }, MEASURE_BATCH_QUIET_MS)
        }
      }
      return
    }

    if (!changed) return
    ctx.scheduleMindMapRecalc()
  }

  function setMindMapTopicWidth(width: number): void {
    const prev = ctx.mindMapTopicActualWidth.value
    if (prev != null && Math.abs(prev - width) < 1) {
      // Still count toward measure-batch even when estimate matches DOM.
      scheduleAfterMindMapMeasure(false, 'topic')
      return
    }
    ctx.mindMapTopicActualWidth.value = width
    scheduleAfterMindMapMeasure(true, 'topic')
  }

  function setMindMapNodeWidth(nodeId: string, width: number | null): void {
    let changed = false
    if (width === null) {
      if (nodeId in ctx.mindMapNodeWidths.value) {
        delete ctx.mindMapNodeWidths.value[nodeId]
        changed = true
      }
    } else {
      const prev = ctx.mindMapNodeWidths.value[nodeId]
      if (prev === undefined || Math.abs(prev - width) >= 1) {
        ctx.mindMapNodeWidths.value[nodeId] = width
        changed = true
      }
    }
    scheduleAfterMindMapMeasure(changed, nodeId)
  }

  function setMindMapNodeDimensions(
    nodeId: string,
    width: number | null | undefined,
    height: number | null | undefined
  ): void {
    let changed = false
    let heightDelta: number | null = null

    // null clears; undefined leaves the axis unchanged (e.g. height-only while editing).
    if (width === null) {
      if (nodeId in ctx.mindMapNodeWidths.value) {
        delete ctx.mindMapNodeWidths.value[nodeId]
        changed = true
      }
    } else if (width !== undefined && !isStaleNumberingWidth(nodeId, width)) {
      const prev = ctx.mindMapNodeWidths.value[nodeId]
      if (prev === undefined || Math.abs(prev - width) >= 1) {
        ctx.mindMapNodeWidths.value[nodeId] = width
        changed = true
      }
    }

    if (height === null) {
      if (nodeId in ctx.mindMapNodeHeights.value) {
        delete ctx.mindMapNodeHeights.value[nodeId]
        changed = true
      }
    } else if (height !== undefined) {
      const prev = ctx.mindMapNodeHeights.value[nodeId]
      if (prev === undefined || Math.abs(prev - height) >= 1) {
        if (typeof prev === 'number') {
          heightDelta = height - prev
        }
        ctx.mindMapNodeHeights.value[nodeId] = height
        changed = true
      }
    }

    if (
      heightDelta != null &&
      Math.abs(heightDelta) >= 0.5 &&
      ctx.mindMapPreserveIncomingY.value &&
      ctx.data.value?.nodes &&
      ctx.data.value.connections
    ) {
      // Sticky preserve skips full Y restack — push L1 roots below locally.
      ctx.data.value.nodes = applyMindMapL1HeightDeltaShift(
        ctx.data.value.nodes,
        ctx.data.value.connections,
        nodeId,
        heightDelta,
        ctx.mindMapNodeHeights.value
      )
    }

    scheduleAfterMindMapMeasure(changed, nodeId)
  }

  function setMindMapTopicMeasured(width: number, height: number): void {
    let changed = false

    const prevW = ctx.mindMapTopicActualWidth.value
    if (prevW === null || Math.abs(prevW - width) >= 1) {
      ctx.mindMapTopicActualWidth.value = width
      changed = true
    }

    const prevH = ctx.mindMapNodeHeights.value.topic
    if (prevH === undefined || Math.abs(prevH - height) >= 1) {
      ctx.mindMapNodeHeights.value.topic = height
      changed = true
    }

    // Always notify batch (unique-id settle); recalc only when values changed.
    scheduleAfterMindMapMeasure(changed, 'topic')
  }

  function clearMindMapNodeWidths(): void {
    measureBatchExpected = 0
    measureBatchReported = null
    clearMindMapMeasureBatchTimers()
    setBulkLoading(false)
    ctx.mindMapNodeWidths.value = {}
    ctx.mindMapNodeHeights.value = {}
  }

  return {
    armMindMapMeasureBatch,
    setMindMapTopicWidth,
    setMindMapTopicMeasured,
    setMindMapNodeWidth,
    setMindMapNodeDimensions,
    clearMindMapNodeWidths,
    beginMindMapNumberingLayoutHold,
  }
}

// ---------------------------------------------------------------------------
// Pure helper: recalculate X positions from measured widths
// ---------------------------------------------------------------------------

function parseLayoutSide(
  id: string,
  nodes: DiagramNode[],
  connections: Connection[]
): 'r' | 'l' | null {
  const side = mindMapNodeSide(id, { nodes, connections })
  return side ? mindMapSideToChar(side) : null
}

function positiveLayoutSize(value: unknown): number | undefined {
  return typeof value === 'number' && value > 0 ? value : undefined
}

/**
 * Horizontal box for rank placement.
 * The wrap estimate is the box the label paints. A DOM width from a different
 * measure (one-line canvas vs the wrapped cap) shifts the inner edge. Picture
 * nodes keep the larger frame written into `nodeWidths`.
 */
function getNodeWidth(
  node: DiagramNode,
  nodeWidths: Record<string, number>,
  imageNodeIds?: ReadonlySet<string>
): number {
  const measured = nodeWidths[node.id]
  const estimate = positiveLayoutSize(node.data?.estimatedWidth)
  if (imageNodeIds?.has(node.id)) {
    const box = Math.max(measured ?? 0, estimate ?? 0)
    return box > 0 ? box : DEFAULT_NODE_WIDTH
  }
  return estimate ?? measured ?? DEFAULT_NODE_WIDTH
}

/**
 * Vertical box for restack.
 * The wrap estimate and a DOM height can disagree when one path still has the
 * one-line size. Use the larger so a wrapped label is not stacked on a one-line
 * pitch, and a measured picture frame is not shrunk.
 * Never sync-measure text here — `correctYPositions` calls this many times per node.
 */
function getNodeHeight(
  nodeId: string,
  nodeMap: Map<string, DiagramNode>,
  nodeHeights: Record<string, number>,
  _diagramStyleId?: string | null
): number {
  const measured = nodeHeights[nodeId]
  const estimate = positiveLayoutSize(nodeMap.get(nodeId)?.data?.estimatedHeight)
  if (measured !== undefined && estimate !== undefined) return Math.max(measured, estimate)
  return measured ?? estimate ?? DEFAULT_NODE_HEIGHT
}

/**
 * Painted box height for connection anchors.
 * Connectors and the underline bar resolve the box the same way (DOM height,
 * then estimate). Anchoring on the larger restack height put a sole underline
 * child a few px off its parent mid and the flat stem drew as a slope.
 */
function getNodePaintHeight(
  nodeId: string,
  nodeMap: Map<string, DiagramNode>,
  nodeHeights: Record<string, number>
): number {
  return (
    nodeHeights[nodeId] ??
    positiveLayoutSize(nodeMap.get(nodeId)?.data?.estimatedHeight) ??
    DEFAULT_NODE_HEIGHT
  )
}

function getNodeAnchorY(
  nodeId: string,
  nodeTopY: number,
  nodeMap: Map<string, DiagramNode>,
  nodeHeights: Record<string, number>,
  diagramStyleId?: string | null
): number {
  const node = nodeMap.get(nodeId)
  const h = getNodePaintHeight(nodeId, nodeMap, nodeHeights)
  const shape = resolveMindMapNodeShape(
    { id: nodeId, type: node?.type ?? 'branch', style: node?.style },
    diagramStyleId
  )
  return mindMapConnectionAnchorY(nodeTopY, h, shape)
}

/** Top-left Y for a node whose connection anchor (underline / center) should sit at anchorY. */
function getNodeTopYForAnchor(
  nodeId: string,
  anchorY: number,
  nodeMap: Map<string, DiagramNode>,
  nodeHeights: Record<string, number>,
  diagramStyleId?: string | null
): number {
  const node = nodeMap.get(nodeId)
  const h = getNodePaintHeight(nodeId, nodeMap, nodeHeights)
  const shape = resolveMindMapNodeShape(
    { id: nodeId, type: node?.type ?? 'branch', style: node?.style },
    diagramStyleId
  )
  return mindMapNodeTopYForAnchorY(anchorY, h, shape)
}

function isUnderlineMindMapNode(
  nodeId: string,
  nodeMap: Map<string, DiagramNode>,
  diagramStyleId?: string | null
): boolean {
  const node = nodeMap.get(nodeId)
  if (!node) return false
  return (
    resolveMindMapNodeShape(
      { id: nodeId, type: node.type ?? 'branch', style: node.style },
      diagramStyleId
    ) === 'underline'
  )
}

export interface MindMapColumnResult {
  nodes: DiagramNode[]
  gaps: { left: number; right: number }
}

/** Options for v2 column layout passes. */
export interface MindMapV2LayoutOptions {
  /**
   * Keep every node's incoming Y and only recompute X.
   * Used after incremental L1 Enter so the first paint is already final.
   */
  preserveIncomingY?: boolean
  /** Nodes that show a picture. Layout reserves the thumbnail frame for them. */
  imageNodeIds?: ReadonlySet<string>
}

/**
 * Recalculate mind-map node positions using subtree-relative X and balanced Y.
 *
 * X: Each node is placed one rankSeparation beyond its parent (not a global depth column).
 *    Branch width is the wrap estimate, not a DOM width from a different measure.
 * Y: The larger of the wrap estimate and the DOM height re-stacks siblings.
 */
/** V2 mind map column layout (underline anchors, sequential side stacking). */
export function recalculateMindMapV2ColumnPositions(
  nodes: DiagramNode[],
  topicWidth: number | null,
  nodeWidths: Record<string, number>,
  nodeHeights: Record<string, number> = {},
  connections: Connection[] = [],
  collapsedNodeIds: ReadonlySet<string> = new Set<string>(),
  diagramStyleId?: string | null,
  options?: MindMapV2LayoutOptions
): MindMapColumnResult {
  const sized = expandMindMapLayoutSizesForImages(
    nodes,
    nodeWidths,
    nodeHeights,
    options?.imageNodeIds
  )
  nodeWidths = sized.nodeWidths
  nodeHeights = sized.nodeHeights

  const topicNode = nodes.find((n) => n.id === 'topic')
  if (!topicNode?.position) return { nodes, gaps: { left: 0, right: 0 } }

  if (isMindMapConnectorVerboseDebugEnabled()) {
    logMindMapProcess('layout:recalc:start', {
      canvasMode: 'v2',
      nodeCount: nodes.length,
      connectionCount: connections.length,
      collapsedCount: collapsedNodeIds.size,
    })
  }

  const storedEstimate =
    (topicNode.data?.estimatedWidth as number | undefined) ?? DEFAULT_NODE_WIDTH
  const effectiveTopicWidth = mindMapTopicWidthWithImage(
    resolveMindMapTopicLayoutWidth(topicWidth, storedEstimate),
    Boolean(options?.imageNodeIds?.has('topic'))
  )
  const gap = DEFAULT_MINDMAP_RANK_SEPARATION

  const centerX = topicNode.position.x + effectiveTopicWidth / 2
  const topicRightEdge = centerX + effectiveTopicWidth / 2
  const topicLeftEdge = centerX - effectiveTopicWidth / 2

  const childrenMap = buildMindMapTreeChildrenMap(connections)

  const nodeMap = new Map<string, DiagramNode>()
  for (const n of nodes) nodeMap.set(n.id, n)

  // Left L1 share one outer column (max width on that side). Per-node width made
  // shorter labels jump toward the topic after edit-end measure / canvas click.
  let leftL1ColumnWidth = 0
  for (const rootId of childrenMap.get('topic') ?? []) {
    if (mindMapNodeSide(rootId, { nodes, connections }) !== 'left') continue
    const root = nodeMap.get(rootId)
    if (!root) continue
    leftL1ColumnWidth = Math.max(
      leftL1ColumnWidth,
      getNodeWidth(root, nodeWidths, options?.imageNodeIds)
    )
  }

  const newX = new Map<string, number>()

  function assignSubtreeX(nodeId: string, parentId: string, side: 'r' | 'l'): void {
    const node = nodeMap.get(nodeId)
    if (!node) return
    const w = getNodeWidth(node, nodeWidths, options?.imageNodeIds)

    let x: number
    if (parentId === 'topic') {
      if (side === 'r') {
        // Right L1: shared inner (left) edge — width does not move X.
        x = topicRightEdge + gap
      } else {
        const colW = leftL1ColumnWidth > 0 ? leftL1ColumnWidth : w
        x = topicLeftEdge - gap - colW
      }
    } else {
      const parent = nodeMap.get(parentId)
      if (!parent?.position) return
      const parentW = getNodeWidth(parent, nodeWidths, options?.imageNodeIds)
      const parentX = newX.get(parentId) ?? parent.position.x
      x = side === 'r' ? parentX + parentW + gap : parentX - gap - w
    }
    newX.set(nodeId, x)

    if (collapsedNodeIds.has(nodeId)) return
    for (const childId of childrenMap.get(nodeId) ?? []) {
      assignSubtreeX(childId, nodeId, side)
    }
  }

  for (const rootId of childrenMap.get('topic') ?? []) {
    const side = parseLayoutSide(rootId, nodes, connections)
    if (!side) continue
    assignSubtreeX(rootId, 'topic', side)
  }

  const topicKids = childrenMap.get('topic') ?? []
  const rightGap = topicKids.some((id) => mindMapNodeSide(id, { nodes, connections }) === 'right')
    ? gap
    : 0
  const leftGap = topicKids.some((id) => mindMapNodeSide(id, { nodes, connections }) === 'left')
    ? gap
    : 0

  let correctedNodes = nodes.map((node) => {
    if (!node.position) return node

    if (node.id === 'topic') {
      const newX = centerX - effectiveTopicWidth / 2
      if (Math.abs(node.position.x - newX) < 0.5) return node
      return { ...node, position: { ...node.position, x: newX } }
    }

    const correctedX = newX.get(node.id)
    if (correctedX == null) return node
    if (Math.abs(node.position.x - correctedX) < 0.5) return node
    return { ...node, position: { ...node.position, x: correctedX } }
  })

  // --- Y-position correction using actual measured heights ---
  // Skip full restack when the caller already placed Y (incremental L1 Enter):
  // restacking L1s was the "weird then fixes itself" flash. Still rigid-center
  // each parent↔children group and each side pack on the topic.
  if (connections.length > 0 && !options?.preserveIncomingY) {
    correctedNodes = correctYPositions(
      correctedNodes,
      nodeHeights,
      connections,
      collapsedNodeIds,
      diagramStyleId
    )
  } else if (connections.length > 0 && options?.preserveIncomingY) {
    correctedNodes = settleMindMapPreserveYLayout(
      correctedNodes,
      connections,
      nodeHeights,
      collapsedNodeIds,
      diagramStyleId
    )
  }

  if (isMindMapConnectorVerboseDebugEnabled()) {
    logMindMapProcess('layout:recalc:done', {
      canvasMode: 'v2',
      movedYCount: correctedNodes.filter((node) => {
        const prev = nodes.find((item) => item.id === node.id)
        return (
          prev?.position?.y != null &&
          node.position?.y != null &&
          Math.abs(node.position.y - prev.position.y) >= 0.5
        )
      }).length,
    })
  }

  return { nodes: correctedNodes, gaps: { left: leftGap, right: rightGap } }
}

// ---------------------------------------------------------------------------
// Y-position correction: re-stack siblings using DOM-measured heights
// ---------------------------------------------------------------------------

function correctYPositions(
  nodes: DiagramNode[],
  nodeHeights: Record<string, number>,
  connections: Connection[],
  collapsedNodeIds: ReadonlySet<string> = new Set<string>(),
  diagramStyleId?: string | null
): DiagramNode[] {
  const nodeMap = new Map<string, DiagramNode>()
  for (const n of nodes) nodeMap.set(n.id, n)

  const childrenMap = buildMindMapTreeChildrenMap(connections)
  const topicChildren = childrenMap.get('topic') ?? []
  if (topicChildren.length === 0) return nodes

  // First-level branches by side — connection list order is sibling SoT
  const rightRoots: string[] = []
  const leftRoots: string[] = []
  for (const cid of topicChildren) {
    const side = parseLayoutSide(cid, nodes, connections)
    if (!side) continue
    if (side === 'r') rightRoots.push(cid)
    else leftRoots.push(cid)
  }

  const newY = new Map<string, number>()

  interface SubtreeExtent {
    span: number
    topShape: NodeShape
    bottomShape: NodeShape
  }
  /** One extent per node per restack — each is a scratch placement of the subtree. */
  const subtreeExtentCache = new Map<string, SubtreeExtent>()

  function shapeOf(nodeId: string): NodeShape {
    const node = nodeMap.get(nodeId)
    return resolveMindMapNodeShape(
      { id: nodeId, type: node?.type ?? 'branch', style: node?.style },
      diagramStyleId
    )
  }

  function siblingGapBetween(upperId: string, lowerId: string): number {
    return mindMapAdaptiveSiblingGap(
      subtreeExtent(upperId).bottomShape,
      subtreeExtent(lowerId).topShape
    )
  }

  function branchGapBetween(upperId: string, lowerId: string): number {
    return mindMapAdaptiveBranchGap(
      subtreeExtent(upperId).bottomShape,
      subtreeExtent(lowerId).topShape
    )
  }

  function sumSiblingGaps(kids: string[]): number {
    let total = 0
    for (let i = 0; i < kids.length - 1; i++) {
      const upper = kids[i]
      const lower = kids[i + 1]
      if (upper == null || lower == null) continue
      total += siblingGapBetween(upper, lower)
    }
    return total
  }

  function computeSubtreeSpan(nodeId: string): number {
    return subtreeExtent(nodeId).span
  }

  /**
   * Vertical extent the subtree really occupies once placed, and the shapes on
   * its top and bottom edges. Anchor alignment (sole underline child,
   * parent-taller fans) can push nodes past the parent box, and the edge node
   * is not always the first/last leaf. Either mismatch with
   * resolveMindMapSiblingSubtreeOverlaps made it shove siblings apart after
   * the pack, leaving their parent off-centre. Edge picking (painted height,
   * tie goes to the later node) follows that pass.
   */
  function subtreeExtent(nodeId: string): SubtreeExtent {
    const cached = subtreeExtentCache.get(nodeId)
    if (cached !== undefined) return cached
    const scratch = new Map<string, number>()
    const span = placeSubtree(nodeId, 0, scratch)
    let topId = nodeId
    let topY = scratch.get(nodeId) ?? 0
    let bottomId = nodeId
    let bottomY = topY + getNodePaintHeight(nodeId, nodeMap, nodeHeights)
    for (const id of visibleSubtreeIds(nodeId)) {
      if (id === nodeId) continue
      const y = scratch.get(id)
      if (y == null) continue
      if (y <= topY + 0.01) {
        topY = y
        topId = id
      }
      const bottom = y + getNodePaintHeight(id, nodeMap, nodeHeights)
      if (bottom >= bottomY - 0.01) {
        bottomY = bottom
        bottomId = id
      }
    }
    const extent = { span, topShape: shapeOf(topId), bottomShape: shapeOf(bottomId) }
    subtreeExtentCache.set(nodeId, extent)
    return extent
  }

  function visibleSubtreeIds(rootId: string): string[] {
    const ids: string[] = []
    const stack = [rootId]
    while (stack.length > 0) {
      const id = stack.pop()
      if (id == null) continue
      ids.push(id)
      if (collapsedNodeIds.has(id)) continue
      for (const kid of childrenMap.get(id) ?? []) stack.push(kid)
    }
    return ids
  }

  function shiftSubtree(out: Map<string, number>, rootId: string, delta: number): void {
    if (delta === 0) return
    for (const id of visibleSubtreeIds(rootId)) {
      const y = out.get(id)
      if (y != null) out.set(id, y + delta)
    }
  }

  /** Place the subtree so its top edge sits exactly at startY; returns its bottom edge. */
  function placeSubtree(nodeId: string, startY: number, out: Map<string, number>): number {
    layoutSubtreeAt(nodeId, startY, out)
    let top = Infinity
    let bottom = -Infinity
    for (const id of visibleSubtreeIds(nodeId)) {
      const y = out.get(id)
      if (y == null) continue
      top = Math.min(top, y)
      bottom = Math.max(bottom, y + getNodeHeight(id, nodeMap, nodeHeights, diagramStyleId))
    }
    if (!Number.isFinite(top)) return startY
    shiftSubtree(out, nodeId, startY - top)
    return bottom + (startY - top)
  }

  function layoutSubtreeAt(nodeId: string, startY: number, out: Map<string, number>): void {
    const h = getNodeHeight(nodeId, nodeMap, nodeHeights, diagramStyleId)
    const kids = childrenMap.get(nodeId)

    if (!kids || kids.length === 0 || collapsedNodeIds.has(nodeId)) {
      out.set(nodeId, startY)
      return
    }

    const childSpans = kids.map((kid) => computeSubtreeSpan(kid))
    const childrenTotalSpan = childSpans.reduce((a, b) => a + b, 0) + sumSiblingGaps(kids)

    // Sole underline child: align its connection anchor to the parent's so the
    // stem is flat horizontal (underline continues from parent mid; text sits above).
    // Leaves and chains (L1→L2→L3) — box-mid centering left the underline below the
    // parent mid and drew a diagonal (common on right-side single-child chains).
    const soleChildId = kids.length === 1 ? (kids[0] ?? null) : null
    if (
      soleChildId &&
      !collapsedNodeIds.has(nodeId) &&
      isUnderlineMindMapNode(soleChildId, nodeMap, diagramStyleId)
    ) {
      out.set(nodeId, startY)
      const parentAnchorY = getNodeAnchorY(nodeId, startY, nodeMap, nodeHeights, diagramStyleId)
      const provisionalTop = getNodeTopYForAnchor(
        soleChildId,
        parentAnchorY,
        nodeMap,
        nodeHeights,
        diagramStyleId
      )

      // Layout grandchildren, then rigid-shift so the direct child's anchor still
      // matches the parent (fan stays relative; stem stays flat).
      placeSubtree(soleChildId, provisionalTop, out)
      const laidOutTop = out.get(soleChildId) ?? provisionalTop
      const laidOutAnchor = getNodeAnchorY(
        soleChildId,
        laidOutTop,
        nodeMap,
        nodeHeights,
        diagramStyleId
      )
      shiftSubtree(out, soleChildId, parentAnchorY - laidOutAnchor)
      return
    }

    let y = startY
    for (let i = 0; i < kids.length; i++) {
      if (i > 0) {
        const prev = kids[i - 1]
        const cur = kids[i]
        if (prev != null && cur != null) y += siblingGapBetween(prev, cur)
      }
      y = placeSubtree(kids[i], y, out)
    }
    const firstKid = kids[0]
    const lastKid = kids[kids.length - 1]
    const firstAnchorY = getNodeAnchorY(
      firstKid,
      out.get(firstKid) ?? startY,
      nodeMap,
      nodeHeights,
      diagramStyleId
    )
    const lastAnchorY = getNodeAnchorY(
      lastKid,
      out.get(lastKid) ?? startY,
      nodeMap,
      nodeHeights,
      diagramStyleId
    )
    const anchorCenter = (firstAnchorY + lastAnchorY) / 2

    if (childrenTotalSpan >= h) {
      out.set(
        nodeId,
        getNodeTopYForAnchor(nodeId, anchorCenter, nodeMap, nodeHeights, diagramStyleId)
      )
      return
    }

    // Parent taller than the fan: rigid-shift the kids so the first/last
    // connection-anchor midpoint matches the parent anchor
    // (box-span mid left underline L2 below the stem).
    out.set(nodeId, startY)
    const parentAnchorY = getNodeAnchorY(nodeId, startY, nodeMap, nodeHeights, diagramStyleId)
    for (const kidId of kids) {
      shiftSubtree(out, kidId, parentAnchorY - anchorCenter)
    }
  }

  function assignSubtreeY(nodeId: string, startY: number): number {
    return placeSubtree(nodeId, startY, newY)
  }

  function shiftSubtreeInNewY(rootId: string, delta: number): void {
    if (Math.abs(delta) < 0.5) return
    shiftSubtree(newY, rootId, delta)
  }

  function stackBranches(roots: string[], topicCenterY: number): void {
    if (roots.length === 0) return

    // Always full-pack with adaptive pairwise gaps. Do NOT pin L1 tops here —
    // that froze library/style-switch spacing (underline looked like boxes).
    // L1 Enter is protected by preserveIncomingY, which skips correctYPositions.
    const spans = roots.map((r) => computeSubtreeSpan(r))
    const branchGaps: number[] = []
    for (let i = 0; i < roots.length - 1; i++) {
      const upper = roots[i]
      const lower = roots[i + 1]
      if (upper == null || lower == null) continue
      branchGaps.push(branchGapBetween(upper, lower))
    }
    const startYs = computeSymmetricRootStartYs(spans, topicCenterY, branchGaps)

    for (let i = 0; i < roots.length; i++) {
      assignSubtreeY(roots[i], startYs[i] ?? topicCenterY)
    }
  }

  const topicTopY = nodeMap.get('topic')?.position?.y ?? 0
  const topicCenterY = getNodeAnchorY('topic', topicTopY, nodeMap, nodeHeights, diagramStyleId)

  stackBranches(rightRoots, topicCenterY)
  stackBranches(leftRoots, topicCenterY)

  // Keep topic where it is; each side pack is centered on it below (or already
  // is, when stackBranches used topic-symmetric start Ys).
  newY.set('topic', topicTopY)

  function alignSingleSideRootToTopic(roots: string[]): void {
    if (roots.length !== 1) return
    const rootId = roots[0]
    if (!rootId) return
    const topicAnchorY = getNodeAnchorY('topic', topicTopY, nodeMap, nodeHeights, diagramStyleId)
    const nextTop = getNodeTopYForAnchor(rootId, topicAnchorY, nodeMap, nodeHeights, diagramStyleId)
    const prevTop = newY.get(rootId) ?? nodeMap.get(rootId)?.position?.y
    if (prevTop == null) {
      newY.set(rootId, nextTop)
      return
    }
    if (!newY.has(rootId)) newY.set(rootId, prevTop)
    // Move the whole side-root fan together — root-only snaps left children behind
    // and the trailing side-pack pass then froze that skew.
    shiftSubtreeInNewY(rootId, nextTop - prevTop)
  }

  alignSingleSideRootToTopic(rightRoots)
  alignSingleSideRootToTopic(leftRoots)

  if (newY.size === 0) return nodes

  if (isMindMapConnectorVerboseDebugEnabled()) {
    logMindMapProcess('layout:y-correct:start', {
      canvasMode: 'v2',
      nodeCount: nodes.length,
      assignedCount: newY.size,
    })
  }

  const yCorrected = nodes.map((node) => {
    const correctedY = newY.get(node.id)
    if (correctedY == null || !node.position) return node
    if (Math.abs(node.position.y - correctedY) < 0.5) return node
    const prevY = node.position.y
    const shape = resolveMindMapNodeShape(
      { id: node.id, type: node.type ?? 'branch', style: node.style },
      diagramStyleId
    )
    const h = getNodeHeight(node.id, nodeMap, nodeHeights, diagramStyleId)
    if (isMindMapConnectorVerboseDebugEnabled()) {
      logMindMapProcess('layout:y-correct:result', {
        nodeId: node.id,
        shape,
        prevY,
        nextY: correctedY,
        deltaY: correctedY - prevY,
        layoutHeight: h,
        layoutAnchorY: mindMapConnectionAnchorY(
          correctedY,
          getNodePaintHeight(node.id, nodeMap, nodeHeights),
          shape
        ),
      })
    }
    return { ...node, position: { ...node.position, y: correctedY } }
  })

  // Pinned-L1 reflow can leave adjacent fans overlapping when measured heights
  // outgrow the packing (导图样式 underline → rectangle/oval). Push packs
  // apart before centering the side on the topic.
  const separated = resolveMindMapSiblingSubtreeOverlaps(
    yCorrected,
    connections,
    nodeHeights,
    collapsedNodeIds,
    diagramStyleId
  )

  // Multi-root packs: rigid-slide each side onto the topic. Sole roots already
  // match the topic connection anchor (and their fans moved with them).
  return centerMindMapSidePacksOnTopic(separated, connections, nodeHeights, diagramStyleId)
}
