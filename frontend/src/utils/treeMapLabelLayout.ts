/**
 * Tree-map classification label.
 * The painted string includes the locale prefix, and a long value wraps.
 * Categories start below that box so the label never sits on a node.
 */
import { translateDimension } from '@/composables/core/useLanguage'
import {
  DEFAULT_CENTER_X,
  LABEL_NODE_PAD_X,
  LABEL_NODE_PAD_Y,
  NODE_MIN_DIMENSIONS,
  TREE_MAP_TOPIC_TO_CATEGORY_GAP,
} from '@/composables/diagrams/layoutConfig'
import { i18n } from '@/i18n'
import { measureTextWidth } from '@/stores/specLoader/textMeasurement'
import {
  measureThinkingMapLabelBlockPx,
  resolveThinkingMapDisplayMaxWidthPx,
} from '@/utils/mindMapTextWrap'
import { safeI18nTranslate } from '@/utils/safeI18nTranslate'
import { treeMapGlossBox } from '@/utils/treeMapNodeBox'

/** Wrap cap for the classification label (script-aware column scales this). */
export const TREE_MAP_DIMENSION_LABEL_MAX_TEXT_PX = 220
export const TREE_MAP_DIMENSION_LABEL_FONT_PX = 14
/** Brace LabelNode text max-width (InlineEditableText). */
export const BRACE_DIMENSION_LABEL_MAX_TEXT_PX = 200
/** Gap between the topic bottom and the label. */
export const TREE_MAP_DIMENSION_GAP_ABOVE = 10
/** Gap between the label bottom and the category row. */
export const TREE_MAP_DIMENSION_GAP_BELOW = 14

type Translate = (key: string, named?: Record<string, unknown>) => string

function translate(key: string, named?: Record<string, unknown>): string {
  return safeI18nTranslate(
    (messageKey, params) => {
      if (params) return i18n.global.t(messageKey, params)
      return i18n.global.t(messageKey)
    },
    key,
    named
  )
}

/**
 * Same string LabelNode paints: `[分类维度：…]` / `[Classification by: …]`.
 * `kind` selects the tree or brace prefix. Brace maps translate the value first.
 */
export function thinkingMapDimensionLabelDisplayText(
  dimensionValue: string,
  kind: 'tree' | 'brace',
  t: Translate = translate
): string {
  const raw = dimensionValue.trim()
  const hasChinese = /[\u4e00-\u9fa5]/.test(raw)
  if (!raw) {
    const prefix =
      kind === 'brace'
        ? t('diagram.labelNode.emptyPrefixBrace')
        : t('diagram.labelNode.emptyPrefixTree')
    return t('diagram.labelNode.placeholderBracket', {
      prefix,
      hint: t('diagram.labelNode.clickToFillHint'),
    })
  }
  const prefix = hasChinese
    ? t(
        kind === 'brace'
          ? 'diagram.dimension.decompositionZh'
          : 'diagram.dimension.classificationZh'
      )
    : t(
        kind === 'brace'
          ? 'diagram.dimension.decompositionEn'
          : 'diagram.dimension.classificationEn'
      )
  return t('diagram.labelNode.placeholderBracket', { prefix, hint: raw })
}

/** Brace LabelNode text. A known English dimension shows in Chinese under a Chinese UI. */
export function braceMapDimensionLabelDisplayText(raw: string, uiLanguage: string): string {
  const value = raw && uiLanguage === 'zh' ? translateDimension(raw, true) : raw
  return thinkingMapDimensionLabelDisplayText(value, 'brace')
}

/** Strip only the localized decoration around an edited value, never user-entered brackets. */
export function dimensionLabelValueForStorage(
  draft: string,
  raw: string,
  kind: 'tree' | 'brace',
  uiLanguage: string
): string {
  const value = kind === 'brace' && raw && uiLanguage === 'zh' ? translateDimension(raw, true) : raw
  const display = thinkingMapDimensionLabelDisplayText(value, kind)
  const text = draft.trim()
  if (text === display) return raw
  const hint = value.trim() || translate('diagram.labelNode.clickToFillHint')
  const start = display.lastIndexOf(hint)
  if (start < 0) return text
  const prefix = display.slice(0, start)
  const suffix = display.slice(start + hint.length)
  return text.startsWith(prefix) && text.endsWith(suffix)
    ? text.slice(prefix.length, text.length - suffix.length).trim()
    : text
}

