/**
 * Diagram-wide mind-map v2 layout knobs.
 * Defaults match today's hardcoded geometry. Overrides live on the spec as
 * `_mindmap_layout` and apply only while the session is a v2 mind map.
 */
import {
  DEFAULT_MINDMAP_BRANCH_GAP,
  DEFAULT_MINDMAP_RANK_SEPARATION,
  MINDMAP_MIXED_BRANCH_GAP,
  MINDMAP_MIXED_SIBLING_GAP,
  MINDMAP_SIBLING_GAP,
  MINDMAP_UNDERLINE_BRANCH_GAP,
  MINDMAP_UNDERLINE_SIBLING_GAP,
} from '@/composables/diagrams/layoutConfig'
import { MIND_MAP_GEOMETRY, mindMapUnderlineContentPadding } from '@/config/mindMapGeometry'
import {
  MIND_MAP_BRANCH_MAX_TEXT_WIDTH,
  MIND_MAP_TOPIC_MAX_TEXT_WIDTH,
} from '@/utils/mindMapTextWrapDefaults'
import type { NodeShape } from '@/utils/nodeShapeStyle'

export type MindMapLayoutOverrides = {
  branchWrap?: number
  topicWrap?: number
  minWidth?: number
  paddingX?: number
  paddingY?: number
  siblingGap?: number
  branchGap?: number
  rankSeparation?: number
  edgeStrokeWidth?: number
}

export type ResolvedMindMapLayout = {
  branchWrap: number
  topicWrap: number
  minWidth: number
  minHeight: number
  paddingX: number
  paddingXOval: number
  paddingY: number
  siblingGap: number
  branchGap: number
  rankSeparation: number
  edgeStrokeWidth: number
}

export const MIND_MAP_LAYOUT_LIMITS = {
  branchWrap: { min: 80, max: 400 },
  topicWrap: { min: 120, max: 480 },
  minWidth: { min: 48, max: 200 },
  paddingX: { min: 4, max: 32 },
  paddingY: { min: 2, max: 24 },
  siblingGap: { min: 2, max: 48 },
  branchGap: { min: 4, max: 80 },
  rankSeparation: { min: 16, max: 160 },
  edgeStrokeWidth: { min: 1, max: 8 },
} as const

export type MindMapLayoutKnob = keyof typeof MIND_MAP_LAYOUT_LIMITS

const OVAL_PAD_EXTRA = MIND_MAP_GEOMETRY.paddingXOval - MIND_MAP_GEOMETRY.paddingX

export const DEFAULT_MIND_MAP_LAYOUT: ResolvedMindMapLayout = {
  branchWrap: MIND_MAP_BRANCH_MAX_TEXT_WIDTH,
  topicWrap: MIND_MAP_TOPIC_MAX_TEXT_WIDTH,
  minWidth: MIND_MAP_GEOMETRY.minWidth,
  minHeight: MIND_MAP_GEOMETRY.minHeight,
  paddingX: MIND_MAP_GEOMETRY.paddingX,
  paddingXOval: MIND_MAP_GEOMETRY.paddingXOval,
  paddingY: MIND_MAP_GEOMETRY.paddingY,
  siblingGap: MINDMAP_SIBLING_GAP,
  branchGap: DEFAULT_MINDMAP_BRANCH_GAP,
  rankSeparation: DEFAULT_MINDMAP_RANK_SEPARATION,
  edgeStrokeWidth: MIND_MAP_GEOMETRY.edgeStrokeWidth,
}

const loadLayoutStack: ResolvedMindMapLayout[] = []

type LiveLayoutReader = () => {
  type: string | null
  mindMapCanvasMode: string
  layout: unknown
} | null

let liveLayoutReader: LiveLayoutReader | null = null

/** Editor / preview session binds this so measure and paint see the open diagram. */
export function bindMindMapLayoutReader(reader: LiveLayoutReader | null): void {
  liveLayoutReader = reader
}

function clampKnob(key: MindMapLayoutKnob, value: unknown): number | undefined {
  if (typeof value !== 'number' || !Number.isFinite(value)) return undefined
  const { min, max } = MIND_MAP_LAYOUT_LIMITS[key]
  return Math.min(max, Math.max(min, Math.round(value)))
}

function derivedMinHeight(paddingY: number): number {
  return MIND_MAP_GEOMETRY.minHeight + (paddingY - MIND_MAP_GEOMETRY.paddingY) * 2
}

/** Clamp a saved or edited override object. Unknown keys are dropped. */
export function sanitizeMindMapLayoutOverrides(raw: unknown): MindMapLayoutOverrides | undefined {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return undefined
  const source = raw as Record<string, unknown>
  const next: MindMapLayoutOverrides = {}
  for (const key of Object.keys(MIND_MAP_LAYOUT_LIMITS) as MindMapLayoutKnob[]) {
    const clamped = clampKnob(key, source[key])
    if (clamped !== undefined) next[key] = clamped
  }
  return Object.keys(next).length > 0 ? next : undefined
}

