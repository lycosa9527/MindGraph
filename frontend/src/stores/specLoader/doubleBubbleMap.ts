/**
 * Double Bubble Map Loader
 * Text-adaptive radii and capsule dimensions. This loader is the layout source.
 * Supports _doubleBubbleMapNodeSizes for empty-node saved radii.
 * _doubleBubbleMeasureHints carries the painted typography across a relayout.
 * Similarities stay default blue; difference pairs use mindmap color palette (same color for left-diff and right-diff).
 */
import { DEFAULT_PADDING } from '@/composables/diagrams/layoutConfig'
import { MIND_MAP_RAINBOW_TOPIC_COLORS } from '@/config/mindMapVibrantThemes'
import { readDoubleBubbleMapLayout } from '@/config/thinkingMapLayoutOverrides'
import { mirrorString, mirrorStringList, readSecondaryMirror } from '@/diagramBilingual/mirror'
import type { Connection, DiagramNode, MindMapAdornmentsByPath } from '@/types'
import {
  DOUBLE_BUBBLE_LEFT_TOPIC_ID,
  DOUBLE_BUBBLE_RIGHT_TOPIC_ID,
  DOUBLE_BUBBLE_UID_DATA_KEY,
  readDoubleBubbleIndex,
  readDoubleBubbleRole,
  stampDoubleBubbleData,
  takeDoubleBubbleMapStableId,
} from '@/utils/doubleBubbleMapIdentity'
import { textWithIconAdornment } from '@/utils/mindMapAdornments'
import { CIRCLE_MAP_OVAL_WIDTH_RATIO } from '@/utils/nodeShapeStyle'
import { thinkingMapStampedBranchColor } from '@/utils/thinkingMapChrome'

import { learningSheetLayoutSecondary, learningSheetLayoutText } from './mindMapLearningSheet'
import { doubleBubbleRequiredRadius } from './textMeasurement'
import type { SpecLoaderResult } from './types'

/** Vertical center of the first item when a column is centered on `centerY`. */
function columnAnchorY(
  count: number,
  centerY: number,
  spacing: number,
  itemHeight: number
): number {
  if (count <= 0) return centerY
  const colHeight = (count - 1) * spacing + itemHeight
  return centerY - colHeight / 2 + itemHeight / 2
}

/** Capsule box from a text radius. Width tracks the diameter; height is capped. */
function capsuleFromRadius(radius: number): { width: number; height: number } {
  const diameter = radius * 2
  const height = Math.min(Math.round(diameter * 0.56), readDoubleBubbleMapLayout().capsuleHeightCap)
  return {
    width: Math.round(diameter * 1.22),
    height,
  }
}

function columnRadius(radii: number[]): number {
  return radii.length > 0 ? Math.max(...radii) : 0
}

/** CircleNode stretches only topic disks, never capsules. */
export function doubleBubbleTopicWidth(node: DiagramNode): number {
  const ratio = node.style?.nodeShape === 'oval' ? CIRCLE_MAP_OVAL_WIDTH_RATIO : 1
  return (node.style?.size ?? 0) * ratio
}

const COLUMN_CLEARANCE = 8

/** Extra column space for a pill next to a disk, in either order. */
function columnShortfall(topic: DiagramNode, pill: DiagramNode, pillOnRight: boolean): number {
  if (!topic.position || !pill.position || !topic.style?.size || !pill.style?.width) return 0
  const gap = pillOnRight
    ? pill.position.x - (topic.position.x + doubleBubbleTopicWidth(topic))
    : topic.position.x - (pill.position.x + pill.style.width)
  if (gap > 0) return 0
  // Even-length columns straddle the topic. Their bounding boxes can intersect
  // while the round ends still clear one another. Keep those slots in place.
  const roundTopic = !topic.style.nodeShape || topic.style.nodeShape === 'oval'
  const roundPill = !pill.style.nodeShape || pill.style.nodeShape === 'oval'
  if (roundTopic && roundPill && pill.style.height) {
    const topicR = topic.style.size / 2
    const endR = pill.style.height / 2
    const dy = topic.position.y + topicR - (pill.position.y + endR)
    const dx = Math.max(0, gap + topicR + endR)
    if (Math.hypot(dx, dy) > topicR + endR) return 0
  }
  return COLUMN_CLEARANCE - gap
}

