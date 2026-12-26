/**
 * Diagram-wide thinking-map layout knobs.
 * Defaults match today's hardcoded geometry. Overrides live on the spec as
 * `_diagram_layout` and apply only while the matching thinking map is open.
 */
import { isThinkingMapDiagramType } from '@/canvas-ribbon/diagramRibbonCapabilities'
import {
  BRACE_MAP_LEVEL_WIDTH,
  BRACE_MAP_NODE_SPACING,
  BRACE_NODE_MAX_WIDTH,
  DEFAULT_COLUMN_SPACING,
  DEFAULT_NODE_WIDTH,
  DEFAULT_SIDE_SPACING,
  DEFAULT_VERTICAL_SPACING,
  DOUBLE_BUBBLE_MAX_CAPSULE_HEIGHT,
  FLOW_MAP_PILL_WIDTH,
  FLOW_MAP_ROW_GAP,
  FLOW_MAP_STEPS_PER_ROW,
  FLOW_MIN_STEP_SPACING,
  FLOW_STEP_NODE_MAX_WIDTH,
  MULTI_FLOW_FLOW_NODE_LABEL_MAX_WIDTH,
  MULTI_FLOW_TOPIC_LABEL_MAX_WIDTH,
  TREE_MAP_CATEGORY_SPACING,
  TREE_MAP_LEAF_SPACING,
} from '@/composables/diagrams/layoutConfig'
import { BUBBLE_TOPIC_TO_RING_GAP } from '@/utils/layout/radial'
import { MIND_MAP_BRANCH_MAX_TEXT_WIDTH } from '@/utils/mindMapTextWrapDefaults'

export type ThinkingMapLayoutType =
  | 'circle_map'
  | 'bubble_map'
  | 'double_bubble_map'
  | 'tree_map'
  | 'brace_map'
  | 'flow_map'
  | 'multi_flow_map'
  | 'bridge_map'

export type ThinkingMapLayoutKnobDef = {
  default: number
  min: number
  max: number
  labelKey: string
  hintKey: string
}

type Catalog = Record<string, ThinkingMapLayoutKnobDef>

const CIRCLE_KNOBS = {
  contextWrap: {
    default: 140,
    min: 80,
    max: 280,
    labelKey: 'canvas.ribbon.layoutContextWrap',
    hintKey: 'canvas.ribbon.layoutContextWrapHint',
  },
  minContextDiameter: {
    default: 70,
    min: 48,
    max: 160,
    labelKey: 'canvas.ribbon.layoutMinContextDiameter',
    hintKey: 'canvas.ribbon.layoutMinContextDiameterHint',
  },
  topicWrap: {
    default: 200,
    min: 120,
    max: 360,
    labelKey: 'canvas.ribbon.layoutTopicWrap',
    hintKey: 'canvas.ribbon.layoutTopicWrapHint',
  },
  topicContextGap: {
    default: 65,
    min: 16,
    max: 140,
    labelKey: 'canvas.ribbon.layoutTopicContextGap',
    hintKey: 'canvas.ribbon.layoutTopicContextGapHint',
  },
  outerMargin: {
    default: 18,
    min: 6,
    max: 64,
    labelKey: 'canvas.ribbon.layoutOuterMargin',
    hintKey: 'canvas.ribbon.layoutOuterMarginHint',
  },
} as const satisfies Catalog

const BUBBLE_KNOBS = {
  attributeWrap: {
    default: MIND_MAP_BRANCH_MAX_TEXT_WIDTH,
    min: 80,
    max: 360,
    labelKey: 'canvas.ribbon.layoutAttributeWrap',
    hintKey: 'canvas.ribbon.layoutAttributeWrapHint',
  },
  topicRingGap: {
    default: BUBBLE_TOPIC_TO_RING_GAP,
    min: 16,
    max: 140,
    labelKey: 'canvas.ribbon.layoutTopicRingGap',
    hintKey: 'canvas.ribbon.layoutTopicRingGapHint',
  },
  ringGap: {
    default: 8,
    min: 2,
    max: 40,
    labelKey: 'canvas.ribbon.layoutRingGap',
    hintKey: 'canvas.ribbon.layoutRingGapHint',
  },
  minAttributeRadius: {
    default: 35,
    min: 20,
    max: 80,
    labelKey: 'canvas.ribbon.layoutMinAttributeRadius',
    hintKey: 'canvas.ribbon.layoutMinAttributeRadiusHint',
  },
} as const satisfies Catalog

