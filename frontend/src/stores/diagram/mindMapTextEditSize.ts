/**
 * Refresh mind-map text estimates after a label edit.
 * Topic stem width stays on the painted measurement. Branch boxes are the
 * shared wrap measurement, which layout uses instead of a DOM width.
 */
import { MIND_MAP_GEOMETRY } from '@/config/mindMapGeometry'
import { diagramPaintFontFamily } from '@/fonts/diagramCanvasFonts'
import type { DiagramData, DiagramNode, NodeStyle } from '@/types'
import { mindMapBranchNumberMapFromData } from '@/utils/mindMapBranchNumbering'
import {
  type MindMapBranchPaintBox,
  createMindMapBranchPaintIndex,
} from '@/utils/mindMapBranchPaintBox'
import { isMindMapLabelMeasureTrusted } from '@/utils/mindMapTextWrap'

import { measureMindMapNodeBox } from '../specLoader/mindMap'
import {
  isLearningSheetBlankedNode,
  learningSheetLayoutText,
} from '../specLoader/mindMapLearningSheet'
import type { DiagramContext } from './types'

function paintedMeasureStyle(
  node: DiagramNode,
  data: DiagramData,
  box: MindMapBranchPaintBox
): NodeStyle {
  const stored = {
    ...(data._node_styles?.[node.id] || {}),
    ...(node.style || {}),
  }
  const storedFamily = typeof stored.fontFamily === 'string' ? stored.fontFamily : undefined
  return {
    ...stored,
    fontSize: box.fontSize,
    // Same stack the branch node paints. A different Latin face makes ASCII
    // quotes wider than the canvas, so that leaf misses the shared edge.
    fontFamily: diagramPaintFontFamily(storedFamily, MIND_MAP_GEOMETRY.fontFamily),
  }
}

function estimatorFontSize(style: NodeStyle): number {
  const custom = style.fontSize
  if (typeof custom === 'number' && Number.isFinite(custom) && custom > 0) return custom
  const parsed = Number.parseFloat(String(custom ?? ''))
  return Number.isFinite(parsed) && parsed > 0 ? parsed : 14
}

/** A failed browser measure must not replace a wrap box the file already has. */
function keepStoredWrapBox(
  node: DiagramNode,
  text: string,
  prefix: string,
  style: NodeStyle
): boolean {
  const stored = node.data?.estimatedWidth
  if (typeof stored !== 'number' || stored <= 0) return false
  const fontSize = estimatorFontSize(style)
  const options = {
    fontWeight: style.fontWeight != null ? String(style.fontWeight) : undefined,
    fontFamily: style.fontFamily,
  }
  if (!isMindMapLabelMeasureTrusted(text, fontSize, options)) return true
  return prefix.length > 0 && !isMindMapLabelMeasureTrusted(prefix, fontSize, options)
}

export function applyMindMapTextEditBox(
  ctx: DiagramContext,
  nodeId: string,
  nodeIndex: number
): void {
  const data = ctx.data.value
  if (!data?.nodes) return
  const currentNode = data.nodes[nodeIndex]
  if (!currentNode) return

  const diagramData = data as {
    isLearningSheet?: boolean
    is_learning_sheet?: boolean
  }
  const isLearningSheetActive =
    diagramData.isLearningSheet === true || diagramData.is_learning_sheet === true
  if (isLearningSheetActive && isLearningSheetBlankedNode(currentNode)) return

  const { width, height } = createMindMapBoxMeasurer(data)(currentNode)
  data.nodes[nodeIndex] = withWrapBox(currentNode, width, height)
  ctx.mindMapNodeHeights.value[nodeId] = height
  ctx.mindMapNodeWidths.value[nodeId] = width
  ctx.scheduleMindMapRecalc()
}

function hasStoredWrapBox(node: DiagramNode): boolean {
  const width = node.data?.estimatedWidth
  const height = node.data?.estimatedHeight
  return typeof width === 'number' && width > 0 && typeof height === 'number' && height > 0
}

/**
 * Topic and branch layout boxes from the same wrap the node paints.
 * A saved estimate can still be the old one-line or collapsed width. The load
 * restack replaces that. A later live pass keeps the box it already wrote,
 * because measuring again before the font settles moves only some columns.
 */
export function nodesWithMindMapWrapBoxes(
  nodes: DiagramNode[],
  data: DiagramData,
  options?: { reuseStored?: boolean }
): DiagramNode[] {
  const measure = createMindMapBoxMeasurer(data)
  return nodes.map((node) => {
    if (options?.reuseStored && hasStoredWrapBox(node)) return node
    const size = measure(node, true)
    return size ? withWrapBox(node, size.width, size.height) : node
  })
}

/** Build the depth and numbering indexes once per layout or preset change. */
export function createMindMapBoxMeasurer(data: DiagramData) {
  const numberMap = mindMapBranchNumberMapFromData(data)
  const paintOf = createMindMapBranchPaintIndex(
    data.connections,
    data._mindmap_diagram_style as string | undefined
  )
  function measure(node: DiagramNode): { width: number; height: number }
  function measure(node: DiagramNode, allowStored: true): { width: number; height: number } | null
  function measure(node: DiagramNode, allowStored = false) {
    const box = paintOf(node)
    const nodeStyle = paintedMeasureStyle(node, data, box)
    const prefix = numberMap.get(node.id) ?? ''
    if (
      allowStored &&
      node.id !== 'topic' &&
      node.type !== 'topic' &&
      keepStoredWrapBox(node, learningSheetLayoutText(node), prefix, nodeStyle)
    )
      return null
    return measureMindMapNodeBox(node, prefix, nodeStyle, box.shape)
  }
  return measure
}

function withWrapBox(node: DiagramNode, width: number, height: number): DiagramNode {
  if (node.data?.estimatedWidth === width && node.data?.estimatedHeight === height) return node
  return {
    ...node,
    data: {
      ...node.data,
      estimatedWidth: width,
      estimatedHeight: height,
    },
  }
}
