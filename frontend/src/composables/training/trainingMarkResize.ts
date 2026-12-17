/**
 * Handle drags on a slide object: rotate, resize a box edge or corner, crop a picture,
 * move an arrow end, or size a role, rounded corner or emoji.
 */
import { type ArrowHandle, moveArrowHandle } from '@/composables/training/trainingOverlayDrag'
import { cropImageFrom } from '@/config/trainingImageMark'
import { resizeEmoji, resizeShapeCorner } from '@/config/trainingInsert'
import { editInMarkFrame, snapLineEnd, turnMark } from '@/config/trainingMarkRotate'
import { resizeRoleWidth } from '@/config/trainingRoles'
import {
  TEXT_BOX_EDGES,
  type TextBoxEdge,
  isBoxedMark,
  resizeTextBubbleFrom,
} from '@/config/trainingTextBubbles'
import type { TrainingStepOverlay } from '@/types/training'

export type MarkHandle =
  | ArrowHandle
  | 'body'
  | 'role-size'
  | 'shape-radius'
  | 'emoji-size'
  | 'rotate'
  | `box-${TextBoxEdge}`
  | `crop-${TextBoxEdge}`

export interface MarkResizeInput {
  at: { x: number; y: number }
  shift: boolean
  fromCenter: boolean
  /** Width / height when the press started, kept when proportions are locked. */
  ratio: number
}

/** Shift keeps proportions; a picture's corners always do, like PowerPoint. */
function lockedRatio(
  overlay: TrainingStepOverlay,
  edge: TextBoxEdge,
  input: MarkResizeInput
): number | null {
  const corner = edge.length === 2
  return input.shift || (overlay.kind === 'image' && corner) ? input.ratio : null
}

export function resizeMarkFrom(
  overlay: TrainingStepOverlay,
  handle: MarkHandle,
  input: MarkResizeInput
): void {
  const { x, y } = input.at
  if (handle === 'rotate' && isBoxedMark(overlay)) {
    turnMark(overlay, x, y, input.shift)
    return
  }
  const edge = TEXT_BOX_EDGES.find((row) => handle === `box-${row}`)
  if (edge) {
    const ratio = lockedRatio(overlay, edge, input)
    editInMarkFrame(overlay, x, y, (lx, ly) =>
      resizeTextBubbleFrom(overlay, edge, lx, ly, ratio, input.fromCenter)
    )
    return
  }
  const cropEdge = TEXT_BOX_EDGES.find((row) => handle === `crop-${row}`)
  if (cropEdge && overlay.kind === 'image') {
    editInMarkFrame(overlay, x, y, (lx, ly) => cropImageFrom(overlay, cropEdge, lx, ly))
    return
  }
  if (overlay.kind === 'arrow' && (handle === 'start' || handle === 'end')) {
    const fromX = (handle === 'start' ? overlay.x2 : overlay.x) ?? x
    const fromY = (handle === 'start' ? overlay.y2 : overlay.y) ?? y
    const at = input.shift ? snapLineEnd(fromX, fromY, x, y) : { x, y }
    moveArrowHandle(overlay, handle, at.x, at.y)
  } else if (overlay.kind === 'role' && handle === 'role-size') resizeRoleWidth(overlay, x)
  else if (overlay.kind === 'shape' && handle === 'shape-radius') resizeShapeCorner(overlay, x)
  else if (overlay.kind === 'emoji' && handle === 'emoji-size') resizeEmoji(overlay, x, y)
}