const DOUBLE_BUBBLE_KNOBS = {
  columnSpacing: {
    default: DEFAULT_COLUMN_SPACING,
    min: 16,
    max: 120,
    labelKey: 'canvas.ribbon.layoutColumnSpacing',
    hintKey: 'canvas.ribbon.layoutColumnSpacingHint',
  },
  similarityGap: {
    default: 12,
    min: 4,
    max: 40,
    labelKey: 'canvas.ribbon.layoutSimilarityGap',
    hintKey: 'canvas.ribbon.layoutSimilarityGapHint',
  },
  differenceGap: {
    default: 10,
    min: 4,
    max: 40,
    labelKey: 'canvas.ribbon.layoutDifferenceGap',
    hintKey: 'canvas.ribbon.layoutDifferenceGapHint',
  },
  capsuleHeightCap: {
    default: DOUBLE_BUBBLE_MAX_CAPSULE_HEIGHT,
    min: 36,
    max: 120,
    labelKey: 'canvas.ribbon.layoutCapsuleHeightCap',
    hintKey: 'canvas.ribbon.layoutCapsuleHeightCapHint',
  },
} as const satisfies Catalog

const TREE_KNOBS = {
  wrap: {
    default: 200,
    min: 80,
    max: 360,
    labelKey: 'canvas.ribbon.layoutTreeWrap',
    hintKey: 'canvas.ribbon.layoutTreeWrapHint',
  },
  padX: {
    default: 24,
    min: 8,
    max: 48,
    labelKey: 'canvas.ribbon.layoutPaddingX',
    hintKey: 'canvas.ribbon.layoutTreePadXHint',
  },
  columnGap: {
    default: TREE_MAP_CATEGORY_SPACING,
    min: 16,
    max: 140,
    labelKey: 'canvas.ribbon.layoutCategoryGap',
    hintKey: 'canvas.ribbon.layoutCategoryGapHint',
  },
  leafGap: {
    default: TREE_MAP_LEAF_SPACING,
    min: 2,
    max: 40,
    labelKey: 'canvas.ribbon.layoutLeafGap',
    hintKey: 'canvas.ribbon.layoutLeafGapHint',
  },
} as const satisfies Catalog

const BRACE_KNOBS = {
  partWrap: {
    default: 350,
    min: 120,
    max: 480,
    labelKey: 'canvas.ribbon.layoutPartWrap',
    hintKey: 'canvas.ribbon.layoutPartWrapHint',
  },
  pillMaxWidth: {
    default: BRACE_NODE_MAX_WIDTH,
    min: 160,
    max: 640,
    labelKey: 'canvas.ribbon.layoutPillMax',
    hintKey: 'canvas.ribbon.layoutPillMaxHint',
  },
  padX: {
    default: 18,
    min: 6,
    max: 36,
    labelKey: 'canvas.ribbon.layoutPaddingX',
    hintKey: 'canvas.ribbon.layoutBracePadXHint',
  },
  columnGap: {
    default: BRACE_MAP_LEVEL_WIDTH,
    min: 16,
    max: 140,
    labelKey: 'canvas.ribbon.layoutColumnGap',
    hintKey: 'canvas.ribbon.layoutBraceColumnGapHint',
  },
  siblingGap: {
    default: BRACE_MAP_NODE_SPACING,
    min: 4,
    max: 48,
    labelKey: 'canvas.ribbon.layoutSiblingGap',
    hintKey: 'canvas.ribbon.layoutBraceSiblingGapHint',
  },
  braceStroke: {
    default: 2,
    min: 1,
    max: 8,
    labelKey: 'canvas.ribbon.layoutStroke',
    hintKey: 'canvas.ribbon.layoutBraceStrokeHint',
  },
} as const satisfies Catalog

const FLOW_KNOBS = {
  stepsPerRow: {
    default: FLOW_MAP_STEPS_PER_ROW,
    min: 2,
    max: 8,
    labelKey: 'canvas.ribbon.layoutStepsPerRow',
    hintKey: 'canvas.ribbon.layoutStepsPerRowHint',
  },
  rowGap: {
    default: FLOW_MAP_ROW_GAP,
    min: 24,
    max: 160,
    labelKey: 'canvas.ribbon.layoutRowGap',
    hintKey: 'canvas.ribbon.layoutFlowRowGapHint',
  },
  stepGap: {
    default: FLOW_MIN_STEP_SPACING,
    min: 12,
    max: 120,
    labelKey: 'canvas.ribbon.layoutStepGap',
    hintKey: 'canvas.ribbon.layoutStepGapHint',
  },
  stepWrap: {
    default: 250,
    min: 100,
    max: 400,
    labelKey: 'canvas.ribbon.layoutStepWrap',
    hintKey: 'canvas.ribbon.layoutStepWrapHint',
  },
  stepMaxWidth: {
    default: FLOW_STEP_NODE_MAX_WIDTH,
    min: FLOW_MAP_PILL_WIDTH,
    max: 800,
    labelKey: 'canvas.ribbon.layoutStepMax',
    hintKey: 'canvas.ribbon.layoutStepMaxHint',
  },
} as const satisfies Catalog

