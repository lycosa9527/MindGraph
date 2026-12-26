/**
 * Mind-map node size estimation — legacy vs v2 canvas modes.
 */
import { BRANCH_NODE_HEIGHT } from '@/composables/diagrams/layoutConfig'
import { MIND_MAP_GEOMETRY, mindMapBranchFontSize } from '@/config/mindMapGeometry'
import {
  computeMindMapLayoutUnderlineBoxMetrics,
  mindMapLayoutHorizontalExtra,
  mindMapLayoutUnderlineVerticalExtra,
  mindMapUnderlineStrokeWidth,
  readMindMapLayoutForMeasure,
} from '@/config/mindMapLayoutOverrides'
import { MIND_MAP_LEGACY_GEOMETRY } from '@/config/mindMapLegacyGeometry'
import { BILINGUAL_SECONDARY_LINE_HEIGHT, secondaryFontSize } from '@/diagramBilingual/measure'
import { diagramPaintFontFamily } from '@/fonts/diagramCanvasFonts'
import type { MindMapCanvasMode } from '@/stores/ui'
import {
  MIND_MAP_TEXT_LINE_HEIGHT,
  MIND_MAP_UNDERLINE_TEXT_LINE_HEIGHT,
  estimateMindMapNumberedContentWidthPx,
  measureMindMapBranchPaintedBlockPx,
  measureMindMapLabelWidthPx,
  measureMindMapNumberPrefixAdvancePx,
  measureThinkingMapLabelBlockPx,
  resolveMindMapBranchBodyMaxWidthPx,
  resolveMindMapTopicTextMaxWidthPx,
} from '@/utils/mindMapTextWrap'
import type { NodeShape } from '@/utils/nodeShapeStyle'

import {
  diagramLabelLikelyNeedsRenderedMeasure,
  measureCssWrappedBlockPx,
  measureRenderedDiagramLabelHeight,
  measureTextDimensions,
  measureTextWidth,
} from './textMeasurement'
import { computeScriptAwareMaxWidth } from './textMeasurementFallback'

export type MindMapNumberedFont = {
  fontSize?: number
  fontWeight?: string
  fontFamily?: string
}

function resolveNumberedFontSize(nodeId: string | undefined, font?: MindMapNumberedFont): number {
  const custom = font?.fontSize
  if (custom != null && Number.isFinite(custom) && custom > 0) return custom
  return mindMapBranchFontSize(nodeId)
}

/** Layout estimate shape — oval uses wider horizontal padding than rounded/rectangle. */
export function resolveMindMapMeasureShape(shape?: NodeShape | null): NodeShape {
  return shape ?? 'rounded'
}

const BRANCH_BASE_MAX_TEXT_WIDTH = 200
const BALANCE_PADDING = 5
const TOPIC_CJK_REGEX =
  /[\u4E00-\u9FFF\u3400-\u4DBF\uF900-\uFAFF\u3040-\u309F\u30A0-\u30FF\uAC00-\uD7AF]/g
const TOPIC_BASE_MAX_TEXT_WIDTH = 300

function computeBalancedMaxWidth(
  text: string,
  wrapThreshold: number,
  baseCap: number,
  fontSize: number,
  fontWeight = 'normal'
): number {
  if (typeof document === 'undefined') return wrapThreshold
  const tw = measureTextWidth(text, fontSize, { fontWeight })
  if (tw <= wrapThreshold) return wrapThreshold
  const numLines = Math.ceil(tw / baseCap)
  return Math.min(Math.ceil(tw / numLines) + BALANCE_PADDING, baseCap)
}

function resolveCanvasMode(mode?: MindMapCanvasMode): MindMapCanvasMode {
  return mode === 'legacy' ? 'legacy' : 'v2'
}

