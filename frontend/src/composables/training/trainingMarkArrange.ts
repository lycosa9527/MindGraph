/**
 * Arranging slide objects, PowerPoint style: layer order, groups, align and distribute.
 * Positions are page percentages; boxes (text, shape, table) are centred on x / y.
 */
import { newMarkGroupId, nudgeOverlay } from '@/composables/training/trainingMarkKeys'
import { roleWidth } from '@/config/trainingRoles'
import { isBoxedMark, textBubbleHeight, textBubbleWidth } from '@/config/trainingTextBubbles'
import type { TrainingCourseStep, TrainingStepOverlay } from '@/types/training'

export interface MarkBounds {
  left: number
  top: number
  right: number
  bottom: number
}

export type MarkOrder = 'front' | 'forward' | 'backward' | 'back'
export type MarkAlign = 'left' | 'hcenter' | 'right' | 'top' | 'vcenter' | 'bottom'
export type MarkDistribute = 'horizontal' | 'vertical'

const ARRANGEABLE = new Set([
  'text',
  'shape',
  'table',
  'image',
  'emoji',
  'arrow',
  'role',
  'spotlight',
])

export function canArrangeOverlay(overlay: TrainingStepOverlay | null | undefined): boolean {
  return Boolean(overlay && ARRANGEABLE.has(overlay.kind))
}

export function markBounds(overlay: TrainingStepOverlay): MarkBounds {
  const x = overlay.x ?? 0
  const y = overlay.y ?? 0
  if (overlay.kind === 'arrow') {
    const x2 = overlay.x2 ?? x
    const y2 = overlay.y2 ?? y
    return {
      left: Math.min(x, x2),
      top: Math.min(y, y2),
      right: Math.max(x, x2),
      bottom: Math.max(y, y2),
    }
  }
  if (isBoxedMark(overlay)) {
    const halfW = textBubbleWidth(overlay) / 2
    const halfH = textBubbleHeight(overlay) / 2
    return { left: x - halfW, top: y - halfH, right: x + halfW, bottom: y + halfH }
  }
  if (overlay.kind === 'role') {
    const halfW = roleWidth(overlay) / 2
    return { left: x - halfW, top: y, right: x + halfW, bottom: y }
  }
  return { left: x, top: y, right: x, bottom: y }
}

export function unionBounds(rows: MarkBounds[]): MarkBounds | null {
  if (!rows.length) return null
  return {
    left: Math.min(...rows.map((row) => row.left)),
    top: Math.min(...rows.map((row) => row.top)),
    right: Math.max(...rows.map((row) => row.right)),
    bottom: Math.max(...rows.map((row) => row.bottom)),
  }
}

function centerX(box: MarkBounds): number {
  return (box.left + box.right) / 2
}

function centerY(box: MarkBounds): number {
  return (box.top + box.bottom) / 2
}

const PAGE: MarkBounds = { left: 0, top: 0, right: 100, bottom: 100 }

/** One object aligns to the page; several align to the box around them. */
export function alignMarks(overlays: TrainingStepOverlay[], how: MarkAlign): void {
  const rows = overlays.filter(canArrangeOverlay)
  const frame = rows.length > 1 ? unionBounds(rows.map(markBounds)) : PAGE
  if (!frame) return
  for (const overlay of rows) {
    const box = markBounds(overlay)
    if (how === 'left') nudgeOverlay(overlay, frame.left - box.left, 0)
    else if (how === 'right') nudgeOverlay(overlay, frame.right - box.right, 0)
    else if (how === 'hcenter') nudgeOverlay(overlay, centerX(frame) - centerX(box), 0)
    else if (how === 'top') nudgeOverlay(overlay, 0, frame.top - box.top)
    else if (how === 'bottom') nudgeOverlay(overlay, 0, frame.bottom - box.bottom)
    else nudgeOverlay(overlay, 0, centerY(frame) - centerY(box))
  }
}

/** Spreads three or more objects with equal gaps between them; the outer two stay put. */
export function distributeMarks(overlays: TrainingStepOverlay[], how: MarkDistribute): void {
  const rows = overlays.filter(canArrangeOverlay)
  if (rows.length < 3) return
  const across = how === 'horizontal'
  const lo = (box: MarkBounds): number => (across ? box.left : box.top)
  const hi = (box: MarkBounds): number => (across ? box.right : box.bottom)
  const sorted = rows
    .map((overlay) => ({ overlay, box: markBounds(overlay) }))
    .sort((a, b) => lo(a.box) - lo(b.box))
  const start = lo(sorted[0].box)
  const end = hi(sorted[sorted.length - 1].box)
  const filled = sorted.reduce((sum, row) => sum + hi(row.box) - lo(row.box), 0)
  const gap = (end - start - filled) / (sorted.length - 1)
  let cursor = start
  for (const row of sorted) {
    const delta = cursor - lo(row.box)
    if (across) nudgeOverlay(row.overlay, delta, 0)
    else nudgeOverlay(row.overlay, 0, delta)
    cursor += hi(row.box) - lo(row.box) + gap
  }
}

/** Later objects draw on top, so layer order is the order of `step.overlays`. */
export function reorderMarks(
  step: TrainingCourseStep,
  picked: TrainingStepOverlay[],
  how: MarkOrder
): boolean {
  const list = [...(step.overlays || [])]
  const chosen = new Set(picked.filter((row) => list.includes(row)))
  if (!chosen.size) return false
  let next: TrainingStepOverlay[]
  if (how === 'front' || how === 'back') {
    const rest = list.filter((row) => !chosen.has(row))
    const moved = list.filter((row) => chosen.has(row))
    next = how === 'front' ? [...rest, ...moved] : [...moved, ...rest]
  } else {
    next = list
    const shift = how === 'forward' ? 1 : -1
    const order = shift > 0 ? [...next.keys()].reverse() : [...next.keys()]
    for (const index of order) {
      const swap = index + shift
      const row = next[index]
      if (!chosen.has(row) || swap < 0 || swap >= next.length || chosen.has(next[swap])) continue
      next[index] = next[swap]
      next[swap] = row
    }
  }
  if (next.every((row, index) => row === step.overlays?.[index])) return false
  step.overlays = next
  return true
}

export function groupMarks(overlays: TrainingStepOverlay[]): boolean {
  const rows = overlays.filter(canArrangeOverlay)
  if (rows.length < 2) return false
  const id = newMarkGroupId()
  for (const overlay of rows) overlay.group = id
  return true
}

/** A group left with one object after a delete is no group at all. */
export function dropLoneGroups(step: TrainingCourseStep): void {
  const rows = step.overlays || []
  const count = new Map<string, number>()
  for (const row of rows) if (row.group) count.set(row.group, (count.get(row.group) ?? 0) + 1)
  for (const row of rows) if (row.group && (count.get(row.group) ?? 0) < 2) delete row.group
}

export function ungroupMarks(overlays: TrainingStepOverlay[]): boolean {
  let changed = false
  for (const overlay of overlays) {
    if (!overlay.group) continue
    delete overlay.group
    changed = true
  }
  return changed
}

/** Picking one member of a group picks the whole group. */
export function withGroupMates(
  overlays: TrainingStepOverlay[],
  picked: TrainingStepOverlay[]
): TrainingStepOverlay[] {
  const groups = new Set(picked.map((row) => row.group).filter(Boolean))
  if (!groups.size) return picked
  const out = [...picked]
  for (const row of overlays) {
    if (row.group && groups.has(row.group) && !out.includes(row)) out.push(row)
  }
  return out
}
