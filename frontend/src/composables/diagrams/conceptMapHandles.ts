/**
 * conceptMapHandles - Smart handle selection for concept map edges
 * Chooses the most adjacent handles based on relative node positions
 * so connection lines stay clean when users drag nodes around
 */
import { DEFAULT_NODE_HEIGHT, DEFAULT_NODE_WIDTH } from '@/composables/diagrams/layoutConfig'
import type { Connection, DiagramNode, MindGraphEdge } from '@/types'

type Position = 'top' | 'bottom' | 'left' | 'right'

interface HandleResult {
  sourcePosition: Position
  targetPosition: Position
  sourceHandle: string
  targetHandle: string
}

const TOPIC_NODE_WIDTH = 120
const TOPIC_NODE_HEIGHT = 50
const LINKING_PHRASE_WIDTH = 80
const LINKING_PHRASE_HEIGHT = 28

export type NodeDimensionsMap = Record<string, { width: number; height: number }>

interface NodeBox {
  x: number
  y: number
  width: number
  height: number
}

function getNodeBox(node: DiagramNode, nodeDimensions?: NodeDimensionsMap): NodeBox {
  const measured = nodeDimensions?.[node.id]
  const isTopic = node.type === 'topic' || node.type === 'center'
  const isLinkingPhrase = node.type === 'linking_phrase'
  const fallbackW = isLinkingPhrase
    ? LINKING_PHRASE_WIDTH
    : isTopic
      ? TOPIC_NODE_WIDTH
      : DEFAULT_NODE_WIDTH
  const fallbackH = isLinkingPhrase
    ? LINKING_PHRASE_HEIGHT
    : isTopic
      ? TOPIC_NODE_HEIGHT
      : DEFAULT_NODE_HEIGHT
  const estW = typeof node.data?.estimatedWidth === 'number' ? node.data.estimatedWidth : undefined
  const estH =
    typeof node.data?.estimatedHeight === 'number' ? node.data.estimatedHeight : undefined
  const width = measured?.width ?? node.style?.width ?? estW ?? fallbackW
  const height = measured?.height ?? node.style?.height ?? estH ?? fallbackH
  const x = node.position?.x ?? 0
  const y = node.position?.y ?? 0
  return { x, y, width, height }
}

function getNodeCenter(
  node: DiagramNode,
  nodeDimensions?: NodeDimensionsMap
): { x: number; y: number } {
  const box = getNodeBox(node, nodeDimensions)
  return { x: box.x + box.width / 2, y: box.y + box.height / 2 }
}

/** Get center of a concept map node for arrowhead computation. */
export function getConceptMapNodeCenter(
  node: DiagramNode,
  nodeDimensions?: NodeDimensionsMap
): { x: number; y: number } {
  return getNodeCenter(node, nodeDimensions)
}

interface SideAnchor {
  side: Position
  x: number
  y: number
  nx: number
  ny: number
}

function getSideMidpoints(box: NodeBox): SideAnchor[] {
  const cx = box.x + box.width / 2
  const cy = box.y + box.height / 2
  return [
    { side: 'top', x: cx, y: box.y, nx: 0, ny: -1 },
    { side: 'bottom', x: cx, y: box.y + box.height, nx: 0, ny: 1 },
    { side: 'left', x: box.x, y: cy, nx: -1, ny: 0 },
    { side: 'right', x: box.x + box.width, y: cy, nx: 1, ny: 0 },
  ]
}

const MIN_OUTWARD_COS = 0.35
const VERTICAL_LAYER_GAP_PX = 10
const MIN_VERTICAL_LAYER_SLOPE = 0.08
const SAME_SIDE_CLEARANCE_PX = 8

function isLinkingPhraseNode(node: DiagramNode): boolean {
  return node.type === 'linking_phrase' || node.data?.novakRole === 'linking_phrase'
}

