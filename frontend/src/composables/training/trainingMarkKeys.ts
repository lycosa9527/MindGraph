/**
 * Keyboard editing for slide objects, PowerPoint style: delete, copy / cut / paste,
 * duplicate (Ctrl+D), arrow-key nudges (Shift for bigger steps), select all,
 * group (Ctrl+G / Ctrl+Shift+G) and layer order (Ctrl+[ / Ctrl+], Shift for back / front).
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

const NUDGE = 0.5
const NUDGE_BIG = 5
const PASTE_SHIFT = 3

let clipboard: { overlays: TrainingStepOverlay[]; from: TrainingCourseStep | null } | null = null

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
  }
  if (mod || event.altKey) return null
  const step = event.shiftKey ? NUDGE_BIG : NUDGE
  if (key === 'arrowleft') return { kind: 'nudge', dx: -step, dy: 0 }
  if (key === 'arrowright') return { kind: 'nudge', dx: step, dy: 0 }
  if (key === 'arrowup') return { kind: 'nudge', dx: 0, dy: -step }
  if (key === 'arrowdown') return { kind: 'nudge', dx: 0, dy: step }
  return null
}

export function nudgeOverlay(overlay: TrainingStepOverlay, dx: number, dy: number): void {
  translateOverlay(overlay, dx, dy)
  if (isBoxedMark(overlay)) keepTextBubbleOnPage(overlay)
}

export function newMarkGroupId(): string {
  return `g-${Math.random().toString(36).slice(2, 10)}`
}

/** The topic panel is one per slide, so it is never copied. */
export function canCopyOverlay(overlay: TrainingStepOverlay | null | undefined): boolean {
  return Boolean(overlay && overlay.kind !== 'topics')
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
  const renamed = new Map<string, string>()
  for (const copy of copies) {
    if (!copy.group) continue
    const next = renamed.get(copy.group) ?? newMarkGroupId()
    renamed.set(copy.group, next)
    copy.group = next
  }
}

export function copyOverlays(
  overlays: TrainingStepOverlay[],
  from: TrainingCourseStep | null = null
): boolean {
  const rows = overlays.filter(canCopyOverlay)
  if (!rows.length) return false
  clipboard = { overlays: rows.map(detached), from }
  return true
}

export function hasCopiedOverlay(): boolean {
  return clipboard !== null
}

export function clearCopiedOverlay(): void {
  clipboard = null
}

/** Places copies on `step`, shifted so they do not hide the originals. */
export function placeOverlayCopies(
  step: TrainingCourseStep,
  sources: TrainingStepOverlay[] | null = null
): TrainingStepOverlay[] {
  const origin = (sources ?? clipboard?.overlays ?? []).filter(canCopyOverlay)
  if (!origin.length) return []
  const sameSlide = sources !== null || clipboard?.from === step
  const copies = origin.map(detached)
  regroupCopies(copies)
  for (const copy of copies) {
    if (!sameSlide) delete copy.node_id
    nudgeOverlay(copy, PASTE_SHIFT, PASTE_SHIFT)
    ensureOverlayId(copy)
  }
  step.overlays = [...(step.overlays || []), ...copies]
  return copies
}
