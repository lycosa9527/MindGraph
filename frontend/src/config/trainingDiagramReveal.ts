import type { TrainingCourseStep } from '@/types/training'

/** Whole-diagram entrance. Each diagram offers the entrances that match its nodes. */
export type TrainingDiagramReveal =
  | ''
  | 'clockwise'
  | 'highlight'
  | 'stages'
  | 'tree-groups'
  | 'tree-categories'
  | 'brace-groups'
  | 'brace-parts'
  | 'flow-steps'
  | 'flow-detail'
  | 'multi-stages'
  | 'bridge-pairs'
  | 'bridge-sides'
  | 'mind-branches'
  | 'mind-levels'
  | 'concept-out'

const KNOWN_REVEALS: readonly TrainingDiagramReveal[] = [
  '',
  'clockwise',
  'highlight',
  'stages',
  'tree-groups',
  'tree-categories',
  'brace-groups',
  'brace-parts',
  'flow-steps',
  'flow-detail',
  'multi-stages',
  'bridge-pairs',
  'bridge-sides',
  'mind-branches',
  'mind-levels',
  'concept-out',
]

export const DIAGRAM_REVEAL_PACE_DEFAULT = 280
const PACE_CHOICES = [160, 280, 400, 560, 800]

export function readDiagramReveal(step: TrainingCourseStep): {
  mode: TrainingDiagramReveal
  pace: number
} {
  const raw = knownReveal(step.glasses_reveal || '')
  const doubleBubble = step.diagram_type === 'double_bubble_map'
  let mode = raw
  if (doubleBubble && raw === 'clockwise') mode = 'stages'
  if (!doubleBubble && raw === 'stages') mode = 'clockwise'
  if (!diagramRevealOptions(step.diagram_type).some((item) => item.value === mode)) mode = ''
  const pace = step.glasses_pace
  return {
    mode,
    pace: typeof pace === 'number' && Number.isFinite(pace) ? pace : DIAGRAM_REVEAL_PACE_DEFAULT,
  }
}

function structuredEntrance(
  diagramType: string | null | undefined
): { value: TrainingDiagramReveal; labelKey: string }[] | null {
  const none = { value: '' as const, labelKey: 'training.builder.animNone' }
  const highlight = {
    value: 'highlight' as const,
    labelKey: 'training.builder.glassRevealHighlight',
  }
  if (diagramType === 'tree_map') {
    return [
      none,
      { value: 'tree-groups', labelKey: 'training.builder.treeRevealGroups' },
      { value: 'tree-categories', labelKey: 'training.builder.treeRevealCategories' },
      highlight,
    ]
  }
  if (diagramType === 'brace_map') {
    return [
      none,
      { value: 'brace-groups', labelKey: 'training.builder.braceRevealGroups' },
      { value: 'brace-parts', labelKey: 'training.builder.braceRevealParts' },
      highlight,
    ]
  }
  if (diagramType === 'flow_map') {
    return [
      none,
      { value: 'flow-steps', labelKey: 'training.builder.flowRevealSteps' },
      { value: 'flow-detail', labelKey: 'training.builder.flowRevealDetail' },
      highlight,
    ]
  }
  if (diagramType === 'multi_flow_map') {
    return [
      none,
      { value: 'multi-stages', labelKey: 'training.builder.multiRevealStages' },
      highlight,
    ]
  }
  if (diagramType === 'bridge_map') {
    return [
      none,
      { value: 'bridge-pairs', labelKey: 'training.builder.bridgeRevealPairs' },
      { value: 'bridge-sides', labelKey: 'training.builder.bridgeRevealSides' },
      highlight,
    ]
  }
  if (diagramType === 'mindmap' || diagramType === 'mind_map') {
    return [
      none,
      { value: 'mind-branches', labelKey: 'training.builder.mindRevealBranches' },
      { value: 'mind-levels', labelKey: 'training.builder.mindRevealLevels' },
      highlight,
    ]
  }
  if (diagramType === 'concept_map') {
    return [
      none,
      { value: 'concept-out', labelKey: 'training.builder.conceptRevealOut' },
      highlight,
    ]
  }
  return null
}

function knownReveal(value: string): TrainingDiagramReveal {
  return (KNOWN_REVEALS as readonly string[]).includes(value)
    ? (value as TrainingDiagramReveal)
    : ''
}

export function diagramRevealOptions(
  diagramType: string | null | undefined
): { value: TrainingDiagramReveal; labelKey: string }[] {
  const structured = structuredEntrance(diagramType)
  if (structured) return structured
  const entrance =
    diagramType === 'double_bubble_map'
      ? { value: 'stages' as const, labelKey: 'sidebar.diagramType.double_bubble_map' }
      : { value: 'clockwise' as const, labelKey: 'training.builder.glassRevealClockwise' }
  return [
    { value: '', labelKey: 'training.builder.animNone' },
    entrance,
    { value: 'highlight', labelKey: 'training.builder.glassRevealHighlight' },
  ]
}

export function diagramRevealPaces(current: number): number[] {
  if (PACE_CHOICES.includes(current)) return PACE_CHOICES
  return [...PACE_CHOICES, current].sort((left, right) => left - right)
}
