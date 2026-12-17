import type { TrainingCourseStep, TrainingSnapshot } from '@/types/training'

import { dragExerciseHolding } from './trainingDragKnock'

/** The next slide that plays in `direction`, or `from` when there is none. */
export function shownNeighbor(
  steps: readonly TrainingCourseStep[],
  from: number,
  direction: number
): number {
  const step = direction > 0 ? 1 : -1
  for (let at = from + step; at >= 0 && at < steps.length; at += step) {
    if (!steps[at]?.hidden) return at
  }
  return from
}

/** Slides a course plays, without the hidden ones. */
export function playableSteps<T extends TrainingCourseStep>(steps: readonly T[]): T[] {
  return steps.filter((step) => !step.hidden)
}

/** Slide index for Home, End, or a typed slide number; -1 when there is no such slide. */
export function playJumpIndex(
  steps: readonly TrainingCourseStep[],
  target: number | 'first' | 'last'
): number {
  const shown = steps.flatMap((step, index) => (step.hidden ? [] : [index]))
  const index =
    target === 'first'
      ? (shown[0] ?? -1)
      : target === 'last'
        ? (shown[shown.length - 1] ?? -1)
        : target
  return index >= 0 && index < steps.length ? index : -1
}

export function advancePlayCursor(
  steps: TrainingCourseStep[],
  selected: number,
  delta: number
): number {
  const step = steps[selected]
  if (!step || !delta) return selected
  if (delta > 0 && dragExerciseHolding(step)) return selected
  return shownNeighbor(steps, selected, delta)
}

export function canAdvancePlayCursor(
  steps: TrainingCourseStep[],
  selected: number,
  delta: number
): boolean {
  const step = steps[selected]
  if (!step || !delta) return false
  if (delta > 0 && dragExerciseHolding(step)) return false
  return shownNeighbor(steps, selected, delta) !== selected
}

export function canSteerLiveSnapshot(snapshot: TrainingSnapshot, delta: number): boolean {
  if (!snapshot.step || !delta) return false
  const index = snapshot.step_index || 0
  const count = snapshot.step_count || 0
  if (delta > 0) return count > 0 && index < count - 1
  return index > 0
}
