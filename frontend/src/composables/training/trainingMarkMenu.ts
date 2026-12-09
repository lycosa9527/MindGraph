/**
 * What a slide-object right-click offers. Same split as PowerPoint and WPS:
 * the page background pastes, one object can be edited and formatted, a
 * selection is arranged.
 */
import { canPaintFormat } from '@/composables/training/trainingFormatPainter'
import { canArrangeOverlay } from '@/composables/training/trainingMarkArrange'
import { canCopyOverlay } from '@/composables/training/trainingMarkKeys'
import type { TrainingStepOverlay } from '@/types/training'

export interface MarkMenuFlags {
  count: number
  grouped: boolean
  canPaste: boolean
  canPaint: boolean
  canEdit: boolean
  canFormat: boolean
  canArrange: boolean
  canCopy: boolean
  canAnimate: boolean
}

export function canEditMarkText(overlay: TrainingStepOverlay | null | undefined): boolean {
  if (!overlay) return false
  if (overlay.kind === 'text' || overlay.kind === 'table') return true
  return overlay.kind === 'shape' && overlay.form !== 'line'
}

export function canFormatMark(overlay: TrainingStepOverlay | null | undefined): boolean {
  if (!overlay) return false
  return (
    overlay.kind === 'text' ||
    overlay.kind === 'shape' ||
    overlay.kind === 'table' ||
    overlay.kind === 'image'
  )
}

export function markMenuFlags(
  rows: readonly TrainingStepOverlay[],
  canPaste: boolean
): MarkMenuFlags {
  const only = rows.length === 1 ? rows[0] : null
  return {
    count: rows.length,
    grouped: rows.some((row) => row.group),
    canPaste,
    canPaint: Boolean(only && canPaintFormat(only)),
    canEdit: canEditMarkText(only),
    canFormat: canFormatMark(only),
    canArrange: rows.length > 0 && rows.every(canArrangeOverlay),
    canCopy: rows.some(canCopyOverlay),
    canAnimate: rows.some((row) => row.kind !== 'topics'),
  }
}