export function estimateNodeWidthForCanvasMode(
  text: string,
  nodeId?: string,
  mode?: MindMapCanvasMode,
  shape?: NodeShape | null,
  fontSize?: number
): number {
  const canvasMode = resolveCanvasMode(mode)
  if (canvasMode === 'legacy') {
    const legacy = MIND_MAP_LEGACY_GEOMETRY
    if (!text) return legacy.minNodeWidth
    if (typeof document === 'undefined') {
      return Math.max(legacy.minNodeWidth, text.length * 9 + legacy.nodeHorizontalExtra)
    }
    const fullWidth = measureTextWidth(text, legacy.branchFontSize)
    const wrapThreshold = computeScriptAwareMaxWidth(text, BRANCH_BASE_MAX_TEXT_WIDTH)
    let effectiveTextWidth = fullWidth
    if (fullWidth > wrapThreshold) {
      const numLines = Math.ceil(fullWidth / BRANCH_BASE_MAX_TEXT_WIDTH)
      effectiveTextWidth = Math.ceil(fullWidth / numLines) + BALANCE_PADDING
      effectiveTextWidth = Math.min(effectiveTextWidth, BRANCH_BASE_MAX_TEXT_WIDTH)
    }
    return Math.max(legacy.minNodeWidth, effectiveTextWidth + legacy.nodeHorizontalExtra)
  }

  const layout = readMindMapLayoutForMeasure()
  if (!text) return layout.minWidth
  const branchFontSize = fontSize ?? mindMapBranchFontSize(nodeId)
  const nodeHorizontalExtra = mindMapLayoutHorizontalExtra(
    resolveMindMapMeasureShape(shape),
    layout
  )
  const minNodeWidth = layout.minWidth

  const block = measureMindMapBranchPaintedBlockPx(text, branchFontSize)
  return Math.max(minNodeWidth, block.width + nodeHorizontalExtra)
}

/** Use the body's actual wrap budget, including prefix chrome, in both layout passes. */
function branchTextHeight(
  text: string,
  prefix: string,
  fontSize: number,
  font: MindMapNumberedFont | undefined,
  underline: boolean
): number {
  if (!text) return fontSize
  const options = {
    fontWeight: font?.fontWeight,
    fontFamily: font?.fontFamily ?? MIND_MAP_GEOMETRY.fontFamily,
  }
  const maxWidth = resolveMindMapBranchBodyMaxWidthPx(text, prefix, fontSize, options)
  const lineHeight = underline ? MIND_MAP_UNDERLINE_TEXT_LINE_HEIGHT : MIND_MAP_TEXT_LINE_HEIGHT
  if (typeof document !== 'undefined') {
    if (diagramLabelLikelyNeedsRenderedMeasure(text)) {
      const height = measureRenderedDiagramLabelHeight(text, fontSize, maxWidth, options)
      if (height > 0) return height
    } else {
      const { height } = measureTextDimensions(text, fontSize, {
        ...options,
        maxWidth,
        paddingX: 0,
        paddingY: 0,
      })
      if (height > 0) return height * (lineHeight / MIND_MAP_TEXT_LINE_HEIGHT)
    }
  }
  // A detached canvas or headless export can report a zero-height DOM box.
  const { lineCount } = measureThinkingMapLabelBlockPx(
    text,
    fontSize,
    readMindMapLayoutForMeasure().branchWrap,
    {
      ...options,
      columnCeiling: maxWidth,
    }
  )
  return lineCount * fontSize * lineHeight
}

/** Full underline box metrics — height and line midline offset from the same text measure. */
export function measureMindMapUnderlineBoxMetrics(
  text: string,
  nodeId?: string,
  font?: MindMapNumberedFont,
  prefix = ''
): { textBlockHeight: number; totalHeight: number; lineMidlineOffsetFromTop: number } {
  const extra = mindMapLayoutUnderlineVerticalExtra()
  const branchFontSize = resolveNumberedFontSize(nodeId, font)
  const minTextHeight = branchFontSize
  const textBlockHeight = Math.max(
    minTextHeight,
    branchTextHeight(text.trim(), prefix, branchFontSize, font, true)
  )
  const { totalHeight: rawTotalHeight } = computeMindMapLayoutUnderlineBoxMetrics(textBlockHeight)
  const minHeight = branchFontSize + extra
  const totalHeight = Math.max(minHeight, Math.ceil(rawTotalHeight))
  return {
    textBlockHeight,
    totalHeight,
    lineMidlineOffsetFromTop: totalHeight - mindMapUnderlineStrokeWidth() / 2,
  }
}