/**
 * Painted width of the brace label centered under the topic. The label stays on one line
 * and its text stops at the editor cap. The larger of the estimate and the DOM box is
 * what the topic column clears, so a measure report never narrows it.
 */
export function resolveBraceMapDimensionLabelWidth(
  dimensionValue: string,
  measuredWidth?: number
): number {
  const locale = String((i18n.global.locale as { value: string }).value)
  const display = braceMapDimensionLabelDisplayText(dimensionValue, locale)
  const textWidth = Math.min(
    measureTextWidth(display, TREE_MAP_DIMENSION_LABEL_FONT_PX),
    BRACE_DIMENSION_LABEL_MAX_TEXT_PX
  )
  const estimated = Math.max(
    NODE_MIN_DIMENSIONS.label.minWidth,
    Math.ceil(textWidth) + LABEL_NODE_PAD_X
  )
  if (measuredWidth == null || measuredWidth <= 0) return estimated
  return Math.max(estimated, measuredWidth)
}

export function measureTreeMapDimensionLabelBox(
  dimensionValue: string,
  secondary?: string
): { width: number; height: number } {
  const display = thinkingMapDimensionLabelDisplayText(dimensionValue, 'tree')
  const block = measureThinkingMapLabelBlockPx(
    display,
    TREE_MAP_DIMENSION_LABEL_FONT_PX,
    TREE_MAP_DIMENSION_LABEL_MAX_TEXT_PX,
    { fontWeight: 'normal' }
  )
  const width = Math.max(
    NODE_MIN_DIMENSIONS.label.minWidth,
    Math.ceil(block.width) + LABEL_NODE_PAD_X
  )
  const height = Math.max(
    NODE_MIN_DIMENSIONS.label.minHeight,
    Math.ceil(block.height) + LABEL_NODE_PAD_Y
  )
  const gloss = (secondary ?? '').trim()
  if (!gloss) return { width, height }
  const column = resolveThinkingMapDisplayMaxWidthPx(
    display,
    TREE_MAP_DIMENSION_LABEL_FONT_PX,
    TREE_MAP_DIMENSION_LABEL_MAX_TEXT_PX,
    { fontWeight: 'normal' }
  )
  const glossBox = treeMapGlossBox(gloss, column, TREE_MAP_DIMENSION_LABEL_FONT_PX)
  return {
    width: Math.max(width, glossBox.width + LABEL_NODE_PAD_X),
    height: height + glossBox.height,
  }
}

/**
 * DOM measurement includes the real font and locale.
 * The larger of the estimate and the DOM box is what layout clears.
 */
export function resolveTreeMapDimensionLabelBox(
  dimensionValue: string,
  secondary: string | undefined,
  pinia?: { width: number; height: number }
): { width: number; height: number } {
  const estimated = measureTreeMapDimensionLabelBox(dimensionValue, secondary)
  if (!pinia || pinia.width <= 0 || pinia.height <= 0) return estimated
  return {
    width: Math.max(estimated.width, pinia.width),
    height: Math.max(estimated.height, pinia.height),
  }
}

export function treeMapDimensionLabelPosition(
  topicTop: number,
  topicHeight: number,
  labelBox: { width: number }
): { x: number; y: number } {
  return {
    x: DEFAULT_CENTER_X - labelBox.width / 2,
    y: topicTop + topicHeight + TREE_MAP_DIMENSION_GAP_ABOVE,
  }
}

/** Category row top. With no label, the fixed topic gap is unchanged. */
export function treeMapCategoryTopY(
  topicTop: number,
  topicHeight: number,
  labelBox: { height: number } | null
): number {
  const topicBottom = topicTop + topicHeight
  if (!labelBox) return topicBottom + TREE_MAP_TOPIC_TO_CATEGORY_GAP
  return topicBottom + TREE_MAP_DIMENSION_GAP_ABOVE + labelBox.height + TREE_MAP_DIMENSION_GAP_BELOW
}
