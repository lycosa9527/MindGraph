/**
 * Counts pushed to every open class tab the moment someone votes.
 */
import { ref } from 'vue'

export interface VoteLiveCounts {
  stepIndex: number
  left: number
  right: number
}

export const voteLive = ref<VoteLiveCounts | null>(null)

export function applyTrainingVoteEvent(raw: string): void {
  let parsed: unknown
  try {
    parsed = JSON.parse(raw)
  } catch {
    return
  }
  if (!parsed || typeof parsed !== 'object') return
  const row = parsed as { step_index?: unknown; left?: unknown; right?: unknown }
  const stepIndex = Number(row.step_index)
  const left = Number(row.left)
  const right = Number(row.right)
  if (!Number.isFinite(stepIndex) || !Number.isFinite(left) || !Number.isFinite(right)) return
  voteLive.value = {
    stepIndex,
    left: Math.max(0, Math.floor(left)),
    right: Math.max(0, Math.floor(right)),
  }
}