const MULTI_FLOW_KNOBS = {
  causeEffectWrap: {
    default: MULTI_FLOW_FLOW_NODE_LABEL_MAX_WIDTH,
    min: 100,
    max: 400,
    labelKey: 'canvas.ribbon.layoutCauseWrap',
    hintKey: 'canvas.ribbon.layoutCauseWrapHint',
  },
  eventWrap: {
    default: MULTI_FLOW_TOPIC_LABEL_MAX_WIDTH,
    min: 120,
    max: 480,
    labelKey: 'canvas.ribbon.layoutEventWrap',
    hintKey: 'canvas.ribbon.layoutEventWrapHint',
  },
  columnMinWidth: {
    default: DEFAULT_NODE_WIDTH,
    min: 72,
    max: 240,
    labelKey: 'canvas.ribbon.layoutColumnMin',
    hintKey: 'canvas.ribbon.layoutColumnMinHint',
  },
  sideSpacing: {
    default: DEFAULT_SIDE_SPACING,
    min: 80,
    max: 360,
    labelKey: 'canvas.ribbon.layoutSideGap',
    hintKey: 'canvas.ribbon.layoutSideGapHint',
  },
  verticalGap: {
    default: DEFAULT_VERTICAL_SPACING - 40,
    min: 4,
    max: 64,
    labelKey: 'canvas.ribbon.layoutVerticalGap',
    hintKey: 'canvas.ribbon.layoutVerticalGapHint',
  },
} as const satisfies Catalog

const BRIDGE_KNOBS = {
  pairsPerRow: {
    default: 5,
    min: 2,
    max: 8,
    labelKey: 'canvas.ribbon.layoutPairsPerRow',
    hintKey: 'canvas.ribbon.layoutPairsPerRowHint',
  },
  pairGap: {
    default: 50,
    min: 16,
    max: 140,
    labelKey: 'canvas.ribbon.layoutPairGap',
    hintKey: 'canvas.ribbon.layoutPairGapHint',
  },
  pairWrap: {
    default: 420,
    min: 160,
    max: 640,
    labelKey: 'canvas.ribbon.layoutPairWrap',
    hintKey: 'canvas.ribbon.layoutPairWrapHint',
  },
  pairVerticalGap: {
    default: 5,
    min: 2,
    max: 32,
    labelKey: 'canvas.ribbon.layoutPairVerticalGap',
    hintKey: 'canvas.ribbon.layoutPairVerticalGapHint',
  },
  rowGap: {
    default: 72,
    min: 24,
    max: 160,
    labelKey: 'canvas.ribbon.layoutRowGap',
    hintKey: 'canvas.ribbon.layoutBridgeRowGapHint',
  },
} as const satisfies Catalog

export const THINKING_MAP_LAYOUT_CATALOG = {
  circle_map: CIRCLE_KNOBS,
  bubble_map: BUBBLE_KNOBS,
  double_bubble_map: DOUBLE_BUBBLE_KNOBS,
  tree_map: TREE_KNOBS,
  brace_map: BRACE_KNOBS,
  flow_map: FLOW_KNOBS,
  multi_flow_map: MULTI_FLOW_KNOBS,
  bridge_map: BRIDGE_KNOBS,
} as const

export type ThinkingMapLayoutOverrides = Record<string, number>

type ResolvedFromCatalog<C extends Catalog> = { [K in keyof C]: number }

export type ResolvedCircleMapLayout = ResolvedFromCatalog<typeof CIRCLE_KNOBS> & {
  contextGap: number
  minRing: number
}
export type ResolvedBubbleMapLayout = ResolvedFromCatalog<typeof BUBBLE_KNOBS>
export type ResolvedDoubleBubbleMapLayout = ResolvedFromCatalog<typeof DOUBLE_BUBBLE_KNOBS>
export type ResolvedTreeMapLayout = ResolvedFromCatalog<typeof TREE_KNOBS>
export type ResolvedBraceMapLayout = ResolvedFromCatalog<typeof BRACE_KNOBS>
export type ResolvedFlowMapLayout = ResolvedFromCatalog<typeof FLOW_KNOBS>
export type ResolvedMultiFlowMapLayout = ResolvedFromCatalog<typeof MULTI_FLOW_KNOBS>
export type ResolvedBridgeMapLayout = ResolvedFromCatalog<typeof BRIDGE_KNOBS>