export function resolveMindMapLayout(raw?: unknown): ResolvedMindMapLayout {
  const overrides = sanitizeMindMapLayoutOverrides(raw) ?? {}
  const paddingX = overrides.paddingX ?? DEFAULT_MIND_MAP_LAYOUT.paddingX
  const paddingY = overrides.paddingY ?? DEFAULT_MIND_MAP_LAYOUT.paddingY
  return {
    branchWrap: overrides.branchWrap ?? DEFAULT_MIND_MAP_LAYOUT.branchWrap,
    topicWrap: overrides.topicWrap ?? DEFAULT_MIND_MAP_LAYOUT.topicWrap,
    minWidth: overrides.minWidth ?? DEFAULT_MIND_MAP_LAYOUT.minWidth,
    minHeight: derivedMinHeight(paddingY),
    paddingX,
    paddingXOval: paddingX + OVAL_PAD_EXTRA,
    paddingY,
    siblingGap: overrides.siblingGap ?? DEFAULT_MIND_MAP_LAYOUT.siblingGap,
    branchGap: overrides.branchGap ?? DEFAULT_MIND_MAP_LAYOUT.branchGap,
    rankSeparation: overrides.rankSeparation ?? DEFAULT_MIND_MAP_LAYOUT.rankSeparation,
    edgeStrokeWidth: overrides.edgeStrokeWidth ?? DEFAULT_MIND_MAP_LAYOUT.edgeStrokeWidth,
  }
}

export function mindMapLayoutFromSpec(spec: Record<string, unknown> | null | undefined): unknown {
  if (!spec) return undefined
  if (spec._mindmap_layout != null) return spec._mindmap_layout
  const canvas = spec._mindmap_canvas
  if (!canvas || typeof canvas !== 'object' || Array.isArray(canvas)) return undefined
  const v2 = (canvas as { v2?: { layout?: unknown } }).v2
  return v2?.layout
}

export function isDefaultMindMapLayout(layout: ResolvedMindMapLayout): boolean {
  return (
    layout.branchWrap === DEFAULT_MIND_MAP_LAYOUT.branchWrap &&
    layout.topicWrap === DEFAULT_MIND_MAP_LAYOUT.topicWrap &&
    layout.minWidth === DEFAULT_MIND_MAP_LAYOUT.minWidth &&
    layout.paddingX === DEFAULT_MIND_MAP_LAYOUT.paddingX &&
    layout.paddingY === DEFAULT_MIND_MAP_LAYOUT.paddingY &&
    layout.siblingGap === DEFAULT_MIND_MAP_LAYOUT.siblingGap &&
    layout.branchGap === DEFAULT_MIND_MAP_LAYOUT.branchGap &&
    layout.rankSeparation === DEFAULT_MIND_MAP_LAYOUT.rankSeparation &&
    layout.edgeStrokeWidth === DEFAULT_MIND_MAP_LAYOUT.edgeStrokeWidth
  )
}

export function compactMindMapLayoutOverrides(
  layout: ResolvedMindMapLayout
): MindMapLayoutOverrides | undefined {
  if (isDefaultMindMapLayout(layout)) return undefined
  const next: MindMapLayoutOverrides = {}
  if (layout.branchWrap !== DEFAULT_MIND_MAP_LAYOUT.branchWrap) next.branchWrap = layout.branchWrap
  if (layout.topicWrap !== DEFAULT_MIND_MAP_LAYOUT.topicWrap) next.topicWrap = layout.topicWrap
  if (layout.minWidth !== DEFAULT_MIND_MAP_LAYOUT.minWidth) next.minWidth = layout.minWidth
  if (layout.paddingX !== DEFAULT_MIND_MAP_LAYOUT.paddingX) next.paddingX = layout.paddingX
  if (layout.paddingY !== DEFAULT_MIND_MAP_LAYOUT.paddingY) next.paddingY = layout.paddingY
  if (layout.siblingGap !== DEFAULT_MIND_MAP_LAYOUT.siblingGap) next.siblingGap = layout.siblingGap
  if (layout.branchGap !== DEFAULT_MIND_MAP_LAYOUT.branchGap) next.branchGap = layout.branchGap
  if (layout.rankSeparation !== DEFAULT_MIND_MAP_LAYOUT.rankSeparation) {
    next.rankSeparation = layout.rankSeparation
  }
  if (layout.edgeStrokeWidth !== DEFAULT_MIND_MAP_LAYOUT.edgeStrokeWidth) {
    next.edgeStrokeWidth = layout.edgeStrokeWidth
  }
  return next
}

function isMindMapType(type: string | null | undefined): boolean {
  return type === 'mindmap' || type === 'mind_map'
}

