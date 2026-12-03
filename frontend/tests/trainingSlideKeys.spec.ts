import { describe, expect, it } from 'vitest'

import { slideshowKeyAction } from '@/composables/training/trainingSlideshowKeys'
import { filmstripKeyAction } from '@/composables/training/useFilmstripSlides'

function key(init: KeyboardEventInit): KeyboardEvent {
  return new KeyboardEvent('keydown', init)
}

describe('slideshowKeyAction', () => {
  it('steps with arrows, Space, PageDown and Enter', () => {
    for (const name of ['ArrowRight', 'ArrowDown', 'PageDown', ' ', 'Enter']) {
      expect(slideshowKeyAction(key({ key: name }), '')).toEqual({ kind: 'next' })
    }
    for (const name of ['ArrowLeft', 'ArrowUp', 'PageUp', 'Backspace']) {
      expect(slideshowKeyAction(key({ key: name }), '')).toEqual({ kind: 'prev' })
    }
  })

  it('jumps to the ends and to a typed slide number', () => {
    expect(slideshowKeyAction(key({ key: 'Home' }), '')).toEqual({ kind: 'first' })
    expect(slideshowKeyAction(key({ key: 'End' }), '')).toEqual({ kind: 'last' })
    expect(slideshowKeyAction(key({ key: '4' }), '1')).toEqual({ kind: 'digit', digit: '4' })
    expect(slideshowKeyAction(key({ key: 'Enter' }), '14')).toEqual({ kind: 'goto', slide: 14 })
  })

  it('blanks the screen and leaves modified keys alone', () => {
    expect(slideshowKeyAction(key({ key: 'b' }), '')).toEqual({ kind: 'screen', tone: 'black' })
    expect(slideshowKeyAction(key({ key: 'W' }), '')).toEqual({ kind: 'screen', tone: 'white' })
    expect(slideshowKeyAction(key({ key: 'Escape' }), '')).toEqual({ kind: 'close' })
    expect(slideshowKeyAction(key({ key: 'ArrowRight', ctrlKey: true }), '')).toBeNull()
  })
})

describe('filmstripKeyAction', () => {
  it('maps clipboard, new slide and move shortcuts', () => {
    expect(filmstripKeyAction(key({ key: 'c', ctrlKey: true }))).toEqual({
      kind: 'command',
      command: 'copy',
    })
    expect(filmstripKeyAction(key({ key: 'm', ctrlKey: true }))).toEqual({
      kind: 'command',
      command: 'new',
    })
    expect(filmstripKeyAction(key({ key: 'ArrowUp', ctrlKey: true }))).toEqual({
      kind: 'command',
      command: 'up',
    })
    expect(filmstripKeyAction(key({ key: 'Delete' }))).toEqual({
      kind: 'command',
      command: 'delete',
    })
  })

  it('steps and extends the selection with arrows', () => {
    expect(filmstripKeyAction(key({ key: 'ArrowDown', shiftKey: true }))).toEqual({
      kind: 'step',
      delta: 1,
      extend: true,
    })
    expect(filmstripKeyAction(key({ key: 'Home' }))).toEqual({ kind: 'edge', end: 'first' })
    expect(filmstripKeyAction(key({ key: 'a', ctrlKey: true }))).toEqual({ kind: 'selectAll' })
    expect(filmstripKeyAction(key({ key: 'c', altKey: true }))).toBeNull()
  })
})
