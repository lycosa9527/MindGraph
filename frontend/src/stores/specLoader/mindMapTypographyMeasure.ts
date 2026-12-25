/**
 * Mind-map DOM measurements when node style overrides font size/family/weight.
 * Used by learning-sheet hidden nodes and custom-styled branches.
 */
import { MIND_MAP_GEOMETRY, mindMapBranchFontSize } from '@/config/mindMapGeometry'
import {
  mindMapLayoutHorizontalExtra,
  readMindMapLayoutForMeasure,
} from '@/config/mindMapLayoutOverrides'
import type { NodeStyle } from '@/types'
import { measureMindMapBranchPaintedBlockPx } from '@/utils/mindMapTextWrap'
import type { NodeShape } from '@/utils/nodeShapeStyle'

import { measurePaintedTopicBlock } from './mindMapMeasurements'
import {
  diagramLabelLikelyNeedsRenderedMeasure,
  measureRenderedDiagramLabelHeight,
  measureTextDimensions,
  measureTextWidth,
} from './textMeasurement'

export type MindMapMeasureTypography = Pick<
  NodeStyle,
  'fontSize' | 'fontWeight' | 'fontFamily' | 'nodeShape'
>

function resolveBranchFontSize(
  nodeId: string | undefined,
  typography?: MindMapMeasureTypography
): number {
  const custom = typography?.fontSize
  if (custom != null) {
    const n = typeof custom === 'number' ? custom : parseFloat(String(custom))
    if (Number.isFinite(n) && n > 0) return n
  }
  return mindMapBranchFontSize(nodeId)
}

function resolveTopicFontSize(typography?: MindMapMeasureTypography): number {
  const custom = typography?.fontSize
  if (custom != null) {
    const n = typeof custom === 'number' ? custom : parseFloat(String(custom))
    if (Number.isFinite(n) && n > 0) return n
  }
  return MIND_MAP_GEOMETRY.topicFontSize
}

function resolveMeasureFontWeight(
  typography: MindMapMeasureTypography | undefined,
  fallback: string
): string {
  if (typography?.fontWeight != null) return String(typography.fontWeight)
  return fallback
}

function measureOpts(typography?: MindMapMeasureTypography, fontWeight = 'normal') {
  return {
    fontWeight: resolveMeasureFontWeight(typography, fontWeight),
    fontFamily: typography?.fontFamily,
  }
}

const TOPIC_CJK_REGEX =
  /[\u4E00-\u9FFF\u3400-\u4DBF\uF900-\uFAFF\u3040-\u309F\u30A0-\u30FF\uAC00-\uD7AF]/g

export function hasCustomMindMapTypography(typography?: MindMapMeasureTypography): boolean {
  return Boolean(typography?.fontSize ?? typography?.fontFamily ?? typography?.fontWeight)
}

export function resolveShapeFromMeasureStyle(
  typography?: MindMapMeasureTypography,
  shape?: NodeShape | null
): NodeShape {
  return shape ?? typography?.nodeShape ?? 'rounded'
}

export function estimateNodeWidthWithTypography(
  text: string,
  nodeId?: string,
  typography?: MindMapMeasureTypography,
  shape?: NodeShape | null
): number {
  const layout = readMindMapLayoutForMeasure()
  if (!text) return layout.minWidth
  const branchFontSize = resolveBranchFontSize(nodeId, typography)
  const nodeHorizontalExtra = mindMapLayoutHorizontalExtra(
    resolveShapeFromMeasureStyle(typography, shape),
    layout
  )
  const minNodeWidth = layout.minWidth
  const weight = resolveMeasureFontWeight(typography, 'normal')

  const block = measureMindMapBranchPaintedBlockPx(text, branchFontSize, {
    fontWeight: weight,
    fontFamily: typography?.fontFamily,
  })
  return Math.max(minNodeWidth, block.width + nodeHorizontalExtra)
}

export function estimateTopicNodeWidthWithTypography(
  text: string,
  typography?: MindMapMeasureTypography,
  shape?: NodeShape | null
): number {
  const layout = readMindMapLayoutForMeasure()
  if (!text) return layout.minWidth
  const topicFontSize = resolveTopicFontSize(typography)
  const topicHorizontalExtra = mindMapLayoutHorizontalExtra(
    resolveShapeFromMeasureStyle(typography, shape),
    layout
  )
  const minTopicWidth = layout.minWidth
  const fontWeight = resolveMeasureFontWeight(typography, 'bold')
  const topicWrap = layout.topicWrap

  if (typeof document === 'undefined') {
    const cjkMatches = text.match(TOPIC_CJK_REGEX)
    const cjkCount = cjkMatches ? cjkMatches.length : 0
    const otherCount = text.length - cjkCount
    const rawWidth = cjkCount * 19 + otherCount * 11
    return Math.max(minTopicWidth, Math.min(rawWidth, topicWrap) + topicHorizontalExtra)
  }

  const painted = measurePaintedTopicBlock(text, topicFontSize, fontWeight, typography?.fontFamily)
  if (painted) return Math.max(minTopicWidth, painted.width + topicHorizontalExtra)

  const fullWidth = measureTextWidth(text, topicFontSize, measureOpts(typography, fontWeight))
  const effectiveTextWidth = fullWidth > topicWrap ? topicWrap : fullWidth

  return Math.max(minTopicWidth, effectiveTextWidth + topicHorizontalExtra)
}

export function estimateTopicNodeHeightWithTypography(
  text: string,
  typography?: MindMapMeasureTypography
): number {
  const layout = readMindMapLayoutForMeasure()
  if (!text) return layout.minHeight
  const topicFontSize = resolveTopicFontSize(typography)
  const fontWeight = resolveMeasureFontWeight(typography, 'bold')
  const paddingY = layout.paddingY * 2
  const borderY = MIND_MAP_GEOMETRY.borderWidth * 2
  const painted = diagramLabelLikelyNeedsRenderedMeasure(text)
    ? null
    : measurePaintedTopicBlock(text, topicFontSize, fontWeight, typography?.fontFamily)
  if (painted) {
    return Math.max(layout.minHeight, Math.round(painted.height + paddingY + borderY))
  }
  if (diagramLabelLikelyNeedsRenderedMeasure(text)) {
    const contentH = measureRenderedDiagramLabelHeight(text, topicFontSize, layout.topicWrap, {
      fontWeight,
      fontFamily: typography?.fontFamily,
    })
    return Math.max(layout.minHeight, Math.ceil(contentH + paddingY + borderY))
  }

  const { height: textHeight } = measureTextDimensions(text, topicFontSize, {
    fontWeight,
    fontFamily: typography?.fontFamily,
    maxWidth: layout.topicWrap,
    paddingX: 0,
    paddingY: 0,
  })
  const lineHeight = Math.ceil(topicFontSize * 1.25)
  const numLines = Math.max(1, Math.ceil(textHeight / lineHeight))
  return Math.max(layout.minHeight, numLines * lineHeight + paddingY + borderY)
}
