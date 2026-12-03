/**
 * Smart guides while dragging slide objects: edges and centres snap to the page centre
 * and to other objects, and the matched lines are drawn as guides.
 */
import type { MarkBounds } from '@/composables/training/trainingMarkArrange'

export interface SnapGuide {
  axis: 'x' | 'y'
  at: number
}

export const MARK_SNAP_THRESHOLD = 1

function shifted(box: MarkBounds, dx: number, dy: number): MarkBounds {
  return { left: box.left + dx, top: box.top + dy, right: box.right + dx, bottom: box.bottom + dy }
}

function lines(box: MarkBounds, axis: 'x' | 'y'): number[] {
  const [lo, hi] = axis === 'x' ? [box.left, box.right] : [box.top, box.bottom]
  return lo === hi ? [lo] : [lo, (lo + hi) / 2, hi]
}

function nearest(
  candidates: number[],
  targets: number[],
  threshold: number
): { shift: number; at: number } | null {
  let best: { shift: number; at: number } | null = null
  for (const candidate of candidates) {
    for (const target of targets) {
      const shift = target - candidate
      if (Math.abs(shift) > threshold) continue
      if (!best || Math.abs(shift) < Math.abs(best.shift)) best = { shift, at: target }
    }
  }
  return best
}

/** Keeps a moved box on the page, so a group keeps its shape at the edges. */
export function clampMoveToPage(
  box: MarkBounds,
  dx: number,
  dy: number
): { dx: number; dy: number } {
  return {
    dx: Math.min(100 - box.right, Math.max(-box.left, dx)),
    dy: Math.min(100 - box.bottom, Math.max(-box.top, dy)),
  }
}

export function snapMove(
  moving: MarkBounds,
  others: MarkBounds[],
  dx: number,
  dy: number,
  threshold = MARK_SNAP_THRESHOLD
): { dx: number; dy: number; guides: SnapGuide[] } {
  const box = shifted(moving, dx, dy)
  const xTargets = [50, ...others.flatMap((row) => lines(row, 'x'))]
  const yTargets = [50, ...others.flatMap((row) => lines(row, 'y'))]
  const snapX = nearest(lines(box, 'x'), xTargets, threshold)
  const snapY = nearest(lines(box, 'y'), yTargets, threshold)
  const guides: SnapGuide[] = []
  if (snapX) guides.push({ axis: 'x', at: snapX.at })
  if (snapY) guides.push({ axis: 'y', at: snapY.at })
  return { dx: dx + (snapX?.shift ?? 0), dy: dy + (snapY?.shift ?? 0), guides }
}