/**
 * When a linking_phrase sits below (V-dip) or above (^-arch) all of its connected
 * concept nodes — or acts as a staggered horizontal bridge like Novak Figure 1's
 * "begins with" / "needed to see" — attach its connecting lines to the phrase's
 * LEFT and RIGHT sides so the linking text sits cleanly in the middle of the line
 * instead of pinching both lines onto its top or bottom midpoint.
 */
function resolveTurnLinkingPhraseHandles(
  nodes: DiagramNode[],
  connections: readonly Connection[] | undefined,
  sourceNode: DiagramNode,
  targetNode: DiagramNode,
  sourceBox: NodeBox,
  targetBox: NodeBox,
  nodeDimensions?: NodeDimensionsMap
): HandleResult | null {
  if (!connections?.length) return null
  const srcIsPhrase = isLinkingPhraseNode(sourceNode)
  const tgtIsPhrase = isLinkingPhraseNode(targetNode)
  if (srcIsPhrase === tgtIsPhrase) return null

  const phraseNode = srcIsPhrase ? sourceNode : targetNode
  const conceptNode = srcIsPhrase ? targetNode : sourceNode
  const phraseBox = srcIsPhrase ? sourceBox : targetBox
  const conceptBox = srcIsPhrase ? targetBox : sourceBox

  const neighborIds = new Set<string>()
  for (const conn of connections) {
    if (conn.source === phraseNode.id && conn.target !== phraseNode.id) {
      neighborIds.add(conn.target)
    } else if (conn.target === phraseNode.id && conn.source !== phraseNode.id) {
      neighborIds.add(conn.source)
    }
  }
  if (neighborIds.size < 2) return null

  const neighborBoxes: Array<{ id: string; box: NodeBox }> = []
  for (const id of neighborIds) {
    const node = nodes.find((n) => n.id === id)
    if (!node || isLinkingPhraseNode(node)) continue
    neighborBoxes.push({ id, box: getNodeBox(node, nodeDimensions) })
  }
  if (neighborBoxes.length < 2) return null

  const pTop = phraseBox.y
  const pBottom = phraseBox.y + phraseBox.height
  const pCx = phraseBox.x + phraseBox.width / 2
  const conceptCx = conceptBox.x + conceptBox.width / 2

  const allAbove = neighborBoxes.every(
    (n) => n.box.y + n.box.height <= pTop + SAME_SIDE_CLEARANCE_PX
  )
  const allBelow = neighborBoxes.every((n) => n.box.y >= pBottom - SAME_SIDE_CLEARANCE_PX)

  const pickPhraseHorizontalSide = (): 'left' | 'right' => {
    if (Math.abs(conceptCx - pCx) > 1) {
      return conceptCx < pCx ? 'left' : 'right'
    }
    const others = neighborBoxes.filter((n) => n.id !== conceptNode.id)
    const otherMeanCx =
      others.reduce((acc, n) => acc + n.box.x + n.box.width / 2, 0) / Math.max(1, others.length)
    return otherMeanCx >= pCx ? 'left' : 'right'
  }

  if (allAbove || allBelow) {
    const conceptSide: Position = allAbove ? 'bottom' : 'top'
    const phraseSide: Position = pickPhraseHorizontalSide()
    const sourcePosition = srcIsPhrase ? phraseSide : conceptSide
    const targetPosition = srcIsPhrase ? conceptSide : phraseSide
    return {
      sourcePosition,
      targetPosition,
      sourceHandle: `source-${sourcePosition}`,
      targetHandle: `target-${targetPosition}`,
    }
  }

  // Staggered horizontal bridge (e.g. one concept beside the phrase on the same row,
  // the other concept slightly above/below on the opposite horizontal side).
  if (neighborBoxes.length === 2) {
    const other = neighborBoxes.find((n) => n.id !== conceptNode.id)
    if (other) {
      const otherSameRow =
        other.box.y + other.box.height > pTop + SAME_SIDE_CLEARANCE_PX &&
        other.box.y < pBottom - SAME_SIDE_CLEARANCE_PX
      const conceptAbove = conceptBox.y + conceptBox.height <= pTop + SAME_SIDE_CLEARANCE_PX
      const conceptBelow = conceptBox.y >= pBottom - SAME_SIDE_CLEARANCE_PX
      const otherCx = other.box.x + other.box.width / 2
      const oppositeSides = (conceptCx - pCx) * (otherCx - pCx) < 0
      if (otherSameRow && oppositeSides && (conceptAbove || conceptBelow)) {
        const conceptSide: Position = conceptAbove ? 'bottom' : 'top'
        const phraseSide: Position = conceptCx < pCx ? 'left' : 'right'
        const sourcePosition = srcIsPhrase ? phraseSide : conceptSide
        const targetPosition = srcIsPhrase ? conceptSide : phraseSide
        return {
          sourcePosition,
          targetPosition,
          sourceHandle: `source-${sourcePosition}`,
          targetHandle: `target-${targetPosition}`,
        }
      }
    }
  }

  return null
}

