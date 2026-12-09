/**
 * Slide show keys, PowerPoint style: arrows / Space / PageDown / Enter step through,
 * Home / End jump to the ends, a number then Enter jumps to that slide, and
 * B / . or W / , blank the screen black or white.
 */
import { isTypingTarget } from '@/composables/training/trainingMarkKeys'

export type SlideshowAction =
  | { kind: 'next' }
  | { kind: 'prev' }
  | { kind: 'first' }
  | { kind: 'last' }
  | { kind: 'goto'; slide: number }
  | { kind: 'digit'; digit: string }
  | { kind: 'screen'; tone: 'black' | 'white' }
  | { kind: 'close' }

const NEXT_KEYS = new Set(['arrowright', 'arrowdown', 'pagedown', ' ', 'n'])
const PREV_KEYS = new Set(['arrowleft', 'arrowup', 'pageup', 'backspace', 'p'])

export function slideshowKeyAction(event: KeyboardEvent, pending: string): SlideshowAction | null {
  if (event.ctrlKey || event.metaKey || event.altKey) return null
  const key = event.key.toLowerCase()
  if (key === 'escape') return { kind: 'close' }
  if (/^[0-9]$/.test(key)) return { kind: 'digit', digit: key }
  if (key === 'enter') {
    const slide = Number.parseInt(pending, 10)
    return slide > 0 ? { kind: 'goto', slide } : { kind: 'next' }
  }
  if (NEXT_KEYS.has(key)) return { kind: 'next' }
  if (PREV_KEYS.has(key)) return { kind: 'prev' }
  if (key === 'home') return { kind: 'first' }
  if (key === 'end') return { kind: 'last' }
  if (key === 'b' || key === '.') return { kind: 'screen', tone: 'black' }
  if (key === 'w' || key === ',') return { kind: 'screen', tone: 'white' }
  return null
}

/** Keys typed into fields or media controls stay with them. */
export function slideshowIgnores(target: EventTarget | null): boolean {
  if (isTypingTarget(target)) return true
  return target instanceof HTMLElement && Boolean(target.closest('video, audio'))
}