export function measureBranchNodeHeightForCanvasMode(
  text: string,
  nodeId?: string,
  mode?: MindMapCanvasMode,
  font?: MindMapNumberedFont,
  prefix = ''
): number {
  const canvasMode = resolveCanvasMode(mode)
  if (canvasMode === 'legacy') {
    const legacy = MIND_MAP_LEGACY_GEOMETRY
    if (!text) return BRANCH_NODE_HEIGHT
    const wrapThreshold = computeScriptAwareMaxWidth(text, BRANCH_BASE_MAX_TEXT_WIDTH)
    const maxTextWidth = computeBalancedMaxWidth(
      text,
      wrapThreshold,
      BRANCH_BASE_MAX_TEXT_WIDTH,
      legacy.branchFontSize
    )
    if (diagramLabelLikelyNeedsRenderedMeasure(text)) {
      const contentH = measureRenderedDiagramLabelHeight(text, legacy.branchFontSize, maxTextWidth)
      return Math.max(
        BRANCH_NODE_HEIGHT,
        Math.ceil(contentH + legacy.branchPaddingY + legacy.branchBorderY)
      )
    }
    const { height: textHeight } = measureTextDimensions(text, legacy.branchFontSize, {
      maxWidth: maxTextWidth,
      paddingX: 0,
      paddingY: 0,
    })
    return Math.max(BRANCH_NODE_HEIGHT, textHeight + legacy.branchPaddingY + legacy.branchBorderY)
  }

  const layout = readMindMapLayoutForMeasure()
  if (!text) return layout.minHeight
  const branchFontSize = resolveNumberedFontSize(nodeId, font)
  const branchPaddingY = layout.paddingY * 2
  const branchBorderY = MIND_MAP_GEOMETRY.borderWidth * 2
  const height = branchTextHeight(text.trim(), prefix, branchFontSize, font, false)
  return Math.max(layout.minHeight, Math.ceil(height + branchPaddingY + branchBorderY))
}

export function estimateTopicNodeWidthForCanvasMode(
  text: string,
  mode?: MindMapCanvasMode,
  shape?: NodeShape | null
): number {
  const canvasMode = resolveCanvasMode(mode)
  if (canvasMode === 'legacy') {
    const legacy = MIND_MAP_LEGACY_GEOMETRY
    if (!text) return legacy.topicMinWidth
    if (typeof document === 'undefined') {
      const cjkMatches = text.match(TOPIC_CJK_REGEX)
      const cjkCount = cjkMatches ? cjkMatches.length : 0
      const otherCount = text.length - cjkCount
      const rawWidth = cjkCount * 19 + otherCount * 11
      return Math.max(
        legacy.topicMinWidth,
        Math.min(rawWidth, TOPIC_BASE_MAX_TEXT_WIDTH) + legacy.topicPaddingX + legacy.topicBorderX
      )
    }
    const fullWidth = measureTextWidth(text, legacy.topicFontSize, { fontWeight: 'bold' })
    let effectiveTextWidth = fullWidth
    if (fullWidth > TOPIC_BASE_MAX_TEXT_WIDTH) {
      const numLines = Math.ceil(fullWidth / TOPIC_BASE_MAX_TEXT_WIDTH)
      effectiveTextWidth = Math.ceil(fullWidth / numLines) + BALANCE_PADDING
      effectiveTextWidth = Math.min(effectiveTextWidth, TOPIC_BASE_MAX_TEXT_WIDTH)
    }
    return Math.max(
      legacy.topicMinWidth,
      effectiveTextWidth + legacy.topicPaddingX + legacy.topicBorderX
    )
  }

  const layout = readMindMapLayoutForMeasure()
  if (!text) return layout.minWidth
  const topicFontSize = MIND_MAP_GEOMETRY.topicFontSize
  const topicHorizontalExtra = mindMapLayoutHorizontalExtra(
    resolveMindMapMeasureShape(shape),
    layout
  )
  const minTopicWidth = layout.minWidth
  const topicWrap = layout.topicWrap

  if (typeof document === 'undefined') {
    const cjkMatches = text.match(TOPIC_CJK_REGEX)
    const cjkCount = cjkMatches ? cjkMatches.length : 0
    const otherCount = text.length - cjkCount
    const rawWidth = cjkCount * 19 + otherCount * 11
    return Math.max(minTopicWidth, Math.min(rawWidth, topicWrap) + topicHorizontalExtra)
  }

  const painted = measurePaintedTopicBlock(text, topicFontSize, 'bold')
  if (painted) return Math.max(minTopicWidth, painted.width + topicHorizontalExtra)

  const fullWidth = measureTextWidth(text, topicFontSize, { fontWeight: 'bold' })
  let effectiveTextWidth = fullWidth
  if (fullWidth > topicWrap) {
    const numLines = Math.ceil(fullWidth / topicWrap)
    effectiveTextWidth = Math.ceil(fullWidth / numLines) + BALANCE_PADDING
    effectiveTextWidth = Math.min(effectiveTextWidth, topicWrap)
  }

  return Math.max(minTopicWidth, effectiveTextWidth + topicHorizontalExtra)
}

