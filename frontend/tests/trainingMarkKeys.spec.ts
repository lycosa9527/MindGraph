import { afterEach, describe, expect, it } from 'vitest'

import {
  canCopyOverlay,
  clearCopiedOverlay,
  copyOverlays,
  hasCopiedOverlay,
  markKeyAction,
  nudgeOverlay,
  placeOverlayCopies,
  toggleMarkStyle,
} from '@/composables/training/trainingMarkKeys'
import type { TrainingCourseStep, TrainingStepOverlay } from '@/types/training'

function key(init: KeyboardEventInit): KeyboardEvent {
  return new KeyboardEvent('keydown', init)
}

function page(overlays: TrainingStepOverlay[] = []): TrainingCourseStep {
  return { position: 0, type: 'page', overlays }
}

afterEach(() => {
  clearCopiedOverlay()
})

describe('markKeyAction', () => {
  it('maps clipboard, duplicate and delete keys', () => {
    expect(markKeyAction(key({ key: 'c', ctrlKey: true }))).toEqual({ kind: 'copy' })
    expect(markKeyAction(key({ key: 'X', metaKey: true }))).toEqual({ kind: 'cut' })
    expect(markKeyAction(key({ key: 'v', ctrlKey: true }))).toEqual({ kind: 'paste' })
    expect(markKeyAction(key({ key: 'd', ctrlKey: true }))).toEqual({ kind: 'duplicate' })
    expect(markKeyAction(key({ key: 'Delete' }))).toEqual({ kind: 'delete' })
  })

  it('nudges by a small step, and a big one with Shift', () => {
    expect(markKeyAction(key({ key: 'ArrowLeft' }))).toEqual({ kind: 'nudge', dx: -0.5, dy: 0 })
    expect(markKeyAction(key({ key: 'ArrowDown', shiftKey: true }))).toEqual({
      kind: 'nudge',
      dx: 0,
      dy: 5,
    })
  })

  it('maps select all, grouping and layer order', () => {
    expect(markKeyAction(key({ key: 'a', ctrlKey: true }))).toEqual({ kind: 'selectAll' })
    expect(markKeyAction(key({ key: 'g', ctrlKey: true }))).toEqual({ kind: 'group' })
    expect(markKeyAction(key({ key: 'G', ctrlKey: true, shiftKey: true }))).toEqual({
      kind: 'ungroup',
    })
    expect(markKeyAction(key({ key: ']', code: 'BracketRight', ctrlKey: true }))).toEqual({
      kind: 'order',
      how: 'forward',
    })
    expect(
      markKeyAction(key({ key: '{', code: 'BracketLeft', ctrlKey: true, shiftKey: true }))
    ).toEqual({ kind: 'order', how: 'back' })
  })

  it('toggles bold and italic like PowerPoint across picked text and shapes', () => {
    expect(markKeyAction(key({ key: 'b', ctrlKey: true }))).toEqual({
      kind: 'style',
      style: 'bold',
    })
    expect(markKeyAction(key({ key: 'i', metaKey: true }))).toEqual({
      kind: 'style',
      style: 'italic',
    })
    const text: TrainingStepOverlay = { kind: 'text', x: 0, y: 0, bold: true }
    const shape: TrainingStepOverlay = { kind: 'shape', x: 0, y: 0 }
    const emoji: TrainingStepOverlay = { kind: 'emoji', x: 0, y: 0 }
    expect(toggleMarkStyle([emoji], 'bold')).toBe(false)
    expect(toggleMarkStyle([text, shape, emoji], 'bold')).toBe(true)
    expect([text.bold, shape.bold, emoji.bold]).toEqual([true, true, undefined])
    toggleMarkStyle([text, shape], 'bold')
    expect([text.bold, shape.bold]).toEqual([false, false])
  })

  it('nudges finer with Ctrl, as PowerPoint does', () => {
    expect(markKeyAction(key({ key: 'ArrowLeft', ctrlKey: true }))).toEqual({
      kind: 'nudge',
      dx: -0.1,
      dy: 0,
    })
  })

  it('walks objects with Tab and edits with F2 or Enter', () => {
    expect(markKeyAction(key({ key: 'Tab' }))).toEqual({ kind: 'cycle', back: false })
    expect(markKeyAction(key({ key: 'Tab', shiftKey: true }))).toEqual({
      kind: 'cycle',
      back: true,
    })
    expect(markKeyAction(key({ key: 'F2' }))).toEqual({ kind: 'edit' })
    expect(markKeyAction(key({ key: 'Enter' }))).toEqual({ kind: 'edit' })
    expect(markKeyAction(key({ key: 'Enter', shiftKey: true }))).toBeNull()
  })

  it('leaves other chords alone', () => {
    expect(markKeyAction(key({ key: 'z', ctrlKey: true }))).toBeNull()
    expect(markKeyAction(key({ key: 'ArrowLeft', ctrlKey: true, shiftKey: true }))).toBeNull()
    expect(markKeyAction(key({ key: 'Tab', ctrlKey: true }))).toBeNull()
    expect(markKeyAction(key({ key: 'c' }))).toBeNull()
  })
})

