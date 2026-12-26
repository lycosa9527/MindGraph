/**
 * Double-bubble positions follow measured boxes once a node carries an image.
 * Text-only maps retain clear loader columns. An image node uses the larger of the
 * DOM box and the text box plus the shared image frame, then columns restack.
 */
import { DEFAULT_PADDING } from '@/composables/diagrams/layoutConfig'
import { readDoubleBubbleMapLayout } from '@/config/thinkingMapLayoutOverrides'
import type { DiagramNode, MindMapAdornmentsByPath } from '@/types'
import {
  DOUBLE_BUBBLE_LEFT_TOPIC_ID,
  DOUBLE_BUBBLE_RIGHT_TOPIC_ID,
  isDoubleBubbleTopicId,
  readDoubleBubbleIndex,
  readDoubleBubbleRole,
} from '@/utils/doubleBubbleMapIdentity'
import { IMAGE_DISK_MIN_DIAMETER } from '@/utils/layout/radial'
import {
  NODE_IMAGE_FRAME_MIN_WIDTH,
  NODE_IMAGE_GAP,
  NODE_IMAGE_THUMB_HEIGHT,
} from '@/utils/nodeImageFrame'

import {
  clearDoubleBubbleColumns,
  doubleBubbleTopicWidth,
  expandDoubleBubbleNodesForIcons,
} from './doubleBubbleMap'

type Box = { width: number; height: number }

function positive(value: unknown): number | undefined {
  return typeof value === 'number' && value > 0 ? value : undefined
}

function textBox(node: DiagramNode): Box {
  const size = positive(node.style?.size)
  if (size && isDoubleBubbleTopicId(node.id)) {
    return { width: doubleBubbleTopicWidth(node), height: size }
  }
  const width = positive(node.style?.width) ?? size ?? 80
  const height = positive(node.style?.height) ?? size ?? 40
  return { width, height }
}

function resolvedBox(
  node: DiagramNode,
  nodeDimensions: Record<string, { width: number; height: number }>,
  imageNodeIds: ReadonlySet<string>
): Box {
  const text = textBox(node)
  const measured = nodeDimensions[node.id]
  const topic = isDoubleBubbleTopicId(node.id)
  // A non-image topic reports its intrinsic label, not its fixed outer disk.
  if (!imageNodeIds.has(node.id)) {
    if (topic) return text
    return {
      width: positive(measured?.width) ?? text.width,
      height: positive(measured?.height) ?? text.height,
    }
  }
  const disk = topic && !node.style?.nodeShape
  return {
    width: Math.max(
      positive(measured?.width) ?? text.width,
      disk ? IMAGE_DISK_MIN_DIAMETER : NODE_IMAGE_FRAME_MIN_WIDTH
    ),
    height: Math.max(
      positive(measured?.height) ?? 0,
      text.height + NODE_IMAGE_THUMB_HEIGHT + NODE_IMAGE_GAP,
      disk ? IMAGE_DISK_MIN_DIAMETER : 0
    ),
  }
}

function columnHeight(boxes: Box[], gap: number): number {
  if (boxes.length === 0) return 0
  const sum = boxes.reduce((total, box) => total + box.height, 0)
  return sum + gap * (boxes.length - 1)
}

function placeColumn(
  nodes: DiagramNode[],
  boxes: Map<string, Box>,
  columnLeft: number,
  columnWidth: number,
  centerY: number,
  gap: number,
  align: 'left' | 'center' | 'right'
): DiagramNode[] {
  const heights = nodes.map((node) => boxes.get(node.id)?.height ?? 0)
  const total = columnHeight(
    heights.map((height) => ({ width: 0, height })),
    gap
  )
  let y = centerY - total / 2
  return nodes.map((node) => {
    const box = boxes.get(node.id) ?? { width: columnWidth, height: 0 }
    let x = columnLeft
    if (align === 'center') x = columnLeft + (columnWidth - box.width) / 2
    if (align === 'right') x = columnLeft + columnWidth - box.width
    const placed: DiagramNode = {
      ...node,
      position: { x: Math.round(x), y: Math.round(y) },
    }
    y += box.height + gap
    return placed
  })
}

/**
 * Restack a double bubble map around image nodes.
 * Text-only maps need only horizontal clearance for wide pills and oval topics.
 */
