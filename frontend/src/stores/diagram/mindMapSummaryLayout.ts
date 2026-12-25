/**
 * Place v2 summary (概要) nodes after the main mind-map tree layout.
 */
import {
  omitNodeStyleLayoutSizes,
  pickFormatBrushStyle,
  sanitizePersistedNodeStylesRecord,
} from '@/composables/canvasToolbar/formatBrushStyle'
import { MIND_MAP_GEOMETRY } from '@/config/mindMapGeometry'
import { readMindMapLayoutForMeasure } from '@/config/mindMapLayoutOverrides'
import { getMindMapThemeForDiagram } from '@/config/mindMapThemes'
import type {
  Connection,
  DiagramData,
  DiagramNode,
  MindMapSummaryChildSpec,
  MindMapSummarySpec,
} from '@/types'
import { mindMapLocationPathKey } from '@/utils/mindMapLocation'
import {
  expandSummaryRangePaths,
  filterTreeMindMapNodes,
  isMindMapSummaryExtentPath,
  isMindMapSummaryNode,
  mindMapSummaryChildNodeId,
  mindMapSummaryRootNodeId,
  readMindMapSummaries,
  siblingPathsSharingParent,
} from '@/utils/mindMapSummary'
import {
  MINDMAP_SUMMARY_RANGE_PAD,
  MINDMAP_SUMMARY_TIP_NODE_GAP,
  mindMapSummaryBracePath,
} from '@/utils/mindMapSummaryBrace'

export const MINDMAP_SUMMARY_BRACE_GAP = 16
export const MINDMAP_SUMMARY_CHILD_GAP_X = 36
export const MINDMAP_SUMMARY_CHILD_GAP_Y = 10

type SizedBox = { x: number; y: number; width: number; height: number }

export type SummaryLiveNodeBox = {
  x?: number
  y?: number
  width?: number
  height?: number
}

function nodeBox(
  node: DiagramNode,
  widths: Record<string, number>,
  heights: Record<string, number>,
  live?: SummaryLiveNodeBox
): SizedBox | null {
  const x = live?.x ?? node.position?.x
  const y = live?.y ?? node.position?.y
  if (x == null || y == null) return null
  const liveW = live?.width
  const liveH = live?.height
  const width =
    liveW != null && liveW >= readMindMapLayoutForMeasure().minWidth
      ? liveW
      : (widths[node.id] ?? readMindMapLayoutForMeasure().minWidth)
  const height =
    liveH != null && liveH >= readMindMapLayoutForMeasure().minHeight
      ? liveH
      : (heights[node.id] ?? readMindMapLayoutForMeasure().minHeight)
  return { x, y, width, height }
}

function unionBoxes(boxes: SizedBox[]): SizedBox | null {
  if (boxes.length === 0) return null
  let minX = Infinity
  let minY = Infinity
  let maxX = -Infinity
  let maxY = -Infinity
  for (const box of boxes) {
    minX = Math.min(minX, box.x)
    minY = Math.min(minY, box.y)
    maxX = Math.max(maxX, box.x + box.width)
    maxY = Math.max(maxY, box.y + box.height)
  }
  return { x: minX, y: minY, width: maxX - minX, height: maxY - minY }
}

function scrubPersistedLayoutSizes(data: DiagramData | null | undefined): void {
  if (!data?._node_styles) return
  const cleaned = sanitizePersistedNodeStylesRecord(data._node_styles)
  if (cleaned) data._node_styles = cleaned
  else delete data._node_styles
}

function scrubInlineNodeStyleLayoutSizes(nodes: readonly DiagramNode[]): void {
  for (const node of nodes) {
    const cleaned = omitNodeStyleLayoutSizes(node.style)
    if (cleaned !== node.style) node.style = cleaned
  }
}

