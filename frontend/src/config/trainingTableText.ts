/**
 * Table text size: one default and range for the table, the edit bar, and the properties pane.
 */
import type { TrainingStepOverlay } from '@/types/training'

const TABLE_TEXT_SIZE_MIN = 9
const TABLE_TEXT_SIZE_MAX = 32
const TABLE_TEXT_SIZE_DEFAULT = 13

export function tableTextSize(overlay: TrainingStepOverlay): number {
  const value = overlay.size
  if (typeof value !== 'number' || !Number.isFinite(value)) return TABLE_TEXT_SIZE_DEFAULT
  return Math.min(TABLE_TEXT_SIZE_MAX, Math.max(TABLE_TEXT_SIZE_MIN, Math.round(value)))
}

export function bumpedTableTextSize(overlay: TrainingStepOverlay, delta: number): number {
  return Math.min(
    TABLE_TEXT_SIZE_MAX,
    Math.max(TABLE_TEXT_SIZE_MIN, tableTextSize(overlay) + delta)
  )
}
