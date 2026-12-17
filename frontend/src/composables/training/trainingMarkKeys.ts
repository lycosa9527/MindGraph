/**
 * Keyboard editing for slide objects, PowerPoint style: delete, copy / cut / paste,
 * duplicate (Ctrl+D), arrow-key nudges (Shift for bigger steps, Ctrl for finer ones),
 * select all, Tab / Shift+Tab to the next / previous object, F2 or Enter to edit its text,
 * group (Ctrl+G / Ctrl+Shift+G), layer order (Ctrl+[ / Ctrl+], Shift for back / front),
 * and bold / italic (Ctrl+B / Ctrl+I).
 */
import { ensureOverlayId } from '@/composables/training/trainingBuilderSteps'
import { translateOverlay } from '@/composables/training/trainingOverlayDrag'
import { isBoxedMark, keepTextBubbleOnPage } from '@/config/trainingTextBubbles'
import type { TrainingCourseStep, TrainingStepOverlay } from '@/types/training'

export type MarkKeyAction =
  | { kind: 'delete' }
  | { kind: 'copy' }
  | { kind: 'cut' }
  | { kind: 'paste' }
  | { kind: 'duplicate' }
  | { kind: 'selectAll' }
  | { kind: 'deselect' }
  | { kind: 'group' }
  | { kind: 'ungroup' }
  | { kind: 'order'; how: 'front' | 'forward' | 'backward' | 'back' }
  | { kind: 'nudge'; dx: number; dy: number }
  | { kind: 'copyFormat' }
  | { kind: 'pasteFormat' }
  | { kind: 'edit' }
  | { kind: 'cycle'; back: boolean }
  | { kind: 'style'; style: 'bold' | 'italic' }

const NUDGE = 0.5
const NUDGE_BIG = 5
const NUDGE_FINE = 0.1
const PASTE_SHIFT = 3

let clipboard: {
  overlays: TrainingStepOverlay[]
  /** Pastes made so far per slide; the source slide starts at one unless the rows were cut. */
  pastes: WeakMap<TrainingCourseStep, number>
  from: TrainingCourseStep | null
  cut: boolean
} | null = null

export function isTypingTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false
  if (target.isContentEditable) return true
  return Boolean(target.closest('input, textarea, select, [contenteditable="true"]'))
}

function orderKey(event: KeyboardEvent): MarkKeyAction | null {
  if (event.code === 'BracketRight') {
    return { kind: 'order', how: event.shiftKey ? 'front' : 'forward' }
  }
  if (event.code === 'BracketLeft') {
    return { kind: 'order', how: event.shiftKey ? 'back' : 'backward' }
  }
  return null
}

export function markKeyAction(event: KeyboardEvent): MarkKeyAction | null {
  const mod = event.ctrlKey || event.metaKey
  const key = event.key.toLowerCase()
  if (!mod && !event.altKey && (key === 'delete' || key === 'backspace')) return { kind: 'delete' }
  if (!mod && !event.altKey && key === 'escape') return { kind: 'deselect' }
  if (mod && !event.altKey) {
    const order = orderKey(event)
    if (order) return order
    if (key === 'g') return { kind: event.shiftKey ? 'ungroup' : 'group' }
    if (event.shiftKey && key === 'c') return { kind: 'copyFormat' }
    if (event.shiftKey && key === 'v') return { kind: 'pasteFormat' }
  }
  if (mod && !event.shiftKey && !event.altKey) {
    if (key === 'c') return { kind: 'copy' }
    if (key === 'x') return { kind: 'cut' }
    if (key === 'v') return { kind: 'paste' }
    if (key === 'd') return { kind: 'duplicate' }
    if (key === 'a') return { kind: 'selectAll' }
    if (key === 'b') return { kind: 'style', style: 'bold' }
    if (key === 'i') return { kind: 'style', style: 'italic' }
  }
  if (event.altKey || (mod && event.shiftKey)) return null
  if (!mod && key === 'tab') return { kind: 'cycle', back: event.shiftKey }
  if (!mod && !event.shiftKey && (key === 'f2' || key === 'enter')) return { kind: 'edit' }
  let step = event.shiftKey ? NUDGE_BIG : NUDGE
  if (mod) step = NUDGE_FINE
  if (key === 'arrowleft') return { kind: 'nudge', dx: -step, dy: 0 }
  if (key === 'arrowright') return { kind: 'nudge', dx: step, dy: 0 }
  if (key === 'arrowup') return { kind: 'nudge', dx: 0, dy: -step }
  if (key === 'arrowdown') return { kind: 'nudge', dx: 0, dy: step }
  return null
}

