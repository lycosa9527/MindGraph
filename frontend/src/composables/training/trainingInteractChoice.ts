/**
 * The interact-diagram menu places that diagram on the current slide.
 * A title-only layout has nowhere to draw it, so the slide opens to title and diagram.
 */
import { placeTrainingDiagram } from '@/composables/training/trainingBuilderSteps'
import { applySlideLayout } from '@/composables/training/trainingSlideLayout'
import { layoutShowsDiagram } from '@/config/trainingSlideLayouts'
import type { TrainingCourseStep } from '@/types/training'

export function applyInteractDiagramChoice(step: TrainingCourseStep, value: string): void {
  const picked = value && value !== 'off' ? value : ''
  const type = picked === 'mind_map' ? 'mindmap' : picked
  step.interact_diagram = type || null
  if (!type) return
  if (!layoutShowsDiagram(step.layout)) applySlideLayout(step, 'title')
  placeTrainingDiagram(step, type)
}
