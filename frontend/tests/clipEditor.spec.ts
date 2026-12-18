import { describe, expect, it } from 'vitest'

import { editorClock, useClipEditor, validRange } from '@/utils/clipEditor'

const a = { id: 'a', title: 'First', start_ms: 2000, end_ms: 5000 }
const b = { id: 'b', title: 'Second', start_ms: 1000, end_ms: null }

function setup() {
  let id = 0
  const editor = useClipEditor(() => `new-${++id}`)
  editor.reset('Lesson', [a, b], 9000)
  return editor
}

describe('clip editor', () => {
  it('preserves left IDs and the persisted ancestor through multiple splits and redo', () => {
    const e = setup()
    e.sourceMs.value = 3000
    e.split()
    e.sourceMs.value = 4000
    e.split()
    const result = [
      { ...a, end_ms: 3000 },
      { ...a, id: 'new-1', start_ms: 3000, end_ms: 4000, split_from: 'a' },
      { ...a, id: 'new-2', start_ms: 4000, split_from: 'a' },
      b,
    ]
    expect(e.slices.value).toEqual(result)
    e.travel('undo')
    expect(e.selected.value?.id).toBe('new-1')
    expect(e.sourceMs.value).toBe(4000)
    e.travel('redo')
    expect(e.slices.value).toEqual(result)
    e.duplicate()
    expect(e.selected.value).toEqual({ ...a, id: 'new-3', start_ms: 4000 })
  })

  it('pastes inside a slice as one undoable splice, with no copied ancestry', () => {
    const e = setup()
    e.sourceMs.value = 3500
    e.split()
    e.copy()
    e.select(b, 2000)
    e.paste()
    expect(e.slices.value.slice(2)).toEqual([
      { ...b, end_ms: 2000 },
      { ...a, id: 'new-2', start_ms: 3500 },
      { ...b, id: 'new-3', start_ms: 2000, split_from: 'b' },
    ])
    e.sourceMs.value = 4000
    e.split()
    expect(e.selected.value).toEqual({ ...a, id: 'new-4', start_ms: 4000 })
    e.travel('undo')
    e.travel('undo')
    expect(e.slices.value).toHaveLength(3)
    expect(e.selected.value).toEqual(b)
    e.paste()
    expect(e.canRedo.value).toBe(false)
  })

  it('moves a cut slice once, then pastes independent copies at boundaries', () => {
    const e = setup()
    e.remove(true)
    e.sourceMs.value = 9000
    e.paste()
    expect(e.slices.value).toEqual([b, a])
    e.paste()
    expect(e.slices.value).toEqual([b, { ...a, id: 'new-1' }, a])
    e.move(1, 0)
    expect(e.selected.value?.id).toBe('new-1')
    e.remove()
    e.move(1, 0)
    expect(e.dirty.value).toBe(false)
  })

  it('allows an empty timeline, restores cut IDs and appends open-ended recordings', () => {
    const e = setup()
    e.remove()
    e.remove(true)
    expect(e.selected.value).toBeUndefined()
    e.paste()
    expect(e.slices.value).toEqual([b])
    e.append('Whole')
    e.sourceMs.value = 20
    e.split()
    expect(e.selected.value).toEqual({ id: 'new-2', title: 'Whole', start_ms: 20, end_ms: null })
    e.reset('Saved', e.slices.value, 9000, true)
    expect(e.canUndo.value || e.dirty.value || e.canPaste.value).toBe(false)
    expect(e.selected.value?.id).toBe('new-2')
    e.sourceMs.value = 50
    e.split()
    expect(e.selected.value?.split_from).toBe('new-2')
  })

  it('coalesces a drag or typing session, but not separate edits', () => {
    const e = setup()
    e.trim(2100, 5000, 'start')
    e.trim(2200, 5000, 'start')
    e.finishGroup()
    e.rename('A')
    e.rename('AB')
    e.finishGroup()
    e.title.value = 'New'
    e.travel('undo')
    expect(e.title.value).toBe('Lesson')
    e.travel('undo')
    expect(e.selected.value).toEqual({ ...a, start_ms: 2200 })
    e.travel('undo')
    expect(e.dirty.value).toBe(false)
    e.rename('  ')
    expect(e.valid.value).toBe(false)
  })

  it('rejects invalid times and no-op splits without committing history', () => {
    const e = setup()
    for (const ms of [0, 2000, 5000, 9000]) {
      e.sourceMs.value = ms
      e.split()
    }
    expect(e.trim(-1, 5000)).toBe(false)
    expect(e.trim(0, 9001)).toBe(false)
    expect(e.trim(9000, null)).toBe(false)
    expect(e.canUndo.value).toBe(false)
    expect(validRange(2000, 2000, 0)).toBe(false)
    expect(validRange(2000, null, 0)).toBe(true)
    expect(validRange(2000, 2001, 2001)).toBe(true)
    expect(validRange(1.1, 2000, 0)).toBe(false)
    expect(editorClock(3600021)).toBe('60:00.021')
  })
})