/**
 * Compute optimal handle positions for an edge:
 * 1. Same-level V-dip / arch / staggered linking phrases attach lines to their
 *    LEFT and RIGHT sides so the phrase text sits cleanly in the middle of the polyline.
 * 2. When two nodes occupy distinct upper/lower hierarchical layers (clear vertical
 *    separation without extreme near-horizontal span), connect the upper node's
 *    bottom midpoint to the lower node's top midpoint (`bottom ↔ top`).
 * 3. Otherwise (same-row / horizontally adjacent nodes, or when dragged side-by-side),
 *    pick the closest outward-facing pair of side midpoints so lines never pierce boxes.
 */
export function computeOptimalConnectionHandles(
  nodes: DiagramNode[],
  sourceId: string,
  targetId: string,
  nodeDimensions?: NodeDimensionsMap,
  connections?: readonly Connection[]
): HandleResult | null {
  const sourceNode = nodes.find((n) => n.id === sourceId)
  const targetNode = nodes.find((n) => n.id === targetId)
  if (!sourceNode || !targetNode) return null

  const sourceBox = getNodeBox(sourceNode, nodeDimensions)
  const targetBox = getNodeBox(targetNode, nodeDimensions)

  const turnHandles = resolveTurnLinkingPhraseHandles(
    nodes,
    connections,
    sourceNode,
    targetNode,
    sourceBox,
    targetBox,
    nodeDimensions
  )
  if (turnHandles) return turnHandles

  const dxCenter = Math.abs(targetBox.x + targetBox.width / 2 - (sourceBox.x + sourceBox.width / 2))
  const downGap = targetBox.y - (sourceBox.y + sourceBox.height)
  if (
    downGap >= VERTICAL_LAYER_GAP_PX &&
    (dxCenter <= 1 || downGap / dxCenter >= MIN_VERTICAL_LAYER_SLOPE)
  ) {
    return {
      sourcePosition: 'bottom',
      targetPosition: 'top',
      sourceHandle: 'source-bottom',
      targetHandle: 'target-top',
    }
  }

  const upGap = sourceBox.y - (targetBox.y + targetBox.height)
  if (
    upGap >= VERTICAL_LAYER_GAP_PX &&
    (dxCenter <= 1 || upGap / dxCenter >= MIN_VERTICAL_LAYER_SLOPE)
  ) {
    return {
      sourcePosition: 'top',
      targetPosition: 'bottom',
      sourceHandle: 'source-top',
      targetHandle: 'target-bottom',
    }
  }

  const sourceAnchors = getSideMidpoints(sourceBox)
  const targetAnchors = getSideMidpoints(targetBox)

  let bestClean: { source: Position; target: Position; dist: number } | null = null
  let bestOutward: { source: Position; target: Position; dist: number } | null = null
  let bestAny: { source: Position; target: Position; dist: number } | null = null

  for (const src of sourceAnchors) {
    for (const tgt of targetAnchors) {
      const dx = tgt.x - src.x
      const dy = tgt.y - src.y
      const dist = Math.hypot(dx, dy)

      if (!bestAny || dist < bestAny.dist) {
        bestAny = { source: src.side, target: tgt.side, dist }
      }

      const cosS = dist > 1e-4 ? (dx * src.nx + dy * src.ny) / dist : 1
      const cosT = dist > 1e-4 ? (-dx * tgt.nx - dy * tgt.ny) / dist : 1

      if (cosS >= MIN_OUTWARD_COS && cosT >= MIN_OUTWARD_COS) {
        if (!bestClean || dist < bestClean.dist) {
          bestClean = { source: src.side, target: tgt.side, dist }
        }
      }
      if (cosS >= 0 && cosT >= 0) {
        if (!bestOutward || dist < bestOutward.dist) {
          bestOutward = { source: src.side, target: tgt.side, dist }
        }
      }
    }
  }

  const chosen = bestClean ?? bestOutward ?? bestAny
  if (!chosen) return null

  return {
    sourcePosition: chosen.source,
    targetPosition: chosen.target,
    sourceHandle: `source-${chosen.source}`,
    targetHandle: `target-${chosen.target}`,
  }
}