function summaryStyle(data: DiagramData | null | undefined, nodeId: string): DiagramNode['style'] {
  const theme = getMindMapThemeForDiagram(data as { _mindmap_theme?: string | null } | null)
  return {
    backgroundColor: theme.topicBackgroundColor,
    borderColor: theme.borderColor,
    textColor: theme.topicTextColor,
    nodeShape: 'rounded',
    borderWidth: MIND_MAP_GEOMETRY.borderWidth,
    ...pickFormatBrushStyle(data?._node_styles?.[nodeId]),
  }
}

function makeSummaryNode(
  id: string,
  text: string,
  x: number,
  y: number,
  style: DiagramNode['style'],
  extraData: Record<string, unknown>,
  textSecondary?: string
): DiagramNode {
  const gloss = (textSecondary ?? '').trim()
  return {
    id,
    text,
    ...(gloss ? { textSecondary: gloss } : {}),
    type: 'summary',
    position: { x, y },
    style,
    data: {
      label: text,
      ...(gloss ? { labelSecondary: gloss } : {}),
      ...extraData,
    },
  }
}

function coveredSide(coveredPaths: readonly string[]): 'left' | 'right' {
  const first = coveredPaths[0] ?? 'r/0'
  return first.startsWith('l/') ? 'left' : 'right'
}

function collectBoxesForPaths(
  treeNodes: readonly DiagramNode[],
  connections: readonly Connection[],
  match: (path: string) => boolean,
  widths: Record<string, number>,
  heights: Record<string, number>,
  liveById?: ReadonlyMap<string, SummaryLiveNodeBox>
): SizedBox[] {
  const boxes: SizedBox[] = []
  for (const node of treeNodes) {
    if (isMindMapSummaryNode(node)) continue
    const path = mindMapLocationPathKey(node.id, connections)
    if (!path || !match(path)) continue
    const box = nodeBox(node, widths, heights, liveById?.get(node.id))
    if (box) boxes.push(box)
  }
  return boxes
}

/**
 * Range chrome: sibling height, outward edge past the covered subtrees.
 * Keeps vertical drag on sibling centers while the brace sits past children.
 */
export function mindMapSummaryOutwardRangeRect(
  siblingBoxes: readonly SizedBox[],
  extentBoxes: readonly SizedBox[],
  side: 'left' | 'right'
): SizedBox | null {
  const siblings = unionBoxes([...siblingBoxes])
  if (!siblings) return null
  const extent = unionBoxes([...extentBoxes])
  const pad = MINDMAP_SUMMARY_RANGE_PAD
  let x = siblings.x - pad
  let width = siblings.width + pad * 2
  if (extent) {
    if (side === 'right') {
      const right = Math.max(siblings.x + siblings.width, extent.x + extent.width) + pad
      width = right - x
    } else {
      const left = Math.min(siblings.x, extent.x) - pad
      width = x + width - left
      x = left
    }
  }
  return {
    x,
    y: siblings.y - pad,
    width,
    height: siblings.height + pad * 2,
  }
}

type SummaryBranch = {
  id: string
  path: number[]
  child: MindMapSummaryChildSpec
  height: number
  span: number
  children: SummaryBranch[]
}

function columnSpan(branches: SummaryBranch[]): number {
  return (
    branches.reduce((sum, branch) => sum + branch.span, 0) +
    Math.max(0, branches.length - 1) * MINDMAP_SUMMARY_CHILD_GAP_Y
  )
}

/** Measure leaves first so two adjacent summaries cannot share a grandchild slot. */
function measureSummaryBranches(
  summaryId: string,
  children: readonly MindMapSummaryChildSpec[] = [],
  heights: Record<string, number>,
  prefix: number[] = []
): SummaryBranch[] {
  return children.map((child, index) => {
    const path = [...prefix, index]
    const id = mindMapSummaryChildNodeId(summaryId, path)
    const height = heights[id] ?? readMindMapLayoutForMeasure().minHeight
    const nested = measureSummaryBranches(summaryId, child.children, heights, path)
    return { id, path, child, height, span: Math.max(height, columnSpan(nested)), children: nested }
  })
}