export type ResolvedThinkingMapLayout =
  | ResolvedCircleMapLayout
  | ResolvedBubbleMapLayout
  | ResolvedDoubleBubbleMapLayout
  | ResolvedTreeMapLayout
  | ResolvedBraceMapLayout
  | ResolvedFlowMapLayout
  | ResolvedMultiFlowMapLayout
  | ResolvedBridgeMapLayout

const CIRCLE_CONTEXT_GAP = 8
const CIRCLE_MIN_RING = 130
const BRACE_BORDER_BOTH_SIDES = 3
const BRIDGE_SHAPED_GAP_EXTRA = 11

type LoadScope = { type: ThinkingMapLayoutType; layout: ResolvedThinkingMapLayout }

const loadLayoutStack: LoadScope[] = []

type LiveLayoutReader = () => {
  type: string | null
  layout: unknown
} | null

let liveLayoutReader: LiveLayoutReader | null = null

export function bindThinkingMapLayoutReader(reader: LiveLayoutReader | null): void {
  liveLayoutReader = reader
}

export function isThinkingMapLayoutType(
  type: string | null | undefined
): type is ThinkingMapLayoutType {
  return isThinkingMapDiagramType(type)
}

function catalogFor(type: ThinkingMapLayoutType): Catalog {
  return THINKING_MAP_LAYOUT_CATALOG[type]
}

function clampKnob(def: ThinkingMapLayoutKnobDef, value: unknown): number | undefined {
  if (typeof value !== 'number' || !Number.isFinite(value)) return undefined
  return Math.min(def.max, Math.max(def.min, Math.round(value)))
}

function defaultsFromCatalog(catalog: Catalog): Record<string, number> {
  const next: Record<string, number> = {}
  for (const [key, def] of Object.entries(catalog)) {
    next[key] = def.default
  }
  return next
}

export function thinkingMapLayoutKnobs(
  type: string | null | undefined
): { key: string; labelKey: string; hintKey: string; min: number; max: number }[] {
  if (!isThinkingMapLayoutType(type)) return []
  return Object.entries(catalogFor(type)).map(([key, def]) => ({
    key,
    labelKey: def.labelKey,
    hintKey: def.hintKey,
    min: def.min,
    max: def.max,
  }))
}

export function sanitizeThinkingMapLayoutOverrides(
  type: string | null | undefined,
  raw: unknown
): ThinkingMapLayoutOverrides | undefined {
  if (!isThinkingMapLayoutType(type) || !raw || typeof raw !== 'object' || Array.isArray(raw)) {
    return undefined
  }
  const source = raw as Record<string, unknown>
  const catalog = catalogFor(type)
  const next: ThinkingMapLayoutOverrides = {}
  for (const [key, def] of Object.entries(catalog)) {
    const clamped = clampKnob(def, source[key])
    if (clamped !== undefined) next[key] = clamped
  }
  return Object.keys(next).length > 0 ? next : undefined
}

function resolveCatalogLayout(type: ThinkingMapLayoutType, raw?: unknown): Record<string, number> {
  const catalog = catalogFor(type)
  const overrides = sanitizeThinkingMapLayoutOverrides(type, raw) ?? {}
  const next = defaultsFromCatalog(catalog)
  for (const key of Object.keys(catalog)) {
    const value = overrides[key]
    if (value !== undefined) next[key] = value
  }
  return next
}

export function resolveThinkingMapLayout(
  type: ThinkingMapLayoutType,
  raw?: unknown
): ResolvedThinkingMapLayout {
  const next = resolveCatalogLayout(type, raw)
  if (type === 'circle_map') {
    return {
      ...next,
      contextGap: CIRCLE_CONTEXT_GAP,
      minRing: CIRCLE_MIN_RING,
    } as ResolvedCircleMapLayout
  }
  return next as ResolvedThinkingMapLayout
}

export function resolveCircleMapLayout(raw?: unknown): ResolvedCircleMapLayout {
  return resolveThinkingMapLayout('circle_map', raw) as ResolvedCircleMapLayout
}

export function resolveBubbleMapLayout(raw?: unknown): ResolvedBubbleMapLayout {
  return resolveThinkingMapLayout('bubble_map', raw) as ResolvedBubbleMapLayout
}

export function resolveDoubleBubbleMapLayout(raw?: unknown): ResolvedDoubleBubbleMapLayout {
  return resolveThinkingMapLayout('double_bubble_map', raw) as ResolvedDoubleBubbleMapLayout
}