/**
 * Augment a connection with dynamic closest-side midpoint handles for concept_map.
 * Always recomputes from live node positions so lines follow node drags cleanly.
 */
export function augmentConnectionWithOptimalHandles(
  conn: Connection,
  nodes: DiagramNode[],
  nodeDimensions?: NodeDimensionsMap,
  connections?: readonly Connection[]
): Connection {
  const handles = computeOptimalConnectionHandles(
    nodes,
    conn.source,
    conn.target,
    nodeDimensions,
    connections
  )
  if (!handles) return conn

  return {
    ...conn,
    sourcePosition: handles.sourcePosition,
    targetPosition: handles.targetPosition,
    sourceHandle: handles.sourceHandle,
    targetHandle: handles.targetHandle,
  }
}

/**
 * CmapTools-style default arrowhead: arrow on target when link goes upward or same Y,
 * no arrow when link goes downward or parallel (target below source).
 * Returns 'target' for arrow on new node side, 'none' otherwise.
 */
export function computeDefaultArrowheadForConceptMap(
  sourceCenter: { x: number; y: number },
  targetCenter: { x: number; y: number }
): 'target' | 'none' {
  return targetCenter.y <= sourceCenter.y ? 'target' : 'none'
}

function edgeHasTargetArrow(edge: MindGraphEdge): boolean {
  const dir = edge.data?.arrowheadDirection
  return dir === 'target' || dir === 'both'
}

function edgeHasSourceArrow(edge: MindGraphEdge): boolean {
  const dir = edge.data?.arrowheadDirection
  return dir === 'source' || dir === 'both'
}

type Side = 'left' | 'right' | 'top' | 'bottom'

function extractSide(handle: string): Side {
  if (handle.includes('left')) return 'left'
  if (handle.includes('right')) return 'right'
  if (handle.includes('top')) return 'top'
  return 'bottom'
}

function hasSplitHandleSuffix(handle: string | null | undefined): boolean {
  if (!handle) return false
  return /-[2345]$/.test(handle)
}

function edgeOppositeCoord(
  edge: MindGraphEdge,
  oppositeField: 'source' | 'target',
  nodes: DiagramNode[],
  side: Side,
  nodeDimensions?: NodeDimensionsMap
): number {
  const nodeId = oppositeField === 'source' ? edge.source : edge.target
  const node = nodes.find((n) => n.id === nodeId)
  if (!node) return 0
  const center = getNodeCenter(node, nodeDimensions)
  return side === 'left' || side === 'right' ? center.y : center.x
}

