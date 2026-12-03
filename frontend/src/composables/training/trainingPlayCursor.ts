import type { TrainingCourseStep, TrainingSnapshot } from '@/types/training'

import { interactReadCursor, playOrderIds, readPlayIndex, savedReadOrder } from './trainingInteract'

function readBeat(step: TrainingCourseStep): { length: number; at: number } {
  const ids = playOrderIds(step)
  return { length: ids.length, at: ids.length > 0 ? readPlayIndex(step, ids.length) : 0 }
}

/** The guided-reading list finishes before the filmstrip moves. */
function canLeaveBeat(step: TrainingCourseStep, delta: number): boolean {
  const beat = readBeat(step)
  if (delta > 0) return beat.length === 0 || beat.at >= beat.length - 1
  return beat.at <= 0
}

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

export function advancePlayCursor(
  steps: TrainingCourseStep[],
  selected: number,
  delta: number
): number {
  const step = steps[selected]
  if (!step || !delta) return selected
  const beat = readBeat(step)
  if (delta > 0) {
    if (beat.length > 0 && beat.at < beat.length - 1) {
      interactReadCursor.value = beat.at + 1
      return selected
    }
    const next = shownNeighbor(steps, selected, 1)
    if (next !== selected) interactReadCursor.value = 0
    return next
  }
  if (beat.at > 0) {
    interactReadCursor.value = beat.at - 1
    return selected
  }
  const prev = shownNeighbor(steps, selected, -1)
  if (prev !== selected) {
    const previous = steps[prev]
    if (previous) {
      const previousIds = savedReadOrder(previous)
      interactReadCursor.value = previousIds.length > 0 ? previousIds.length - 1 : 0
    }
  }
  return prev
}

export function canAdvancePlayCursor(
  steps: TrainingCourseStep[],
  selected: number,
  delta: number
): boolean {
  const step = steps[selected]
  if (!step || !delta) return false
  if (!canLeaveBeat(step, delta)) return true
  return shownNeighbor(steps, selected, delta) !== selected
}

export function canSteerLiveSnapshot(snapshot: TrainingSnapshot, delta: number): boolean {
  const step = snapshot.step
  if (!step || !delta) return false
  if (!canLeaveBeat(step, delta)) return true
  const index = snapshot.step_index || 0
  const count = snapshot.step_count || 0
  if (delta > 0) return count > 0 && index < count - 1
  return index > 0
}