export function resolveTreeMapLayout(raw?: unknown): ResolvedTreeMapLayout {
  return resolveThinkingMapLayout('tree_map', raw) as ResolvedTreeMapLayout
}

export function resolveBraceMapLayout(raw?: unknown): ResolvedBraceMapLayout {
  return resolveThinkingMapLayout('brace_map', raw) as ResolvedBraceMapLayout
}

export function resolveFlowMapLayout(raw?: unknown): ResolvedFlowMapLayout {
  return resolveThinkingMapLayout('flow_map', raw) as ResolvedFlowMapLayout
}

export function resolveMultiFlowMapLayout(raw?: unknown): ResolvedMultiFlowMapLayout {
  return resolveThinkingMapLayout('multi_flow_map', raw) as ResolvedMultiFlowMapLayout
}

export function resolveBridgeMapLayout(raw?: unknown): ResolvedBridgeMapLayout {
  return resolveThinkingMapLayout('bridge_map', raw) as ResolvedBridgeMapLayout
}

export function compactThinkingMapLayoutOverrides(
  type: ThinkingMapLayoutType,
  layout: ResolvedThinkingMapLayout
): ThinkingMapLayoutOverrides | undefined {
  const catalog = catalogFor(type)
  const next: ThinkingMapLayoutOverrides = {}
  const values = layout as Record<string, number>
  for (const [key, def] of Object.entries(catalog)) {
    if (values[key] !== def.default) next[key] = values[key]
  }
  return Object.keys(next).length > 0 ? next : undefined
}

function readResolved(type: ThinkingMapLayoutType): ResolvedThinkingMapLayout {
  const scoped = loadLayoutStack[loadLayoutStack.length - 1]
  if (scoped?.type === type) return scoped.layout
  try {
    const live = liveLayoutReader?.()
    if (!live || live.type !== type) return resolveThinkingMapLayout(type)
    return resolveThinkingMapLayout(type, live.layout)
  } catch {
    return resolveThinkingMapLayout(type)
  }
}

export function readCircleMapLayout(): ResolvedCircleMapLayout {
  return readResolved('circle_map') as ResolvedCircleMapLayout
}

export function readBubbleMapLayout(): ResolvedBubbleMapLayout {
  return readResolved('bubble_map') as ResolvedBubbleMapLayout
}

export function readDoubleBubbleMapLayout(): ResolvedDoubleBubbleMapLayout {
  return readResolved('double_bubble_map') as ResolvedDoubleBubbleMapLayout
}

export function readTreeMapLayout(): ResolvedTreeMapLayout {
  return readResolved('tree_map') as ResolvedTreeMapLayout
}

export function readBraceMapLayout(): ResolvedBraceMapLayout {
  return readResolved('brace_map') as ResolvedBraceMapLayout
}

export function readFlowMapLayout(): ResolvedFlowMapLayout {
  return readResolved('flow_map') as ResolvedFlowMapLayout
}

export function readMultiFlowMapLayout(): ResolvedMultiFlowMapLayout {
  return readResolved('multi_flow_map') as ResolvedMultiFlowMapLayout
}

export function readBridgeMapLayout(): ResolvedBridgeMapLayout {
  return readResolved('bridge_map') as ResolvedBridgeMapLayout
}

export function withThinkingMapLayoutScope<T>(
  type: string | null | undefined,
  raw: unknown,
  run: () => T
): T {
  if (!isThinkingMapLayoutType(type)) return run()
  loadLayoutStack.push({ type, layout: resolveThinkingMapLayout(type, raw) })
  try {
    return run()
  } finally {
    loadLayoutStack.pop()
  }
}

export function braceMapPillPaddingX(
  layout: ResolvedBraceMapLayout = readBraceMapLayout()
): number {
  return layout.padX * 2 + BRACE_BORDER_BOTH_SIDES
}

export function braceMapContentMaxWidth(
  layout: ResolvedBraceMapLayout = readBraceMapLayout()
): number {
  return Math.max(8, layout.pillMaxWidth - layout.padX * 2 - BRACE_BORDER_BOTH_SIDES)
}

export function braceMapWholeWrap(): number {
  return 300
}

export function bridgeMapShapedVerticalGap(
  layout: ResolvedBridgeMapLayout = readBridgeMapLayout()
): number {
  return layout.pairVerticalGap + BRIDGE_SHAPED_GAP_EXTRA
}

export function circleMapMinContextRadius(
  layout: ResolvedCircleMapLayout = readCircleMapLayout()
): number {
  return layout.minContextDiameter / 2
}