describe('nudgeOverlay', () => {
  it('keeps a text box on the page', () => {
    const box: TrainingStepOverlay = { kind: 'text', x: 10, y: 50, w: 20, h: 10 }
    nudgeOverlay(box, -5, 0)
    expect(box.x).toBe(10)
  })

  it('moves both ends of an arrow', () => {
    const arrow: TrainingStepOverlay = { kind: 'arrow', x: 10, y: 10, x2: 20, y2: 20 }
    nudgeOverlay(arrow, 5, 0)
    expect([arrow.x, arrow.x2]).toEqual([15, 25])
  })
})

describe('copy and paste', () => {
  it('pastes a shifted copy with a fresh id and no layout slot or voice timing', () => {
    const source: TrainingStepOverlay = {
      id: 'a',
      kind: 'text',
      x: 40,
      y: 40,
      w: 20,
      h: 10,
      text: 'Hi',
      slot: 'title',
      anim: { effect: 'fade', duration: 500, order: 1, at: 1200, cue: 2 },
    }
    const step = page([source])
    expect(copyOverlays([source], step)).toBe(true)
    const [pasted] = placeOverlayCopies(step)
    expect(step.overlays).toHaveLength(2)
    expect(pasted?.id).toBeTruthy()
    expect(pasted?.id).not.toBe('a')
    expect(pasted?.slot).toBeUndefined()
    expect(pasted?.anim).toEqual({ effect: 'fade', duration: 500, order: 1 })
    expect([pasted?.x, pasted?.y]).toEqual([43, 43])
    expect(source.slot).toBe('title')
  })

  it('pastes in place on another slide or after a cut, cascading each further paste', () => {
    const source: TrainingStepOverlay = { kind: 'emoji', glyph: '⭐', x: 10, y: 10 }
    const home = page([source])
    const other = page()
    copyOverlays([source], home)
    expect(placeOverlayCopies(home).map((row) => row.x)).toEqual([13])
    expect(placeOverlayCopies(home).map((row) => row.x)).toEqual([16])
    expect(placeOverlayCopies(other).map((row) => row.x)).toEqual([10])
    expect(placeOverlayCopies(other).map((row) => row.x)).toEqual([13])
    copyOverlays([source], home, true)
    expect(placeOverlayCopies(home).map((row) => row.x)).toEqual([10])
  })

  it('never copies the slide topic panel or the spotlight', () => {
    const topics: TrainingStepOverlay = { kind: 'topics', x: 10, y: 10 }
    expect(canCopyOverlay(topics)).toBe(false)
    expect(canCopyOverlay({ kind: 'spotlight', x: 50, y: 50 })).toBe(false)
    expect(copyOverlays([topics])).toBe(false)
    expect(hasCopiedOverlay()).toBe(false)
    expect(placeOverlayCopies(page(), [topics])).toEqual([])
  })

  it('gives pasted groups a new group id shared by the copies', () => {
    const a: TrainingStepOverlay = { kind: 'emoji', glyph: '⭐', x: 10, y: 10, group: 'g1' }
    const b: TrainingStepOverlay = { kind: 'emoji', glyph: '⭐', x: 20, y: 10, group: 'g1' }
    const step = page([a, b])
    const copies = placeOverlayCopies(step, [a, b])
    expect(copies).toHaveLength(2)
    expect(copies[0].group).toBeTruthy()
    expect(copies[0].group).not.toBe('g1')
    expect(copies[1].group).toBe(copies[0].group)
  })
})