/**
 * The nominal columns use text radii. Capsules paint wider than their diameter,
 * and a topic can become an oval after load. Move only columns to the right of
 * an actual collision, keeping the left margin and paired row heights intact.
 */
export function clearDoubleBubbleColumns(nodes: DiagramNode[]): DiagramNode[] {
  const left = nodes.find((node) => node.id === DOUBLE_BUBBLE_LEFT_TOPIC_ID)
  const right = nodes.find((node) => node.id === DOUBLE_BUBBLE_RIGHT_TOPIC_ID)
  if (!left?.position || !right?.position) return nodes
  let leftShift = 0
  let middleShift = 0
  let rightShift = 0
  let outerShift = 0
  for (const node of nodes) {
    const role = readDoubleBubbleRole(node)
    if (role === 'leftDiff') {
      leftShift = Math.max(leftShift, columnShortfall(left, node, false))
    } else if (role === 'similarity') {
      middleShift = Math.max(middleShift, columnShortfall(left, node, true))
      rightShift = Math.max(rightShift, columnShortfall(right, node, false))
    } else if (role === 'rightDiff') {
      outerShift = Math.max(outerShift, columnShortfall(right, node, true))
    }
  }
  middleShift += leftShift
  // There may be no similarities to hold the topics apart.
  const leftEdge = left.position.x + leftShift + doubleBubbleTopicWidth(left)
  rightShift = Math.max(rightShift + middleShift, leftEdge + COLUMN_CLEARANCE - right.position.x)
  outerShift += rightShift
  if (!outerShift) return nodes
  const shifts = { leftDiff: 0, similarity: middleShift, rightDiff: outerShift }
  return nodes.map((node) => {
    const role = readDoubleBubbleRole(node)
    const dx = role ? shifts[role] : node === right ? rightShift : node === left ? leftShift : 0
    if (!dx || !node.position) return node
    return { ...node, position: { ...node.position, x: node.position.x + dx } }
  })
}

/** Layout from per-column radii. Difference columns size independently. */
function computeLayout(
  simCount: number,
  leftDiffCount: number,
  rightDiffCount: number,
  padding: number,
  topicR: number,
  simR: number,
  leftDiffR: number,
  rightDiffR: number
): {
  centerX: number
  centerY: number
  leftDiffX: number
  leftTopicX: number
  simX: number
  rightTopicX: number
  rightDiffX: number
  simVerticalSpacing: number
  diffVerticalSpacing: number
  simCap: { width: number; height: number }
  leftDiffCap: { width: number; height: number }
  rightDiffCap: { width: number; height: number }
  diffSlotHeight: number
} {
  const layout = readDoubleBubbleMapLayout()
  const columnSpacing = layout.columnSpacing
  const leftDiffCap = capsuleFromRadius(leftDiffR)
  const rightDiffCap = capsuleFromRadius(rightDiffR)
  const maxLeftW = leftDiffCount > 0 ? leftDiffCap.width : 0
  const maxRightW = rightDiffCount > 0 ? rightDiffCap.width : 0
  const simCap = capsuleFromRadius(simR)
  const simVerticalSpacing = simCap.height + layout.similarityGap
  // Shared row pitch so an equal-length pair stays on one horizontal center.
  // An empty column contributes no height.
  const diffSlotHeight = Math.max(
    leftDiffCount > 0 ? leftDiffCap.height : 0,
    rightDiffCount > 0 ? rightDiffCap.height : 0
  )
  const diffVerticalSpacing = diffSlotHeight + layout.differenceGap

  const D = simR + 2 * columnSpacing + 2 * topicR
  // Left difference edge sits on `padding` when that column exists.
  // Equal widths match a centered origin; a wider left column stays at x >= padding.
  const centerX = padding + D + maxLeftW
  const simX = centerX
  const leftTopicX = centerX - simR - columnSpacing - topicR
  const rightTopicX = centerX + simR + columnSpacing + topicR
  const leftDiffX = centerX - D
  const rightDiffX = centerX + D + maxRightW

  const simColHeight = simCount > 0 ? (simCount - 1) * simVerticalSpacing + simCap.height : 0
  const maxDiffCount = Math.max(leftDiffCount, rightDiffCount)
  const diffColHeight =
    maxDiffCount > 0 ? (maxDiffCount - 1) * diffVerticalSpacing + diffSlotHeight : 0
  const maxColHeight = Math.max(simColHeight, diffColHeight, topicR * 2)
  const requiredHeight = maxColHeight + padding * 2
  const centerY = requiredHeight / 2

  return {
    centerX,
    centerY,
    leftDiffX,
    leftTopicX,
    simX,
    rightTopicX,
    rightDiffX,
    simVerticalSpacing,
    diffVerticalSpacing,
    simCap,
    leftDiffCap,
    rightDiffCap,
    diffSlotHeight,
  }
}

