/**
 * Drag-to-build on a course slide.
 * Drag practice picks the blanks while editing. Preview drops grade those nodes.
 */
import { computed, ref, shallowRef, watch } from 'vue'

import { readInteract } from '@/composables/training/trainingInteract'
import {
  DRAG_PRACTICE_ANIM_ID,
  animAdvance,
  elementMotionMap,
  elementMotionSpan,
  readStepAnim,
} from '@/config/trainingElementAnims'
import type { TrainingCourseStep } from '@/types/training'

export const trainingDragDropActive = ref(false)
/** Last drop on a knocked-out node: true matches the stored answer. */
export const trainingDragMarks = ref<Record<string, boolean>>({})
export const trainingDragHint = ref<{ nodeId: string; text: string } | null>(null)
/** Correct drops keep the wording on the node after the check fades. */
export const trainingDragFilledIds = ref<string[]>([])

const trainingDragStep = shallowRef<TrainingCourseStep | null>(null)
const trainingDragPlayLocked = ref(false)

export const TRAINING_DRAG_MARK_OK_MS = 10_000
export const TRAINING_DRAG_MARK_BAD_MS = 5_000

const markTimers = new Map<string, number>()

function dragBlanks() {
  const interact = trainingDragStep.value ? readInteract(trainingDragStep.value) : null
  if (!interact || interact.mode !== 'drag') return []
  if (trainingDragPlayLocked.value && interact.sequence_saved !== true) return []
  return interact.blanks
}

export const trainingDragBlankIds = computed(() => dragBlanks().map((row) => row.node_id))

export const trainingDragAnswers = computed(() => {
  const answers: Record<string, string> = {}
  for (const row of dragBlanks()) answers[row.node_id] = row.answer
  return answers
})

export const trainingDragHints = computed(() => {
  const hints: Record<string, string> = {}
  for (const row of dragBlanks()) {
    if (row.hint) hints[row.node_id] = row.hint
  }
  return hints
})

let boundStepKey = ''

/** Bind the live course step so the diagram and the list share the same blanks. */
export function bindTrainingDragSurface(step: TrainingCourseStep | null, playLocked = false): void {
  const key = step ? `${step.id || ''}:${step.position}` : ''
  if (key !== boundStepKey) {
    boundStepKey = key
    clearTrainingDragMarks()
  }
  trainingDragPlayLocked.value = playLocked
  trainingDragStep.value = step
}

function dragExerciseIds(step: TrainingCourseStep | null | undefined): string[] {
  if (!step || !trainingDragDropActive.value) return []
  if (!readStepAnim(step, DRAG_PRACTICE_ANIM_ID)) return []
  const interact = readInteract(step)
  if (!interact || interact.mode !== 'drag' || interact.sequence_saved !== true) return []
  return interact.blanks.map((row) => row.node_id).filter((id) => id)
}

/** The slide stays put until every blank in the animation's drag exercise is filled. */
export function dragExerciseHolding(step: TrainingCourseStep | null | undefined): boolean {
  const ids = dragExerciseIds(step)
  if (!ids.length) return false
  const filled = new Set(trainingDragFilledIds.value)
  return ids.some((id) => !filled.has(id))
}

/** Every blank in the registered drag exercise has been placed. */
export function dragExerciseComplete(step: TrainingCourseStep | null | undefined): boolean {
  const ids = dragExerciseIds(step)
  if (!ids.length) return false
  const filled = new Set(trainingDragFilledIds.value)
  return ids.every((id) => filled.has(id))
}

/** Auto playback has something to finish: a voiceover, a drag exercise, or an entrance. */
function slidePlaysItself(step: TrainingCourseStep): boolean {
  if ((step.voice_url || '').trim()) return true
  const interact = readInteract(step)
  const savedDrag =
    interact?.mode === 'drag' &&
    interact.sequence_saved === true &&
    interact.blanks.some((row) => row.node_id)
  if (savedDrag && readStepAnim(step, DRAG_PRACTICE_ANIM_ID)) return true
  return elementMotionSpan(elementMotionMap(step)) > 0
}

/**
 * Auto playback leaves once the caller says the slide is finished and no
 * drag blank is still open. A slide with nothing to play stays for a click.
 * Click playback stays on the next click.
 */
export function watchAutoSlideLeave(
  step: () => TrainingCourseStep | null | undefined,
  finished: () => boolean,
  leave: () => void
): void {
  watch(
    () => {
      const current = step()
      if (!current || animAdvance(current) !== 'auto') return false
      if (!slidePlaysItself(current)) return false
      if (dragExerciseHolding(current)) return false
      return finished()
    },
    (ready) => {
      if (ready) leave()
    }
  )
}

function clearMarkTimer(nodeId: string): void {
  const timer = markTimers.get(nodeId)
  if (timer !== undefined) window.clearTimeout(timer)
  markTimers.delete(nodeId)
}

function clearAllMarkTimers(): void {
  markTimers.forEach((timer) => window.clearTimeout(timer))
  markTimers.clear()
}

export function clearTrainingDragMarks(): void {
  clearAllMarkTimers()
  trainingDragMarks.value = {}
  trainingDragFilledIds.value = []
}

function scheduleMarkClear(nodeId: string, delayMs: number): void {
  clearMarkTimer(nodeId)
  markTimers.set(
    nodeId,
    window.setTimeout(() => {
      markTimers.delete(nodeId)
      const next = { ...trainingDragMarks.value }
      delete next[nodeId]
      trainingDragMarks.value = next
    }, delayMs)
  )
}

function openTrainingDragHint(nodeId: string, text: string): void {
  if (!nodeId) return
  trainingDragHint.value = { nodeId, text }
}

export function closeTrainingDragHint(): void {
  trainingDragHint.value = null
}

/** After a graded miss, show the teacher-written hint for that node. */
export function noteTrainingDragWrongDrop(nodeId: string): void {
  if (!trainingDragDropActive.value) return
  if (!trainingDragBlankIds.value.includes(nodeId)) return
  if (trainingDragFilledIds.value.includes(nodeId)) return
  openTrainingDragHint(nodeId, trainingDragHints.value[nodeId] ?? '')
}

export function trainingDragDropOnNode(nodeId: string, given: string): boolean {
  if (!trainingDragDropActive.value || !trainingDragBlankIds.value.includes(nodeId)) return false
  if (trainingDragFilledIds.value.includes(nodeId)) return false
  const answer = trainingDragAnswers.value[nodeId]
  if (answer === undefined) return false
  const ok = given.trim() === answer.trim()
  trainingDragMarks.value = { ...trainingDragMarks.value, [nodeId]: ok }
  if (ok) trainingDragFilledIds.value = [...trainingDragFilledIds.value, nodeId]
  scheduleMarkClear(nodeId, ok ? TRAINING_DRAG_MARK_OK_MS : TRAINING_DRAG_MARK_BAD_MS)
  return ok
}