/** Live editor / preview session layout. Thinking maps always get defaults. */
export function readActiveMindMapLayout(): ResolvedMindMapLayout {
  const scoped = loadLayoutStack[loadLayoutStack.length - 1]
  if (scoped) return scoped
  try {
    const live = liveLayoutReader?.()
    if (!live || !isMindMapType(live.type)) return DEFAULT_MIND_MAP_LAYOUT
    if (live.mindMapCanvasMode === 'legacy') return DEFAULT_MIND_MAP_LAYOUT
    return resolveMindMapLayout(live.layout)
  } catch {
    return DEFAULT_MIND_MAP_LAYOUT
  }
}

export function readMindMapLayoutForMeasure(): ResolvedMindMapLayout {
  return readActiveMindMapLayout()
}

export function withMindMapLayoutScope<T>(layout: ResolvedMindMapLayout, run: () => T): T {
  loadLayoutStack.push(layout)
  try {
    return run()
  } finally {
    loadLayoutStack.pop()
  }
}

export function mindMapLayoutHorizontalPadding(
  shape: NodeShape,
  layout: ResolvedMindMapLayout = readMindMapLayoutForMeasure()
): number {
  return shape === 'oval' ? layout.paddingXOval : layout.paddingX
}

export function mindMapLayoutHorizontalExtra(
  shape: NodeShape,
  layout: ResolvedMindMapLayout = readMindMapLayoutForMeasure()
): number {
  const px = mindMapLayoutHorizontalPadding(shape, layout)
  if (shape === 'underline') return px * 2
  return px * 2 + MIND_MAP_GEOMETRY.borderWidth * 2
}

export function mindMapLayoutSiblingGap(
  upperShape: NodeShape,
  lowerShape: NodeShape,
  layout: ResolvedMindMapLayout = readMindMapLayoutForMeasure()
): number {
  const box = layout.siblingGap
  if (upperShape !== 'underline' && lowerShape !== 'underline') return box
  if (upperShape === 'underline' && lowerShape === 'underline') {
    return box * (MINDMAP_UNDERLINE_SIBLING_GAP / MINDMAP_SIBLING_GAP)
  }
  return box * (MINDMAP_MIXED_SIBLING_GAP / MINDMAP_SIBLING_GAP)
}

export function mindMapLayoutBranchGap(
  upperShape: NodeShape,
  lowerShape: NodeShape,
  layout: ResolvedMindMapLayout = readMindMapLayoutForMeasure()
): number {
  const box = layout.branchGap
  if (upperShape !== 'underline' && lowerShape !== 'underline') return box
  if (upperShape === 'underline' && lowerShape === 'underline') {
    return box * (MINDMAP_UNDERLINE_BRANCH_GAP / DEFAULT_MINDMAP_BRANCH_GAP)
  }
  return box * (MINDMAP_MIXED_BRANCH_GAP / DEFAULT_MINDMAP_BRANCH_GAP)
}

export function mindMapUnderlineStrokeWidth(
  layout: ResolvedMindMapLayout = readMindMapLayoutForMeasure()
): number {
  return layout.edgeStrokeWidth
}

export function mindMapTopicPaintedMaxWidth(
  layout: ResolvedMindMapLayout = readMindMapLayoutForMeasure()
): number {
  return layout.topicWrap + layout.paddingX * 2 + MIND_MAP_GEOMETRY.borderWidth * 2
}

export function mindMapLayoutUnderlineVerticalExtra(
  layout: ResolvedMindMapLayout = readMindMapLayoutForMeasure()
): number {
  const { top, textGap } = mindMapUnderlineContentPadding()
  return top + textGap + layout.edgeStrokeWidth
}

export function computeMindMapLayoutUnderlineBoxMetrics(
  textBlockHeight: number,
  layout: ResolvedMindMapLayout = readMindMapLayoutForMeasure()
): { totalHeight: number; lineMidlineOffsetFromTop: number } {
  const { top, textGap } = mindMapUnderlineContentPadding()
  const stroke = layout.edgeStrokeWidth
  const totalHeight = top + textBlockHeight + textGap + stroke
  return {
    totalHeight,
    lineMidlineOffsetFromTop: top + textBlockHeight + textGap + stroke / 2,
  }
}

export function mindMapLayoutConnectionAnchorY(
  nodeTopY: number,
  nodeHeight: number,
  shape: NodeShape,
  layout: ResolvedMindMapLayout = readMindMapLayoutForMeasure()
): number {
  if (shape === 'underline') {
    return nodeTopY + nodeHeight - layout.edgeStrokeWidth / 2
  }
  return nodeTopY + nodeHeight / 2
}

export function mindMapLayoutNodeTopYForAnchorY(
  anchorY: number,
  nodeHeight: number,
  shape: NodeShape,
  layout: ResolvedMindMapLayout = readMindMapLayoutForMeasure()
): number {
  if (shape === 'underline') {
    return anchorY - nodeHeight + layout.edgeStrokeWidth / 2
  }
  return anchorY - nodeHeight / 2
}