export interface DoubleBubbleNodeSizes {
  leftTopicR?: number
  rightTopicR?: number
  simRadii?: number[]
  leftDiffRadii?: number[]
  rightDiffRadii?: number[]
}

export interface DoubleBubbleMeasureHint {
  fontSize?: number
  fontWeight?: string
  fontFamily?: string
}

function styleFromMeasureHint(hint: DoubleBubbleMeasureHint | undefined): {
  fontSize?: number
  fontWeight?: 'normal' | 'bold'
  fontFamily?: string
} {
  if (!hint) return {}
  const { fontSize, fontFamily } = hint
  const fontWeight =
    hint.fontWeight === 'bold' || hint.fontWeight === 'normal' ? hint.fontWeight : undefined
  return {
    ...(typeof fontSize === 'number' && Number.isFinite(fontSize) && fontSize > 0
      ? { fontSize }
      : {}),
    ...(fontWeight != null ? { fontWeight } : {}),
    ...(typeof fontFamily === 'string' && fontFamily.trim() ? { fontFamily } : {}),
  }
}

type DoubleBubbleSpecItem = string | { id?: string; text?: string; name?: string }

function normalizeDoubleBubbleItems(raw: unknown): Array<{ id?: string; text: string }> {
  if (!Array.isArray(raw)) return []
  return raw.map((item) => {
    if (typeof item === 'string') return { text: item }
    if (item && typeof item === 'object') {
      const record = item as Exclude<DoubleBubbleSpecItem, string>
      return {
        id: typeof record.id === 'string' ? record.id : undefined,
        text: record.text ?? record.name ?? '',
      }
    }
    return { text: '' }
  })
}

/**
 * Load double bubble map spec into diagram nodes and connections.
 * Uses text-adaptive radii, capsule dimensions, and _doubleBubbleMapNodeSizes for empty nodes.
 */