function splitSlotSuffixesForCount(count: number): readonly string[] {
  if (count === 2) return ['-2', '-3']
  if (count === 3) return ['-2', '', '-3']
  if (count === 4) return ['-4', '-2', '-3', '-5']
  return ['-4', '-2', '', '-3', '-5']
}

/**
 * Separate edges that share the same handle whenever arrows are present so every
 * arrowhead renders completely side-by-side without overlapping or hiding.
 *
 * Edges are ordered by their opposite endpoint coordinate (X for top/bottom, Y for
 * left/right) before assigning offset slots so converging rays never cross.
 */
export function splitMixedArrowHandleGroups(
  edges: MindGraphEdge[],
  nodes: DiagramNode[],
  nodeDimensions?: NodeDimensionsMap
): void {
  splitByTargetHandle(edges, nodes, nodeDimensions)
  splitBySourceHandle(edges, nodes, nodeDimensions)
}

function splitByTargetHandle(
  edges: MindGraphEdge[],
  nodes: DiagramNode[],
  nodeDimensions?: NodeDimensionsMap
): void {
  const groups = new Map<string, MindGraphEdge[]>()
  for (const edge of edges) {
    const key = `${edge.target}:${edge.targetHandle ?? ''}`
    if (!groups.has(key)) groups.set(key, [])
    const targetGroup = groups.get(key)
    if (targetGroup) {
      targetGroup.push(edge)
    }
  }

  for (const group of groups.values()) {
    if (group.length <= 1) continue
    if (!group.some(edgeHasTargetArrow)) continue
    if (group.some((e) => hasSplitHandleSuffix(e.targetHandle))) continue

    const side = extractSide(group[0].targetHandle ?? '')
    const sorted = [...group].sort(
      (a, b) =>
        edgeOppositeCoord(a, 'source', nodes, side, nodeDimensions) -
        edgeOppositeCoord(b, 'source', nodes, side, nodeDimensions)
    )
    const slots = splitSlotSuffixesForCount(sorted.length)
    sorted.forEach((edge, idx) => {
      if (!edge.targetHandle) return
      const slotIdx =
        sorted.length <= slots.length
          ? idx
          : Math.min(slots.length - 1, Math.floor((idx * slots.length) / sorted.length))
      const suffix = slots[slotIdx]
      if (suffix) {
        edge.targetHandle = `${edge.targetHandle}${suffix}`
      }
    })
  }
}

function splitBySourceHandle(
  edges: MindGraphEdge[],
  nodes: DiagramNode[],
  nodeDimensions?: NodeDimensionsMap
): void {
  const groups = new Map<string, MindGraphEdge[]>()
  for (const edge of edges) {
    const key = `${edge.source}:${edge.sourceHandle ?? ''}`
    if (!groups.has(key)) groups.set(key, [])
    const targetGroup = groups.get(key)
    if (targetGroup) {
      targetGroup.push(edge)
    }
  }

  for (const group of groups.values()) {
    if (group.length <= 1) continue
    if (!group.some(edgeHasSourceArrow)) continue
    if (group.some((e) => hasSplitHandleSuffix(e.sourceHandle))) continue

    const side = extractSide(group[0].sourceHandle ?? '')
    const sorted = [...group].sort(
      (a, b) =>
        edgeOppositeCoord(a, 'target', nodes, side, nodeDimensions) -
        edgeOppositeCoord(b, 'target', nodes, side, nodeDimensions)
    )
    const slots = splitSlotSuffixesForCount(sorted.length)
    sorted.forEach((edge, idx) => {
      if (!edge.sourceHandle) return
      const slotIdx =
        sorted.length <= slots.length
          ? idx
          : Math.min(slots.length - 1, Math.floor((idx * slots.length) / sorted.length))
      const suffix = slots[slotIdx]
      if (suffix) {
        edge.sourceHandle = `${edge.sourceHandle}${suffix}`
      }
    })
  }
}