export function recalculateDoubleBubbleMapLayout(
  nodes: DiagramNode[],
  nodeDimensions: Record<string, { width: number; height: number }> = {},
  imageNodeIds: ReadonlySet<string> = new Set(),
  adornments: MindMapAdornmentsByPath = {}
): DiagramNode[] {
  return layoutMeasuredDoubleBubble(
    expandDoubleBubbleNodesForIcons(nodes, adornments),
    nodeDimensions,
    imageNodeIds
  )
}

function layoutMeasuredDoubleBubble(
  nodes: DiagramNode[],
  nodeDimensions: Record<string, { width: number; height: number }>,
  imageNodeIds: ReadonlySet<string>
): DiagramNode[] {
  if (imageNodeIds.size === 0) return clearDoubleBubbleColumns(nodes)
  if (nodes.length === 0) return nodes

  const boxes = new Map<string, Box>()
  for (const node of nodes) {
    boxes.set(node.id, resolvedBox(node, nodeDimensions, imageNodeIds))
  }

  const byRole = (role: 'similarity' | 'leftDiff' | 'rightDiff') =>
    nodes
      .filter((node) => readDoubleBubbleRole(node) === role)
      .sort((a, b) => readDoubleBubbleIndex(a) - readDoubleBubbleIndex(b))

  const leftTopic = nodes.find((node) => node.id === DOUBLE_BUBBLE_LEFT_TOPIC_ID)
  const rightTopic = nodes.find((node) => node.id === DOUBLE_BUBBLE_RIGHT_TOPIC_ID)
  const similarities = byRole('similarity')
  const leftDiffs = byRole('leftDiff')
  const rightDiffs = byRole('rightDiff')

  const widthOf = (node: DiagramNode | undefined): number =>
    node ? (boxes.get(node.id)?.width ?? 0) : 0
  const maxWidth = (list: DiagramNode[]): number =>
    list.reduce((max, node) => Math.max(max, widthOf(node)), 0)

  const leftW = maxWidth(leftDiffs)
  const simW = maxWidth(similarities)
  const rightW = maxWidth(rightDiffs)
  const leftTopicW = widthOf(leftTopic)
  const rightTopicW = widthOf(rightTopic)

  const leftBoxes = leftDiffs.map((node) => boxes.get(node.id) ?? { width: 0, height: 0 })
  const simBoxes = similarities.map((node) => boxes.get(node.id) ?? { width: 0, height: 0 })
  const rightBoxes = rightDiffs.map((node) => boxes.get(node.id) ?? { width: 0, height: 0 })
  const topicH = Math.max(
    leftTopic ? (boxes.get(leftTopic.id)?.height ?? 0) : 0,
    rightTopic ? (boxes.get(rightTopic.id)?.height ?? 0) : 0
  )
  const layout = readDoubleBubbleMapLayout()
  const simGap = layout.similarityGap
  const diffGap = layout.differenceGap
  const columnSpacing = layout.columnSpacing
  const maxCol = Math.max(
    columnHeight(leftBoxes, diffGap),
    columnHeight(simBoxes, simGap),
    columnHeight(rightBoxes, diffGap),
    topicH
  )
  const centerY = maxCol / 2 + DEFAULT_PADDING

  let cursor = DEFAULT_PADDING
  const placed = new Map<string, DiagramNode>()

  if (leftDiffs.length > 0) {
    for (const node of placeColumn(leftDiffs, boxes, cursor, leftW, centerY, diffGap, 'right')) {
      placed.set(node.id, node)
    }
    cursor += leftW + columnSpacing
  }

  if (leftTopic) {
    const box = boxes.get(leftTopic.id) ?? { width: leftTopicW, height: topicH }
    placed.set(leftTopic.id, {
      ...leftTopic,
      position: { x: Math.round(cursor), y: Math.round(centerY - box.height / 2) },
    })
    cursor += box.width + columnSpacing
  }

  if (similarities.length > 0) {
    for (const node of placeColumn(similarities, boxes, cursor, simW, centerY, simGap, 'center')) {
      placed.set(node.id, node)
    }
    cursor += simW + columnSpacing
  }

  if (rightTopic) {
    const box = boxes.get(rightTopic.id) ?? { width: rightTopicW, height: topicH }
    placed.set(rightTopic.id, {
      ...rightTopic,
      position: { x: Math.round(cursor), y: Math.round(centerY - box.height / 2) },
    })
    cursor += box.width + columnSpacing
  }

  if (rightDiffs.length > 0) {
    for (const node of placeColumn(rightDiffs, boxes, cursor, rightW, centerY, diffGap, 'left')) {
      placed.set(node.id, node)
    }
  }

  return nodes.map((node) => placed.get(node.id) ?? node)
}
