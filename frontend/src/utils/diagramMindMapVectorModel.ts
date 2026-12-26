/**
 * Snapshot mind-map diagram store state for vector SVG export.
 */
import { resolveMindMapNodeShape } from '@/config/mindMapDiagramStyles'
import { readMindMapLayoutForMeasure } from '@/config/mindMapLayoutOverrides'
import {
  getMindMapCollapseHiddenIds,
  getMindMapCollapsedPaths,
} from '@/stores/diagram/mindMapCollapse'
import { isLearningSheetBlankedNode } from '@/stores/specLoader/mindMapLearningSheet'
import type { MindMapCanvasMode } from '@/stores/ui'
import type { Connection, DiagramData, DiagramNode, NodeStyle } from '@/types'
import type { MindMapVectorNodeDraw } from '@/utils/diagramMindMapVectorNodes'
import { mindMapBranchNumberMapFromData } from '@/utils/mindMapBranchNumbering'

export type MindMapVectorSnapshot = {
  canvasMode: MindMapCanvasMode
  diagramStyleId: string | null
  outlineWireframe: boolean
  topicActualWidth: number | null
  nodes: MindMapVectorNodeDraw[]
  connections: Connection[]
}

export type MindMapVectorStoreLike = {
  type: string | null
  data: DiagramData | null
  mindMapNodeWidths: Record<string, number>
  mindMapNodeHeights: Record<string, number>
  nodeDimensions: Record<string, { width: number; height: number }>
  mindMapTopicActualWidth: number | null
  getDescendantIds?: (rootId: string) => Set<string>
}

function descendantIdsFromChildIds(nodes: DiagramNode[], rootId: string): Set<string> {
  const byId = new Map(nodes.map((n) => [n.id, n]))
  const result = new Set<string>()
  const stack = [rootId]
  while (stack.length > 0) {
    const id = stack.pop()
    if (!id || result.has(id)) continue
    result.add(id)
    const node = byId.get(id)
    for (const childId of node?.childIds ?? []) {
      stack.push(childId)
    }
  }
  return result
}

function resolveNodeSize(
  node: DiagramNode,
  widths: Record<string, number>,
  heights: Record<string, number>,
  dimensions: Record<string, { width: number; height: number }>
): { width: number; height: number } {
  const dim = dimensions[node.id]
  const styleW = node.style?.width
  const styleH = node.style?.height
  return {
    width:
      widths[node.id] ??
      dim?.width ??
      (typeof styleW === 'number' ? styleW : undefined) ??
      readMindMapLayoutForMeasure().minWidth,
    height:
      heights[node.id] ??
      dim?.height ??
      (typeof styleH === 'number' ? styleH : undefined) ??
      readMindMapLayoutForMeasure().minHeight,
  }
}

function mergeStyle(
  node: DiagramNode,
  preserved: Record<string, NodeStyle> | undefined
): NodeStyle {
  return { ...preserved?.[node.id], ...node.style }
}

export function isMindMapVectorExportType(type: string | null | undefined): boolean {
  return type === 'mindmap' || type === 'mind_map'
}

export function buildMindMapVectorSnapshot(options: {
  store: MindMapVectorStoreLike
  canvasMode: MindMapCanvasMode
  outlineWireframe: boolean
}): MindMapVectorSnapshot | null {
  const { store, canvasMode, outlineWireframe } = options
  if (!isMindMapVectorExportType(store.type) || !store.data) {
    return null
  }

  const data = store.data
  const preserved = data._node_styles
  const diagramStyleId = (data._mindmap_diagram_style as string | undefined) ?? null
  const connections = data.connections ?? []
  const nodes = data.nodes ?? []

  const collapsedPaths = canvasMode === 'v2' ? getMindMapCollapsedPaths(data) : []
  const getDescendants =
    store.getDescendantIds ?? ((rootId: string) => descendantIdsFromChildIds(nodes, rootId))
  const hiddenIds = getMindMapCollapseHiddenIds(nodes, connections, collapsedPaths, getDescendants)

  const numberMap = mindMapBranchNumberMapFromData(data)

  const drawNodes: MindMapVectorNodeDraw[] = []
  for (const node of nodes) {
    if (hiddenIds.has(node.id)) continue
    if (!node.position) continue
    const style = mergeStyle(node, preserved)
    // Ensure shape from diagram style is visible to drawers when not overridden
    if (!style.nodeShape) {
      style.nodeShape = resolveMindMapNodeShape(
        { id: node.id, type: node.type, style },
        diagramStyleId
      )
    }
    const size = resolveNodeSize(
      node,
      store.mindMapNodeWidths,
      store.mindMapNodeHeights,
      store.nodeDimensions
    )
    const numberPrefix = numberMap.get(node.id) ?? ''
    // Knocked-out nodes keep the answer on the record. The sheet draws a blank.
    const blanked = isLearningSheetBlankedNode(node)
    const text = blanked ? '' : (node.text ?? '')
    const textSecondary = blanked ? '' : (node.textSecondary ?? '')
    drawNodes.push({
      id: node.id,
      text,
      ...(textSecondary.trim() ? { textSecondary } : {}),
      ...(numberPrefix ? { numberPrefix } : {}),
      type: node.type,
      x: node.position.x,
      y: node.position.y,
      width: size.width,
      height: size.height,
      style,
    })
  }

  const visibleIds = new Set(drawNodes.map((n) => n.id))
  const visibleConnections = connections.filter(
    (c) => visibleIds.has(c.source) && visibleIds.has(c.target)
  )

  return {
    canvasMode,
    diagramStyleId,
    outlineWireframe: outlineWireframe && canvasMode === 'v2',
    topicActualWidth: store.mindMapTopicActualWidth,
    nodes: drawNodes,
    connections: visibleConnections,
  }
}