function placeChildColumn(
  summaryId: string,
  branches: SummaryBranch[],
  originX: number,
  originY: number,
  outward: 1 | -1,
  data: DiagramData | null | undefined,
  widths: Record<string, number>,
  nodes: DiagramNode[]
): void {
  let top = originY - columnSpan(branches) / 2
  for (const { id, path, child, height, span, children } of branches) {
    const width = widths[id] ?? readMindMapLayoutForMeasure().minWidth
    const center = top + span / 2
    const x = outward === 1 ? originX : originX - width
    nodes.push(
      makeSummaryNode(
        id,
        child.text,
        x,
        center - height / 2,
        summaryStyle(data, id),
        {
          summaryId,
          summaryChildPath: path,
          mindMapSide: outward === 1 ? 'right' : 'left',
          mindMapDepth: path.length + 1,
        },
        child.textSecondary
      )
    )
    const nestedOriginX =
      outward === 1 ? x + width + MINDMAP_SUMMARY_CHILD_GAP_X : x - MINDMAP_SUMMARY_CHILD_GAP_X
    if (children.length) {
      placeChildColumn(summaryId, children, nestedOriginX, center, outward, data, widths, nodes)
    }
    top += span + MINDMAP_SUMMARY_CHILD_GAP_Y
  }
}

export function placeMindMapSummaryNodes(
  treeNodes: readonly DiagramNode[],
  connections: readonly Connection[],
  summaries: readonly MindMapSummarySpec[],
  data: DiagramData | null | undefined,
  widths: Record<string, number>,
  heights: Record<string, number>
): DiagramNode[] {
  scrubPersistedLayoutSizes(data)
  scrubInlineNodeStyleLayoutSizes(treeNodes)
  const placed: DiagramNode[] = []
  const byPath = new Map<string, DiagramNode>()
  for (const node of treeNodes) {
    const path = mindMapLocationPathKey(node.id, connections)
    if (path) byPath.set(path, node)
  }

  for (const summary of summaries) {
    const siblingBoxes: SizedBox[] = []
    const extentBoxes: SizedBox[] = []
    const rangePaths = new Set(
      expandSummaryRangePaths(summary.coveredPaths, treeNodes, connections)
    )
    for (const [path, node] of byPath) {
      const box = nodeBox(node, widths, heights)
      if (!box) continue
      if (rangePaths.has(path)) siblingBoxes.push(box)
      if (isMindMapSummaryExtentPath(path, summary.coveredPaths)) extentBoxes.push(box)
    }
    const union = unionBoxes(siblingBoxes)
    if (!union) continue

    const side = coveredSide(summary.coveredPaths)
    const outward: 1 | -1 = side === 'left' ? -1 : 1
    const rootId = mindMapSummaryRootNodeId(summary.id)
    const rootW = widths[rootId] ?? readMindMapLayoutForMeasure().minWidth
    const rootH = heights[rootId] ?? readMindMapLayoutForMeasure().minHeight
    const rangeRect = mindMapSummaryOutwardRangeRect(siblingBoxes, extentBoxes, side)
    const brace = mindMapSummaryBracePath(siblingBoxes, side, {
      kind: summary.kind ?? 'brace',
      rangeRect: rangeRect ?? undefined,
    })
    const tipX =
      brace?.tipX ??
      (side === 'right'
        ? union.x + union.width + MINDMAP_SUMMARY_BRACE_GAP
        : union.x - MINDMAP_SUMMARY_BRACE_GAP)
    const rootX =
      side === 'right'
        ? tipX + MINDMAP_SUMMARY_TIP_NODE_GAP
        : tipX - MINDMAP_SUMMARY_TIP_NODE_GAP - rootW
    const rootY = union.y + union.height / 2 - rootH / 2
    placed.push(
      makeSummaryNode(
        rootId,
        summary.text,
        rootX,
        rootY,
        summaryStyle(data, rootId),
        {
          summaryId: summary.id,
          summaryChildPath: [],
          coveredPaths: summary.coveredPaths,
          mindMapSide: side,
          mindMapDepth: 1,
        },
        summary.textSecondary
      )
    )
    const childOriginX =
      side === 'right'
        ? rootX + rootW + MINDMAP_SUMMARY_CHILD_GAP_X
        : rootX - MINDMAP_SUMMARY_CHILD_GAP_X
    placeChildColumn(
      summary.id,
      measureSummaryBranches(summary.id, summary.children, heights),
      childOriginX,
      rootY + rootH / 2,
      outward,
      data,
      widths,
      placed
    )
  }
  return placed
}