/**
 * Topic text block as the topic node paints it: a 300px column with
 * balanced lines. Balance shortens the lines, not the box, so a wrapped
 * topic is the full column wide. Null outside a real browser.
 */
export function measurePaintedTopicBlock(
  text: string,
  fontSize: number,
  fontWeight: string,
  fontFamily?: string
): { width: number; height: number } | null {
  const painted = measureCssWrappedBlockPx(
    text,
    fontSize,
    readMindMapLayoutForMeasure().topicWrap,
    {
      fontWeight,
      fontFamily: diagramPaintFontFamily(fontFamily, MIND_MAP_GEOMETRY.fontFamily),
    }
  )
  if (!painted) return null
  const lineHeightPx = fontSize * MIND_MAP_TEXT_LINE_HEIGHT
  const lines = Math.max(1, Math.round(painted.height / lineHeightPx) || 1)
  return { width: painted.width, height: lines * lineHeightPx }
}

export function estimateTopicNodeHeightForCanvasMode(
  text: string,
  mode?: MindMapCanvasMode
): number {
  const canvasMode = resolveCanvasMode(mode)
  if (canvasMode === 'legacy') {
    const legacy = MIND_MAP_LEGACY_GEOMETRY
    if (!text) return legacy.topicMinHeight
    const maxTextWidth = computeBalancedMaxWidth(
      text,
      TOPIC_BASE_MAX_TEXT_WIDTH,
      TOPIC_BASE_MAX_TEXT_WIDTH,
      legacy.topicFontSize,
      'bold'
    )
    const paddingY = legacy.branchPaddingY
    const borderY = legacy.branchBorderY

    if (diagramLabelLikelyNeedsRenderedMeasure(text)) {
      const contentH = measureRenderedDiagramLabelHeight(text, legacy.topicFontSize, maxTextWidth, {
        fontWeight: 'bold',
      })
      return Math.max(legacy.topicMinHeight, Math.ceil(contentH + paddingY + borderY))
    }

    const { height: textHeight } = measureTextDimensions(text, legacy.topicFontSize, {
      fontWeight: 'bold',
      maxWidth: maxTextWidth,
      paddingX: 0,
      paddingY: 0,
    })
    const numLines = Math.max(1, Math.ceil(textHeight / legacy.topicLineHeight))
    return Math.max(legacy.topicMinHeight, numLines * legacy.topicLineHeight + paddingY + borderY)
  }

  const layout = readMindMapLayoutForMeasure()
  if (!text) return layout.minHeight
  const topicFontSize = MIND_MAP_GEOMETRY.topicFontSize
  const paddingY = layout.paddingY * 2
  const borderY = MIND_MAP_GEOMETRY.borderWidth * 2
  const painted = diagramLabelLikelyNeedsRenderedMeasure(text)
    ? null
    : measurePaintedTopicBlock(text, topicFontSize, 'bold')
  if (painted) {
    return Math.max(layout.minHeight, Math.round(painted.height + paddingY + borderY))
  }
  const maxTextWidth = computeBalancedMaxWidth(
    text,
    layout.topicWrap,
    layout.topicWrap,
    topicFontSize,
    'bold'
  )

  if (diagramLabelLikelyNeedsRenderedMeasure(text)) {
    const contentH = measureRenderedDiagramLabelHeight(text, topicFontSize, maxTextWidth, {
      fontWeight: 'bold',
    })
    return Math.max(layout.minHeight, Math.ceil(contentH + paddingY + borderY))
  }

  const { height: textHeight } = measureTextDimensions(text, topicFontSize, {
    fontWeight: 'bold',
    maxWidth: maxTextWidth,
    paddingX: 0,
    paddingY: 0,
  })
  const lineHeight = 20
  const numLines = Math.max(1, Math.ceil(textHeight / lineHeight))
  return Math.max(layout.minHeight, numLines * lineHeight + paddingY + borderY)
}

