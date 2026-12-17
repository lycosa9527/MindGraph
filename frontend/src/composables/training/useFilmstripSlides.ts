/**
 * Slide list editing, PowerPoint style: Ctrl / Shift-click to pick several slides,
 * shortcuts while the list has focus (Ctrl+M anywhere), and the right-click menu.
 */
import { type Ref, onMounted, onUnmounted, ref, watch } from 'vue'

import { isTypingTarget } from '@/composables/training/trainingMarkKeys'

export type SlideCommandKind =
  'new' | 'copy' | 'cut' | 'paste' | 'duplicate' | 'delete' | 'hide' | 'up' | 'down'

export interface SlideCommand {
  kind: SlideCommandKind
  indices: number[]
}

export type FilmstripKeyAction =
  | { kind: 'command'; command: SlideCommandKind }
  | { kind: 'step'; delta: number; extend: boolean }
  | { kind: 'edge'; end: 'first' | 'last' }
  | { kind: 'selectAll' }

export function filmstripKeyAction(event: KeyboardEvent): FilmstripKeyAction | null {
  const mod = event.ctrlKey || event.metaKey
  const key = event.key.toLowerCase()
  if (event.altKey) return null
  if (mod && !event.shiftKey) {
    if (key === 'c') return { kind: 'command', command: 'copy' }
    if (key === 'x') return { kind: 'command', command: 'cut' }
    if (key === 'v') return { kind: 'command', command: 'paste' }
    if (key === 'd') return { kind: 'command', command: 'duplicate' }
    if (key === 'm') return { kind: 'command', command: 'new' }
    if (key === 'a') return { kind: 'selectAll' }
    if (key === 'arrowup') return { kind: 'command', command: 'up' }
    if (key === 'arrowdown') return { kind: 'command', command: 'down' }
    return null
  }
  if (mod) return null
  if (key === 'delete' || key === 'backspace') return { kind: 'command', command: 'delete' }
  if (key === 'enter') return { kind: 'command', command: 'new' }
  if (key === 'arrowup' || key === 'arrowleft' || key === 'pageup') {
    return { kind: 'step', delta: -1, extend: event.shiftKey }
  }
  if (key === 'arrowdown' || key === 'arrowright' || key === 'pagedown') {
    return { kind: 'step', delta: 1, extend: event.shiftKey }
  }
  if (key === 'home') return { kind: 'edge', end: 'first' }
  if (key === 'end') return { kind: 'edge', end: 'last' }
  return null
}

function range(a: number, b: number): number[] {
  const lo = Math.min(a, b)
  return Array.from({ length: Math.abs(a - b) + 1 }, (_row, offset) => lo + offset)
}

export function useFilmstripSlides(options: {
  rootRef: Ref<HTMLElement | null>
  count: () => number
  selected: () => number
  readonly: () => boolean
  select: (index: number) => void
  run: (command: SlideCommand) => void
}) {
  const picks = ref<number[]>([])
  const menu = ref<{ x: number; y: number } | null>(null)
  let anchor = -1
  let active = false

  function picked(): number[] {
    const current = options.selected()
    const rows = picks.value.filter((index) => index < options.count())
    return rows.includes(current) ? rows : [current]
  }

  function isPicked(index: number): boolean {
    return picks.value.length > 1 && picks.value.includes(index)
  }

  watch([options.selected, options.count], ([current]) => {
    if (!picks.value.includes(current) || picks.value.some((row) => row >= options.count())) {
      picks.value = [current]
      anchor = current
    }
  })

  function show(index: number): void {
    if (index !== options.selected()) options.select(index)
  }

  function onPick(index: number, event: MouseEvent): void {
    active = true
    menu.value = null
    if (event.shiftKey) {
      if (anchor < 0) anchor = options.selected()
      picks.value = range(anchor, index)
      show(index)
      return
    }
    if (event.ctrlKey || event.metaKey) {
      const current = picked()
      const next = current.includes(index)
        ? current.filter((row) => row !== index)
        : [...current, index]
      if (!next.length) return
      picks.value = next
      anchor = index
      show(next.includes(index) ? index : next[next.length - 1])
      return
    }
    picks.value = [index]
    anchor = index
    show(index)
  }

  function runCommand(kind: SlideCommandKind): void {
    menu.value = null
    if (options.readonly() && kind !== 'copy') return
    const indices = picked()
    options.run({ kind, indices })
    if (kind !== 'up' && kind !== 'down') return
    const delta = kind === 'up' ? -1 : 1
    const edge = kind === 'up' ? 0 : options.count() - 1
    if (indices.includes(edge)) return
    picks.value = indices.map((index) => index + delta)
    anchor += delta
  }

  function stepTo(index: number, extend: boolean): void {
    const next = Math.min(options.count() - 1, Math.max(0, index))
    if (extend) {
      if (anchor < 0) anchor = options.selected()
      picks.value = range(anchor, next)
    } else {
      picks.value = [next]
      anchor = next
    }
    show(next)
  }

  function onKey(event: KeyboardEvent): void {
    if (!options.rootRef.value?.offsetParent || isTypingTarget(event.target)) return
    if (event.target instanceof Element && event.target.closest('[role="dialog"]')) return
    const action = filmstripKeyAction(event)
    if (!action) return
    if (
      !active &&
      !(action.kind === 'command' && action.command === 'new' && event.key !== 'Enter')
    )
      return
    event.preventDefault()
    if (action.kind === 'command') runCommand(action.command)
    else if (action.kind === 'selectAll') picks.value = range(0, options.count() - 1)
    else if (action.kind === 'edge') stepTo(action.end === 'first' ? 0 : options.count() - 1, false)
    else stepTo(options.selected() + action.delta, action.extend)
  }

  function openMenu(index: number, event: MouseEvent): void {
    event.preventDefault()
    active = true
    if (!picked().includes(index)) {
      picks.value = [index]
      anchor = index
      show(index)
    }
    menu.value = { x: event.clientX, y: event.clientY }
  }

  function onDocPointer(event: PointerEvent): void {
    const target = event.target
    if (!(target instanceof Element) || target.closest('.slide-menu')) return
    menu.value = null
    active = Boolean(options.rootRef.value?.contains(target))
  }

  function onDocFocus(event: FocusEvent): void {
    const target = event.target
    if (target instanceof Element && !options.rootRef.value?.contains(target)) active = false
  }

  onMounted(() => {
    document.addEventListener('pointerdown', onDocPointer)
    document.addEventListener('focusin', onDocFocus)
    window.addEventListener('keydown', onKey, true)
  })

  onUnmounted(() => {
    document.removeEventListener('pointerdown', onDocPointer)
    document.removeEventListener('focusin', onDocFocus)
    window.removeEventListener('keydown', onKey, true)
  })

  return { picks, menu, picked, isPicked, onPick, openMenu, runCommand }
}
