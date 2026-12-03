import type { TrainingCourseStep } from '@/types/training'

/** Whole-diagram entrance. A double bubble plays its staged reveal instead of clockwise. */
export type TrainingDiagramReveal = '' | 'clockwise' | 'highlight' | 'stages'

export const DIAGRAM_REVEAL_PACE_DEFAULT = 280
const PACE_CHOICES = [160, 280, 400, 560, 800]

export function readDiagramReveal(step: TrainingCourseStep): {
  mode: TrainingDiagramReveal
  pace: number
} {
  const raw = step.glasses_reveal || ''
  const doubleBubble = step.diagram_type === 'double_bubble_map'
  let mode: TrainingDiagramReveal = raw
  if (doubleBubble && raw === 'clockwise') mode = 'stages'
  if (!doubleBubble && raw === 'stages') mode = 'clockwise'
  const pace = step.glasses_pace
  return {
    mode,
    pace: typeof pace === 'number' && Number.isFinite(pace) ? pace : DIAGRAM_REVEAL_PACE_DEFAULT,
  }
}

export function diagramRevealOptions(
  diagramType: string | null | undefined
): { value: TrainingDiagramReveal; labelKey: string }[] {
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
