import { describe, expect, it } from 'vitest'

import { markMenuFlags } from '@/composables/training/trainingMarkMenu'
import type { TrainingStepOverlay } from '@/types/training'

function row(
  kind: TrainingStepOverlay['kind'],
  extra: Partial<TrainingStepOverlay> = {}
): TrainingStepOverlay {
  return { kind, ...extra }
}

describe('slide object right-click', () => {
  it('offers paste and nothing else on the empty page', () => {
    expect(markMenuFlags([], false)).toMatchObject({
      count: 0,
      canPaste: false,
      canEdit: false,
      canFormat: false,
      canArrange: false,
      canCopy: false,
    })
  })

  it('lets a text box be edited and formatted', () => {
    expect(markMenuFlags([row('text')], true)).toMatchObject({
      canEdit: true,
      canFormat: true,
      canArrange: true,
      canCopy: true,
      canPaint: true,
      canPaste: true,
    })
  })

  it('formats a line but does not offer text editing', () => {
    expect(markMenuFlags([row('shape', { form: 'line' })], false)).toMatchObject({
      canEdit: false,
      canFormat: true,
    })
    expect(markMenuFlags([row('shape', { form: 'rect' })], false).canEdit).toBe(true)
  })

  it('formats a picture and a table, and edits only the table', () => {
    expect(markMenuFlags([row('image')], false)).toMatchObject({
      canEdit: false,
      canFormat: true,
      canPaint: false,
    })
    expect(markMenuFlags([row('table')], false)).toMatchObject({
      canEdit: true,
      canFormat: true,
    })
  })

  it('arranges an arrow without a format pane', () => {
    expect(markMenuFlags([row('arrow')], false)).toMatchObject({
      canEdit: false,
      canFormat: false,
      canArrange: true,
      canCopy: true,
    })
  })

  it('arranges a selection and keeps format for a single object only', () => {
    const flags = markMenuFlags([row('text'), row('shape')], false)
    expect(flags).toMatchObject({
      count: 2,
      canEdit: false,
      canFormat: false,
      canArrange: true,
      grouped: false,
    })
    expect(markMenuFlags([row('text', { group: 'g1' })], false).grouped).toBe(true)
  })

  it('animates a text box and leaves the topic card to its rows', () => {
    expect(markMenuFlags([row('text')], false).canAnimate).toBe(true)
    expect(markMenuFlags([row('topics')], false).canAnimate).toBe(false)
    expect(markMenuFlags([], false).canAnimate).toBe(false)
  })
})