export function loadDoubleBubbleMapSpec(spec: Record<string, unknown>): SpecLoaderResult {
  const left = (spec.left as string) || (spec.topic1 as string) || ''
  const right = (spec.right as string) || (spec.topic2 as string) || ''
  const similarities = normalizeDoubleBubbleItems(spec.similarities ?? spec.shared)
  const leftDifferences = normalizeDoubleBubbleItems(
    spec.leftDifferences ?? spec.left_differences ?? spec.left_unique
  )
  const rightDifferences = normalizeDoubleBubbleItems(
    spec.rightDifferences ?? spec.right_differences ?? spec.right_unique
  )
  const claimedIds = new Set<string>([DOUBLE_BUBBLE_LEFT_TOPIC_ID, DOUBLE_BUBBLE_RIGHT_TOPIC_ID])

  const sizes = (spec._doubleBubbleMapNodeSizes as DoubleBubbleNodeSizes | undefined) || {}
  const hints =
    (spec._doubleBubbleMeasureHints as Record<string, DoubleBubbleMeasureHint> | undefined) || {}

  const padding = DEFAULT_PADDING

  const leftHint = styleFromMeasureHint(hints[DOUBLE_BUBBLE_LEFT_TOPIC_ID])
  const rightHint = styleFromMeasureHint(hints[DOUBLE_BUBBLE_RIGHT_TOPIC_ID])
  const itemHints = (items: { id?: string }[], stem: string) =>
    items.map(({ id }, i) => styleFromMeasureHint((id && hints[id]) || hints[`${stem}-${i}`]))
  const simHints = itemHints(similarities, 'similarity')
  const leftHints = itemHints(leftDifferences, 'left-diff')
  const rightHints = itemHints(rightDifferences, 'right-diff')

  // Topic radii (text-adaptive; empty uses saved)
  const mirror = readSecondaryMirror(spec)
  const leftSecondary = mirrorString(mirror, 'left')
  const rightSecondary = mirrorString(mirror, 'right')
  const similaritySecondary = mirrorStringList(mirror, 'similarities')
  const leftDiffSecondary = mirrorStringList(mirror, 'left_differences').length
    ? mirrorStringList(mirror, 'left_differences')
    : mirrorStringList(mirror, 'leftDifferences')
  const rightDiffSecondary = mirrorStringList(mirror, 'right_differences').length
    ? mirrorStringList(mirror, 'right_differences')
    : mirrorStringList(mirror, 'rightDifferences')

  const leftTopicR = doubleBubbleRequiredRadius(left, {
    isTopic: true,
    savedRadius: sizes.leftTopicR,
    ...leftHint,
    secondary: leftSecondary,
  })
  const rightTopicR = doubleBubbleRequiredRadius(right, {
    isTopic: true,
    savedRadius: sizes.rightTopicR,
    ...rightHint,
    secondary: rightSecondary,
  })
  const topicR = Math.max(leftTopicR, rightTopicR)

  // Similarity radii → unified simR
  const simRadii = similarities.map((item, i) => {
    return doubleBubbleRequiredRadius(item.text, {
      isTopic: false,
      savedRadius: sizes.simRadii?.[i],
      ...simHints[i],
      secondary: similaritySecondary[i],
    })
  })
  const simR = simRadii.length > 0 ? Math.max(...simRadii) : 30

  // Each difference column uses its own longest label. The other side does not stretch it.
  const leftDiffRadii = leftDifferences.map((item, i) => {
    return doubleBubbleRequiredRadius(item.text, {
      isTopic: false,
      savedRadius: sizes.leftDiffRadii?.[i],
      ...leftHints[i],
      secondary: leftDiffSecondary[i],
    })
  })
  const rightDiffRadii = rightDifferences.map((item, i) => {
    return doubleBubbleRequiredRadius(item.text, {
      isTopic: false,
      savedRadius: sizes.rightDiffRadii?.[i],
      ...rightHints[i],
      secondary: rightDiffSecondary[i],
    })
  })
  const leftDiffR = columnRadius(leftDiffRadii)
  const rightDiffR = columnRadius(rightDiffRadii)

  const layout = computeLayout(
    similarities.length,
    leftDifferences.length,
    rightDifferences.length,
    padding,
    topicR,
    simR,
    leftDiffR,
    rightDiffR
  )

  const nodes: DiagramNode[] = []
  const connections: Connection[] = []

  // Left topic (circle)
  nodes.push({
    id: DOUBLE_BUBBLE_LEFT_TOPIC_ID,
    text: left,
    ...(leftSecondary ? { textSecondary: leftSecondary } : {}),
    type: 'topic',
    position: { x: layout.leftTopicX - topicR, y: layout.centerY - topicR },
    style: { size: topicR * 2, noWrap: true, ...leftHint },
  })

  // Right topic (circle)
  nodes.push({
    id: DOUBLE_BUBBLE_RIGHT_TOPIC_ID,
    text: right,
    ...(rightSecondary ? { textSecondary: rightSecondary } : {}),
    type: 'topic',
    position: { x: layout.rightTopicX - topicR, y: layout.centerY - topicR },
    style: { size: topicR * 2, noWrap: true, ...rightHint },
  })

  // Similarities (capsules)
  const simStartY = columnAnchorY(
    similarities.length,
    layout.centerY,
    layout.simVerticalSpacing,
    layout.simCap.height
  )
  similarities.forEach((sim, index) => {
    const cy = simStartY + index * layout.simVerticalSpacing
    const simId = takeDoubleBubbleMapStableId(claimedIds, sim.id)
    nodes.push({
      id: simId,
      text: sim.text,
      ...(similaritySecondary[index] ? { textSecondary: similaritySecondary[index] } : {}),
      type: 'bubble',
      position: {
        x: layout.simX - layout.simCap.width / 2,
        y: cy - layout.simCap.height / 2,
      },
      data: stampDoubleBubbleData('similarity', index, {
        [DOUBLE_BUBBLE_UID_DATA_KEY]: simId,
      }),
      style: {
        width: layout.simCap.width,
        height: layout.simCap.height,
        size: simR * 2,
        noWrap: true,
        ...simHints[index],
      },
    })
    const similarityStroke = MIND_MAP_RAINBOW_TOPIC_COLORS.topicBorderColor
    connections.push(
      {
        id: `edge-${DOUBLE_BUBBLE_LEFT_TOPIC_ID}-${simId}`,
        source: DOUBLE_BUBBLE_LEFT_TOPIC_ID,
        target: simId,
        edgeType: 'curved',
        sourcePosition: 'right',
        targetPosition: 'left',
        sourceHandle: 'right',
        targetHandle: 'left',
        style: { strokeColor: similarityStroke },
      },
      {
        id: `edge-${DOUBLE_BUBBLE_RIGHT_TOPIC_ID}-${simId}`,
        source: DOUBLE_BUBBLE_RIGHT_TOPIC_ID,
        target: simId,
        edgeType: 'curved',
        sourcePosition: 'left',
        targetPosition: 'right',
        sourceHandle: 'left',
        targetHandle: 'right',
        style: { strokeColor: similarityStroke },
      }
    )
  })

  // Each difference column centers on its own count so a shorter side
  // does not stay pinned to the top of the taller side.
  const leftDiffStartY = columnAnchorY(
    leftDifferences.length,
    layout.centerY,
    layout.diffVerticalSpacing,
    layout.diffSlotHeight
  )
  const rightDiffStartY = columnAnchorY(
    rightDifferences.length,
    layout.centerY,
    layout.diffVerticalSpacing,
    layout.diffSlotHeight
  )

  leftDifferences.forEach((diff, index) => {
    const cy = leftDiffStartY + index * layout.diffVerticalSpacing
    const leftGloss = leftDiffSecondary[index]
    const pairColor = thinkingMapStampedBranchColor(index)
    const leftId = takeDoubleBubbleMapStableId(claimedIds, diff.id)
    nodes.push({
      id: leftId,
      text: diff.text,
      ...(leftGloss ? { textSecondary: leftGloss } : {}),
      type: 'bubble',
      position: {
        x: layout.leftDiffX - layout.leftDiffCap.width,
        y: cy - layout.leftDiffCap.height / 2,
      },
      data: stampDoubleBubbleData('leftDiff', index, {
        [DOUBLE_BUBBLE_UID_DATA_KEY]: leftId,
      }),
      style: {
        width: layout.leftDiffCap.width,
        height: layout.leftDiffCap.height,
        size: leftDiffR * 2,
        noWrap: true,
        backgroundColor: pairColor.fill,
        borderColor: pairColor.border,
        ...leftHints[index],
      },
    })
    connections.push({
      id: `edge-${DOUBLE_BUBBLE_LEFT_TOPIC_ID}-${leftId}`,
      source: DOUBLE_BUBBLE_LEFT_TOPIC_ID,
      target: leftId,
      edgeType: 'curved',
      sourcePosition: 'left',
      targetPosition: 'right',
      sourceHandle: 'left',
      targetHandle: 'right',
      style: { strokeColor: pairColor.border },
    })
  })

  rightDifferences.forEach((diff, index) => {
    const cy = rightDiffStartY + index * layout.diffVerticalSpacing
    const rightGloss = rightDiffSecondary[index]
    const pairColor = thinkingMapStampedBranchColor(index)
    const rightId = takeDoubleBubbleMapStableId(claimedIds, diff.id)
    nodes.push({
      id: rightId,
      text: diff.text,
      ...(rightGloss ? { textSecondary: rightGloss } : {}),
      type: 'bubble',
      position: {
        x: layout.rightDiffX - layout.rightDiffCap.width,
        y: cy - layout.rightDiffCap.height / 2,
      },
      data: stampDoubleBubbleData('rightDiff', index, {
        [DOUBLE_BUBBLE_UID_DATA_KEY]: rightId,
      }),
      style: {
        width: layout.rightDiffCap.width,
        height: layout.rightDiffCap.height,
        size: rightDiffR * 2,
        noWrap: true,
        backgroundColor: pairColor.fill,
        borderColor: pairColor.border,
        ...rightHints[index],
      },
    })
    connections.push({
      id: `edge-${DOUBLE_BUBBLE_RIGHT_TOPIC_ID}-${rightId}`,
      source: DOUBLE_BUBBLE_RIGHT_TOPIC_ID,
      target: rightId,
      edgeType: 'curved',
      sourcePosition: 'right',
      targetPosition: 'left',
      sourceHandle: 'right',
      targetHandle: 'left',
      style: { strokeColor: pairColor.border },
    })
  })

  return { nodes: clearDoubleBubbleColumns(nodes), connections }
}

