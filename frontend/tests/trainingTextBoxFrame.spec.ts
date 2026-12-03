import { describe, expect, it } from 'vitest'

import { markKeyAction } from '@/composables/training/trainingMarkKeys'
import {
  TRAINING_TEXT_STROKE_NONE,
  fitTextBubbleHeight,
  resizeTextBubbleFrom,
  setTextBubbleStroke,
  textBoxEdges,
  textBubbleBox,
  textBubbleHasStroke,
} from '@/config/trainingTextBubbles'
import type { TrainingStepOverlay } from '@/types/training'

function freeBox(): TrainingStepOverlay {
  return { kind: 'text', form: 'box', x: 50, y: 50, w: 20, h: 10 }
}

function slotBox(): TrainingStepOverlay {
  return { ...freeBox(), slot: 'title' }
}

describe('resize handles', () => {
  it('keeps the right edge when dragging the left handle', () => {
    const box = freeBox()
    resizeTextBubbleFrom(box, 'w', 30, 50)
    expect(box.w).toBe(30)
    expect((box.x ?? 0) + (box.w ?? 0) / 2).toBe(60)
  })

  it('keeps the top edge when dragging the bottom of a fixed-size box', () => {
    const box = slotBox()
    resizeTextBubbleFrom(box, 's', 50, 65)
    expect(box.h).toBe(20)
    expect((box.y ?? 0) - (box.h ?? 0) / 2).toBe(45)
  })

  it('only changes width on auto-fit boxes, even from a corner', () => {
    const box = freeBox()
    resizeTextBubbleFrom(box, 'se', 70, 90)
    expect([box.w, box.h, box.y]).toEqual([30, 10, 50])
    expect(textBoxEdges(box)).not.toContain('n')
    expect(textBoxEdges(slotBox())).toHaveLength(8)
  })
})

describe('auto-fit height', () => {
  it('grows downward from a fixed top edge', () => {
    const box = freeBox()
    expect(fitTextBubbleHeight(box, 18)).toBe(true)
    expect([box.h, box.y]).toEqual([18, 54])
    expect(fitTextBubbleHeight(box, 18.1)).toBe(false)
  })
})

describe('outline', () => {
  it('can be turned off and back on', () => {
    const box = freeBox()
    setTextBubbleStroke(box, TRAINING_TEXT_STROKE_NONE)
    expect(textBubbleHasStroke(box)).toBe(false)
    expect(textBubbleBox(box).borderColor).toBe('transparent')
    setTextBubbleStroke(box, '#1D4ED8')
    expect(textBubbleHasStroke(box)).toBe(true)
    expect(textBubbleBox(box).borderColor).toBe('#1d4ed8')
  })
})

describe('escape', () => {
  it('maps a bare Escape to deselect', () => {
    expect(markKeyAction(new KeyboardEvent('keydown', { key: 'Escape' }))).toEqual({
      kind: 'deselect',
    })
  })
})
