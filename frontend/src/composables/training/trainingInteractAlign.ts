/**
 * Keep drag-to-build blanks on the same nodes as the live diagram.
 */
import type { TrainingCourseStep } from '@/types/training'

import { type BuilderDiagramNode } from './builderDiagramBridge'
import { readInteract, writeInteract } from './trainingInteract'

/**
 * Drops blanks whose node is gone and refreshes answers from the node text.
 * Returns true when the course step changed.
 */
export function alignInteractWithDiagram(
  step: TrainingCourseStep,
  nodes: readonly BuilderDiagramNode[]
): boolean {
  const interact = readInteract(step)
  if (!interact || nodes.length === 0) return false
  const known = new Map(nodes.map((node) => [node.id, node]))
  let changed = false

  const blanks = interact.blanks.flatMap((row) => {
    const node = known.get(row.node_id)
    if (!node) {
      changed = true
      return []
    }
    const answer = node.text.trim() || node.id
    if (answer === row.answer) return [row]
    changed = true
    return [{ ...row, answer }]
  })

  const sequenceSaved = interact.sequence_saved && blanks.length > 0
  if (sequenceSaved !== interact.sequence_saved) changed = true
  if (changed) writeInteract(step, { ...interact, blanks, sequence_saved: sequenceSaved })
  return changed
}