/** Radius of the label with a leading icon, matching a typed emoji. */
function doubleBubbleNodeRadius(node: DiagramNode, adornments: MindMapAdornmentsByPath): number {
  const text = textWithIconAdornment(learningSheetLayoutText(node), adornments[node.id])
  const secondary = learningSheetLayoutSecondary(node)
  const isTopic =
    node.id === DOUBLE_BUBBLE_LEFT_TOPIC_ID || node.id === DOUBLE_BUBBLE_RIGHT_TOPIC_ID
  return doubleBubbleRequiredRadius(text, {
    isTopic,
    savedRadius: (node.style?.size ?? 0) / 2,
    ...styleFromMeasureHint(node.style),
    secondary,
  })
}

function nodesByIndex(list: DiagramNode[]): DiagramNode[] {
  return [...list].sort((a, b) => readDoubleBubbleIndex(a) - readDoubleBubbleIndex(b))
}

/**
 * Grow double-bubble disks when an icon is part of the label.
 * Columns stay put when the current radius already fits that string.
 */
export function expandDoubleBubbleNodesForIcons(
  nodes: DiagramNode[],
  adornments: MindMapAdornmentsByPath = {}
): DiagramNode[] {
  if (!nodes.some((node) => (adornments[node.id]?.icon ?? '').trim())) return nodes
  return resizeDoubleBubbleLabels(nodes, adornments)
}

