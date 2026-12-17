/**
 * Branch sizes for a numbering toggle.
 * Two layout reads for the whole map (nowrap widths, then wrapped heights).
 * The existing per-node estimators run once and read those results.
 */
import { MIND_MAP_GEOMETRY } from '@/config/mindMapGeometry'
import { diagramPaintFontFamily } from '@/fonts/diagramCanvasFonts'
import type { Connection, DiagramNode, NodeStyle } from '@/types'
import { DIAGRAM_NODE_FONT_STACK } from '@/utils/diagramNodeFontStack'
import {
  type MindMapBranchPaintBox,
  createMindMapBranchPaintIndex,
} from '@/utils/mindMapBranchPaintBox'
import { resolveMindMapBranchBodyMaxWidthPx } from '@/utils/mindMapTextWrap'

import { measureMindMapNodeBox } from './mindMap'
import { learningSheetLayoutText } from './mindMapLearningSheet'
import {
  type BoxMeasureSpec,
  type NowrapMeasureSpec,
  measureBoxBatch,
  measureNowrapBatch,
  plainTextBoxKey,
  plainTextNowrapKey,
  withPlainTextMeasureLookup,
} from './plainTextMeasureBatch'
import { diagramLabelLikelyNeedsRenderedMeasure } from './textMeasurement'

export type MindMapBranchSize = {
  width: number
  height: number
}

type MeasureFont = {
  fontSize: number
  fontWeight: string
  fontFamily: string | undefined
}

/** `measureMindMapLabelWidthPx` collapses weight to bold or normal before measuring. */
function labelMeasureWeight(weight: string): string {
  return weight === 'bold' || weight === '700' ? 'bold' : 'normal'
}

function isTopic(node: DiagramNode): boolean {
  return node.id === 'topic' || node.type === 'topic' || node.type === 'center'
}

type PaintOf = (node: DiagramNode) => MindMapBranchPaintBox

function measureFont(node: DiagramNode, paintOf: PaintOf): MeasureFont {
  const box = paintOf(node)
  const fontFamily = diagramPaintFontFamily(node.style?.fontFamily, MIND_MAP_GEOMETRY.fontFamily)
  return {
    fontSize: box.fontSize,
    fontWeight: node.style?.fontWeight != null ? String(node.style.fontWeight) : 'normal',
    fontFamily,
  }
}

function paintedStyle(node: DiagramNode, box: MindMapBranchPaintBox): NodeStyle {
  return {
    ...node.style,
    fontSize: box.fontSize,
    fontFamily: diagramPaintFontFamily(node.style?.fontFamily, MIND_MAP_GEOMETRY.fontFamily),
  }
}

function rememberNowrap(
  specs: NowrapMeasureSpec[],
  seen: Set<string>,
  text: string,
  font: MeasureFont,
  fontFamily: string
): void {
  const label = (text || '').trim()
  if (!label) return
  const key = plainTextNowrapKey(label, font.fontSize, font.fontWeight, fontFamily)
  if (seen.has(key)) return
  seen.add(key)
  specs.push({
    key,
    text: label,
    fontSize: font.fontSize,
    fontWeight: font.fontWeight,
    fontFamily,
  })
}

function nowrapSpecs(
  nodes: DiagramNode[],
  numberMap: Map<string, string>,
  paintOf: PaintOf
): NowrapMeasureSpec[] {
  const specs: NowrapMeasureSpec[] = []
  const seen = new Set<string>()
  for (const node of nodes) {
    if (isTopic(node)) continue
    const text = learningSheetLayoutText(node)
    const prefix = numberMap.get(node.id) ?? ''
    const font = measureFont(node, paintOf)
    const family = font.fontFamily ?? MIND_MAP_GEOMETRY.fontFamily
    const measured = { ...font, fontWeight: labelMeasureWeight(font.fontWeight) }
    rememberNowrap(specs, seen, text, measured, family)
    if (prefix) {
      rememberNowrap(specs, seen, prefix, measured, family)
      rememberNowrap(specs, seen, `${prefix} ${text}`.trim(), measured, family)
    }
  }
  return specs
}

function boxSpecs(
  nodes: DiagramNode[],
  numberMap: Map<string, string>,
  paintOf: PaintOf
): BoxMeasureSpec[] {
  const specs: BoxMeasureSpec[] = []
  const seen = new Set<string>()
  for (const node of nodes) {
    if (isTopic(node)) continue
    const text = (learningSheetLayoutText(node) || '').trim()
    if (!text || diagramLabelLikelyNeedsRenderedMeasure(text)) continue
    const prefix = numberMap.get(node.id) ?? ''
    const font = measureFont(node, paintOf)
    const maxWidth = resolveMindMapBranchBodyMaxWidthPx(text, prefix, font.fontSize, font)
    const fontFamily = font.fontFamily ?? DIAGRAM_NODE_FONT_STACK
    const key = plainTextBoxKey(text, font.fontSize, font.fontWeight, fontFamily, maxWidth, 0, 0)
    if (seen.has(key)) continue
    seen.add(key)
    specs.push({
      key,
      text,
      fontSize: font.fontSize,
      fontWeight: font.fontWeight,
      fontFamily,
      maxWidth,
      paddingX: 0,
      paddingY: 0,
    })
  }
  return specs
}

export function estimateMindMapBranchSizes(
  nodes: DiagramNode[],
  numberMap: Map<string, string>,
  connections?: Connection[] | null,
  diagramStyleId?: string | null
): Map<string, MindMapBranchSize> {
  const paintOf = createMindMapBranchPaintIndex(connections, diagramStyleId)
  const widths = measureNowrapBatch(nowrapSpecs(nodes, numberMap, paintOf))
  const boxes = withPlainTextMeasureLookup(widths, new Map(), () =>
    measureBoxBatch(boxSpecs(nodes, numberMap, paintOf))
  )
  const sizes = new Map<string, MindMapBranchSize>()
  withPlainTextMeasureLookup(widths, boxes, () => {
    for (const node of nodes) {
      if (isTopic(node)) continue
      const prefix = numberMap.get(node.id) ?? ''
      const box = paintOf(node)
      sizes.set(node.id, measureMindMapNodeBox(node, prefix, paintedStyle(node, box), box.shape))
    }
  })
  return sizes
}
