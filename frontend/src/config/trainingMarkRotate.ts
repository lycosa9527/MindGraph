/**
 * Rotation for boxed slide objects (text, shape, table, picture). The angle turns the
 * object about its centre; resizing and cropping a turned object work in its own frame.
 * Page percentages are not square (16:9), so angles are measured in page proportions.
 */
import type { TrainingStepOverlay } from '@/types/training'

const PAGE_W = 16
const PAGE_H = 9
const SNAP_DEG = 15

export function markRotation(overlay: TrainingStepOverlay): number {
  const value = overlay.rot
  if (typeof value !== 'number' || !Number.isFinite(value)) return 0
  return ((Math.round(value) % 360) + 360) % 360
}

/** CSS variable read by the object's transform and its animation keyframes. */
export function markRotateVar(overlay: TrainingStepOverlay): Record<string, string> {
  const rot = markRotation(overlay)
  return rot ? { '--mark-rot': `${rot}deg` } : {}
}

/** Turns the object so its top faces the pointer; Shift snaps to 15°. */
export function turnMark(
  overlay: TrainingStepOverlay,
  pointerX: number,
  pointerY: number,
  snap: boolean
): void {
  const dx = (pointerX - (overlay.x ?? 50)) * PAGE_W
  const dy = (pointerY - (overlay.y ?? 50)) * PAGE_H
  if (!dx && !dy) return
  let deg = (Math.atan2(dy, dx) * 180) / Math.PI + 90
  if (snap) deg = Math.round(deg / SNAP_DEG) * SNAP_DEG
  const rot = ((Math.round(deg) % 360) + 360) % 360
  if (rot) overlay.rot = rot
  else delete overlay.rot
}

/** Shift on an arrow end: the arrow keeps to 15° steps from its other end, like PowerPoint. */
export function snapLineEnd(
  fromX: number,
  fromY: number,
  x: number,
  y: number
): { x: number; y: number } {
  const dx = (x - fromX) * PAGE_W
  const dy = (y - fromY) * PAGE_H
  const length = Math.hypot(dx, dy)
  if (!length) return { x, y }
  const step = (SNAP_DEG * Math.PI) / 180
  const angle = Math.round(Math.atan2(dy, dx) / step) * step
  return {
    x: fromX + (Math.cos(angle) * length) / PAGE_W,
    y: fromY + (Math.sin(angle) * length) / PAGE_H,
  }
}

function turn(dx: number, dy: number, deg: number): { dx: number; dy: number } {
  const rad = (deg * Math.PI) / 180
  const px = dx * PAGE_W
  const py = dy * PAGE_H
  return {
    dx: (px * Math.cos(rad) - py * Math.sin(rad)) / PAGE_W,
    dy: (px * Math.sin(rad) + py * Math.cos(rad)) / PAGE_H,
  }
}

/**
 * Runs an unrotated edit (resize, crop) with the pointer in the object's own frame, then
 * turns the resulting centre shift back onto the page so the fixed edge stays put.
 */
export function editInMarkFrame(
  overlay: TrainingStepOverlay,
  pointerX: number,
  pointerY: number,
  edit: (x: number, y: number) => void
): void {
  const rot = markRotation(overlay)
  if (!rot) {
    edit(pointerX, pointerY)
    return
  }
  const cx = overlay.x ?? 50
  const cy = overlay.y ?? 50
  const local = turn(pointerX - cx, pointerY - cy, -rot)
  edit(cx + local.dx, cy + local.dy)
  const shift = turn((overlay.x ?? cx) - cx, (overlay.y ?? cy) - cy, rot)
  overlay.x = cx + shift.dx
  overlay.y = cy + shift.dy
}