/** Restack from current labels and the live column / gap / capsule knobs. */
export function relayoutDoubleBubbleMap(
  nodes: DiagramNode[],
  adornments: MindMapAdornmentsByPath = {}
): DiagramNode[] {
  const resized = resizeDoubleBubbleLabels(nodes)
  return expandDoubleBubbleNodesForIcons(resized, adornments)
}

/** A label edit can shrink a column. An icon overlay can only expand its base layout. */
export function resizeDoubleBubbleLabels(
  nodes: DiagramNode[],
  iconOverlay?: MindMapAdornmentsByPath
): DiagramNode[] {
  const leftTopic = nodes.find((node) => node.id === DOUBLE_BUBBLE_LEFT_TOPIC_ID)
  const rightTopic = nodes.find((node) => node.id === DOUBLE_BUBBLE_RIGHT_TOPIC_ID)
  if (!leftTopic || !rightTopic) return nodes
  const similarities = nodesByIndex(
    nodes.filter((node) => readDoubleBubbleRole(node) === 'similarity')
  )
  const leftDiffs = nodesByIndex(nodes.filter((node) => readDoubleBubbleRole(node) === 'leftDiff'))
  const rightDiffs = nodesByIndex(
    nodes.filter((node) => readDoubleBubbleRole(node) === 'rightDiff')
  )

  const halfSize = (node: DiagramNode): number => (node.style?.size ?? 0) / 2
  const radius = (node: DiagramNode): number => {
    const measured = doubleBubbleNodeRadius(node, iconOverlay ?? {})
    return iconOverlay ? Math.max(measured, halfSize(node)) : measured
  }
  const topicR = Math.max(radius(leftTopic), radius(rightTopic))
  const simR = similarities.length > 0 ? Math.max(...similarities.map(radius)) : 30
  const leftDiffR = columnRadius(leftDiffs.map(radius))
  const rightDiffR = columnRadius(rightDiffs.map(radius))

  const columnHalf = (list: DiagramNode[]): number =>
    list.reduce((max, node) => Math.max(max, halfSize(node)), 0)
  const fits =
    topicR <= Math.max(halfSize(leftTopic), halfSize(rightTopic)) + 0.5 &&
    simR <= columnHalf(similarities) + 0.5 &&
    leftDiffR <= columnHalf(leftDiffs) + 0.5 &&
    rightDiffR <= columnHalf(rightDiffs) + 0.5
  if (iconOverlay && fits) return nodes

  const layout = computeLayout(
    similarities.length,
    leftDiffs.length,
    rightDiffs.length,
    DEFAULT_PADDING,
    topicR,
    simR,
    leftDiffR,
    rightDiffR
  )
  const placed = new Map<string, Pick<DiagramNode, 'position' | 'style'>>()
  const place = (node: DiagramNode, x: number, y: number, style: DiagramNode['style']): void => {
    placed.set(node.id, { position: { x, y }, style })
  }

  place(leftTopic, layout.leftTopicX - topicR, layout.centerY - topicR, {
    ...leftTopic.style,
    size: topicR * 2,
    noWrap: true,
  })
  place(rightTopic, layout.rightTopicX - topicR, layout.centerY - topicR, {
    ...rightTopic.style,
    size: topicR * 2,
    noWrap: true,
  })

  const simStartY = columnAnchorY(
    similarities.length,
    layout.centerY,
    layout.simVerticalSpacing,
    layout.simCap.height
  )
  similarities.forEach((node, index) => {
    const cy = simStartY + index * layout.simVerticalSpacing
    place(node, layout.simX - layout.simCap.width / 2, cy - layout.simCap.height / 2, {
      ...node.style,
      width: layout.simCap.width,
      height: layout.simCap.height,
      size: simR * 2,
      noWrap: true,
    })
  })

  const leftDiffStartY = columnAnchorY(
    leftDiffs.length,
    layout.centerY,
    layout.diffVerticalSpacing,
    layout.diffSlotHeight
  )
  const rightDiffStartY = columnAnchorY(
    rightDiffs.length,
    layout.centerY,
    layout.diffVerticalSpacing,
    layout.diffSlotHeight
  )
  leftDiffs.forEach((node, index) => {
    const cy = leftDiffStartY + index * layout.diffVerticalSpacing
    place(node, layout.leftDiffX - layout.leftDiffCap.width, cy - layout.leftDiffCap.height / 2, {
      ...node.style,
      width: layout.leftDiffCap.width,
      height: layout.leftDiffCap.height,
      size: leftDiffR * 2,
      noWrap: true,
    })
  })
  rightDiffs.forEach((node, index) => {
    const cy = rightDiffStartY + index * layout.diffVerticalSpacing
    place(
      node,
      layout.rightDiffX - layout.rightDiffCap.width,
      cy - layout.rightDiffCap.height / 2,
      {
        ...node.style,
        width: layout.rightDiffCap.width,
        height: layout.rightDiffCap.height,
        size: rightDiffR * 2,
        noWrap: true,
      }
    )
  })

  const resized = nodes.map((node) => {
    const next = placed.get(node.id)
    if (!next) return node
    return { ...node, position: next.position, style: next.style }
  })
  return iconOverlay ? resized : clearDoubleBubbleColumns(resized)
}