export function rematerializeMindMapSummaryNodes(
  data: DiagramData,
  widths: Record<string, number>,
  heights: Record<string, number>
): void {
  const summaries = readMindMapSummaries(data)
  const tree = filterTreeMindMapNodes(data.nodes)
  const placed = placeMindMapSummaryNodes(
    tree,
    data.connections ?? [],
    summaries,
    data,
    widths,
    heights
  )
  data.nodes = [...tree, ...placed]
}

export function mergeLaidOutTreeWithSummaries(
  laidOutTree: DiagramNode[],
  previousNodes: readonly DiagramNode[],
  connections: readonly Connection[],
  data: DiagramData | null | undefined,
  widths: Record<string, number>,
  heights: Record<string, number>
): DiagramNode[] {
  const summaries = readMindMapSummaries(data)
  if (summaries.length === 0 && !previousNodes.some((n) => isMindMapSummaryNode(n))) {
    return laidOutTree
  }
  const placed = placeMindMapSummaryNodes(
    laidOutTree,
    connections,
    summaries,
    data,
    widths,
    heights
  )
  return [...laidOutTree, ...placed]
}

export function coveredBoxesForSummary(
  treeNodes: readonly DiagramNode[],
  connections: readonly Connection[],
  summary: MindMapSummarySpec,
  widths: Record<string, number>,
  heights: Record<string, number>,
  coveredPaths: readonly string[] = summary.coveredPaths,
  liveById?: ReadonlyMap<string, SummaryLiveNodeBox>
): SizedBox[] {
  const rangePaths = new Set(expandSummaryRangePaths(coveredPaths, treeNodes, connections))
  return collectBoxesForPaths(
    treeNodes,
    connections,
    (path) => rangePaths.has(path),
    widths,
    heights,
    liveById
  )
}

/** Covered siblings plus every descendant — used to push the brace past child topics. */
export function extentBoxesForCoveredPaths(
  treeNodes: readonly DiagramNode[],
  connections: readonly Connection[],
  coveredPaths: readonly string[],
  widths: Record<string, number>,
  heights: Record<string, number>,
  liveById?: ReadonlyMap<string, SummaryLiveNodeBox>
): SizedBox[] {
  return collectBoxesForPaths(
    treeNodes,
    connections,
    (path) => isMindMapSummaryExtentPath(path, coveredPaths),
    widths,
    heights,
    liveById
  )
}

export type SummarySiblingBox = SizedBox & { path: string }

/** All same-parent siblings of a summary range, with laid-out boxes. */
export function siblingBoxesForSummary(
  treeNodes: readonly DiagramNode[],
  connections: readonly Connection[],
  summary: MindMapSummarySpec,
  widths: Record<string, number>,
  heights: Record<string, number>,
  liveById?: ReadonlyMap<string, SummaryLiveNodeBox>
): SummarySiblingBox[] {
  const paths = siblingPathsSharingParent(summary.coveredPaths, treeNodes, connections)
  const boxes: SummarySiblingBox[] = []
  for (const path of paths) {
    const node = treeNodes.find((item) => mindMapLocationPathKey(item.id, connections) === path)
    if (!node) continue
    const box = nodeBox(node, widths, heights, liveById?.get(node.id))
    if (box) boxes.push({ path, ...box })
  }
  return boxes
}