/** Ctrl+B / Ctrl+I on text and shapes: on for all unless every one already has it. */
export function toggleMarkStyle(rows: TrainingStepOverlay[], style: 'bold' | 'italic'): boolean {
  const styled = rows.filter((row) => row.kind === 'text' || row.kind === 'shape')
  if (!styled.length) return false
  const on = !styled.every((row) => row[style] === true)
  for (const row of styled) row[style] = on
  return true
}

export function nudgeOverlay(overlay: TrainingStepOverlay, dx: number, dy: number): void {
  translateOverlay(overlay, dx, dy)
  if (isBoxedMark(overlay)) keepTextBubbleOnPage(overlay)
}

export function newMarkGroupId(): string {
  return `g-${Math.random().toString(36).slice(2, 10)}`
}

/** Topic chips and the spotlight are one per slide, so they are not copied. */
export function canCopyOverlay(overlay: TrainingStepOverlay | null | undefined): boolean {
  return Boolean(overlay && overlay.kind !== 'topics' && overlay.kind !== 'spotlight')
}

/** A copy that belongs to no slide yet: no id, no layout slot, no voiceover timing. */
function detached(overlay: TrainingStepOverlay): TrainingStepOverlay {
  const copy = JSON.parse(JSON.stringify(overlay)) as TrainingStepOverlay
  delete copy.id
  delete copy.slot
  if (copy.anim) {
    delete copy.anim.at
    delete copy.anim.cue
  }
  return copy
}

/** Copies get their own group ids so they do not join the originals' groups. */
function regroupCopies(copies: TrainingStepOverlay[]): void {
  const count = new Map<string, number>()
  for (const copy of copies) if (copy.group) count.set(copy.group, (count.get(copy.group) ?? 0) + 1)
  const renamed = new Map<string, string>()
  for (const copy of copies) {
    if (!copy.group) continue
    if ((count.get(copy.group) ?? 0) < 2) {
      delete copy.group
      continue
    }
    const next = renamed.get(copy.group) ?? newMarkGroupId()
    renamed.set(copy.group, next)
    copy.group = next
  }
}

export function copyOverlays(
  overlays: TrainingStepOverlay[],
  from: TrainingCourseStep | null = null,
  cut = false
): boolean {
  const rows = overlays.filter(canCopyOverlay)
  if (!rows.length) return false
  clipboard = { overlays: rows.map(detached), pastes: new WeakMap(), from, cut }
  return true
}

/** Like PowerPoint: the same spot on another slide or after a cut, then each paste cascades. */
function pasteShift(step: TrainingCourseStep): number {
  if (!clipboard) return PASTE_SHIFT
  const start = step === clipboard.from && !clipboard.cut ? 1 : 0
  const count = clipboard.pastes.get(step) ?? start
  clipboard.pastes.set(step, count + 1)
  return count * PASTE_SHIFT
}

export function hasCopiedOverlay(): boolean {
  return clipboard !== null
}

export function clearCopiedOverlay(): void {
  clipboard = null
}

/** Places copies on `step`; a duplicate or a paste over the originals is shifted off them. */
export function placeOverlayCopies(
  step: TrainingCourseStep,
  sources: TrainingStepOverlay[] | null = null,
  inPlace = false
): TrainingStepOverlay[] {
  const origin = (sources ?? clipboard?.overlays ?? []).filter(canCopyOverlay)
  if (!origin.length) return []
  const copies = origin.map(detached)
  regroupCopies(copies)
  let shift = sources ? PASTE_SHIFT : pasteShift(step)
  if (inPlace) shift = 0
  for (const copy of copies) {
    if (shift) nudgeOverlay(copy, shift, shift)
    ensureOverlayId(copy)
  }
  step.overlays = [...(step.overlays || []), ...copies]
  return copies
}
