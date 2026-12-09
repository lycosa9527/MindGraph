/**
 * Course-builder interaction stored on a slide: drag-to-build practice.
 */
import type { TrainingCourseStep, TrainingInteract, TrainingInteractBlank } from '@/types/training'
import { assignTrainingStepField } from '@/utils/trainingStepPatch'

export function emptyInteract(): TrainingInteract {
  return { mode: 'drag', blanks: [], sequence_saved: false }
}

/** The slide's drag practice. Retired modes such as guided reading read as none. */
export function readInteract(step: TrainingCourseStep): TrainingInteract | null {
  const raw = step.interact
  if (!raw || raw.mode !== 'drag') return null
  return {
    mode: 'drag',
    blanks: readBlanks(raw.blanks),
    sequence_saved: raw.sequence_saved === true,
  }
}

function readBlanks(raw: unknown): TrainingInteractBlank[] {
  if (!Array.isArray(raw)) return []
  const rows: TrainingInteractBlank[] = []
  for (const item of raw) {
    if (!item || typeof item !== 'object' || !('node_id' in item)) continue
    const nodeId = typeof item.node_id === 'string' ? item.node_id : ''
    if (!nodeId) continue
    const answer = 'answer' in item && typeof item.answer === 'string' ? item.answer : ''
    const hint = 'hint' in item && typeof item.hint === 'string' ? item.hint.trim() : ''
    const row: TrainingInteractBlank = { node_id: nodeId, answer }
    if (hint) row.hint = hint
    rows.push(row)
  }
  return rows
}

export function writeInteract(step: TrainingCourseStep, next: TrainingInteract | null): void {
  assignTrainingStepField(step, 'interact', next)
}

export function shuffledBlanks(blanks: readonly TrainingInteractBlank[]): TrainingInteractBlank[] {
  return [...blanks].sort((left, right) => mix(left.node_id) - mix(right.node_id))
}

function mix(text: string): number {
  let hash = 0
  for (let index = 0; index < text.length; index += 1) {
    hash = (hash * 33 + text.charCodeAt(index)) % 997
  }
  return hash
}