/** Box width for prefix chrome + body. Empty prefix uses the un-numbered v2 estimate. */
export function estimateNumberedBranchBoxWidth(
  label: string,
  prefix: string,
  nodeId?: string,
  shape?: NodeShape | null,
  font?: MindMapNumberedFont
): number {
  if (!prefix) {
    return estimateNodeWidthForCanvasMode(label, nodeId, 'v2', shape, font?.fontSize)
  }
  const fontSize = resolveNumberedFontSize(nodeId, font)
  const content = estimateMindMapNumberedContentWidthPx(label, prefix, fontSize, {
    fontWeight: font?.fontWeight ?? 'normal',
    fontFamily: font?.fontFamily,
  })
  const layout = readMindMapLayoutForMeasure()
  const textCol = Math.min(content, layout.branchWrap)
  return Math.max(
    layout.minWidth,
    textCol + mindMapLayoutHorizontalExtra(resolveMindMapMeasureShape(shape), layout)
  )
}

/**
 * Grow a topic or branch box for the bilingual second line. The gloss paints inside the
 * label's wrap column at 0.75em / line-height 1.2, beside any number prefix, so
 * a short CJK label can carry a much wider English line and a wrapped label
 * wraps its gloss onto several lines.
 */
export function withMindMapBranchSecondaryBox(
  box: { width: number; height: number },
  label: string,
  prefix: string,
  secondary: string | undefined,
  options: { nodeId?: string; shape?: NodeShape | null; font?: MindMapNumberedFont }
): { width: number; height: number } {
  const gloss = (secondary ?? '').trim()
  if (!gloss) return box
  const fontSize = resolveNumberedFontSize(options.nodeId, options.font)
  const fontFamily = diagramPaintFontFamily(options.font?.fontFamily, MIND_MAP_GEOMETRY.fontFamily)
  const primaryOptions = { fontWeight: options.font?.fontWeight ?? 'normal', fontFamily }
  const column =
    options.nodeId === 'topic'
      ? resolveMindMapTopicTextMaxWidthPx()
      : resolveMindMapBranchBodyMaxWidthPx((label || '').trim(), prefix, fontSize, primaryOptions)
  const glossFontSize = secondaryFontSize(fontSize)
  const glossOptions = { fontWeight: 'normal', fontFamily }
  const single = measureMindMapLabelWidthPx(gloss, glossFontSize, glossOptions)
  let lineCount = 1
  if (single > column) {
    const painted = measureCssWrappedBlockPx(gloss, glossFontSize, column, glossOptions)
    lineCount = painted
      ? Math.max(1, Math.round(painted.height / (glossFontSize * MIND_MAP_TEXT_LINE_HEIGHT)))
      : Math.ceil(single / column)
  }
  const contentWidth =
    Math.min(single, column) + measureMindMapNumberPrefixAdvancePx(prefix, fontSize, primaryOptions)
  const horizontalExtra = mindMapLayoutHorizontalExtra(resolveMindMapMeasureShape(options.shape))
  return {
    width: Math.max(box.width, Math.ceil(contentWidth + horizontalExtra)),
    height: box.height + Math.ceil(lineCount * glossFontSize * BILINGUAL_SECONDARY_LINE_HEIGHT),
  }
}
