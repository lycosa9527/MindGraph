import { describe, expect, it } from 'vitest'

import {
  editInMarkFrame,
  markRotateVar,
  markRotation,
  snapLineEnd,
  turnMark,
} from '@/config/trainingMarkRotate'
import { resizeTextBubbleFrom } from '@/config/trainingTextBubbles'
import type { TrainingStepOverlay } from '@/types/training'

describe('slide object rotation', () => {
  it('normalises the stored angle and only sets the CSS variable when turned', () => {
    expect(markRotation({ kind: 'shape' })).toBe(0)
    expect(markRotation({ kind: 'shape', rot: -90 })).toBe(270)
    expect(markRotation({ kind: 'shape', rot: 450 })).toBe(90)
    expect(markRotateVar({ kind: 'shape' })).toEqual({})
    expect(markRotateVar({ kind: 'shape', rot: 30 })).toEqual({ '--mark-rot': '30deg' })
  })

  it('turns the top toward the pointer and snaps with Shift', () => {
    const overlay: TrainingStepOverlay = { kind: 'shape', x: 50, y: 50, rot: 40 }
    turnMark(overlay, 60, 50, false)
    expect(overlay.rot).toBe(90)
    turnMark(overlay, 60, 45, true)
    expect(overlay.rot).toBe(75)
    turnMark(overlay, 50, 40, false)
    expect(overlay.rot).toBeUndefined()
  })

  it('resizes a turned object in its own frame and keeps the opposite corner fixed', () => {
    const overlay: TrainingStepOverlay = { kind: 'shape', x: 50, y: 50, w: 20, h: 10, rot: 180 }
    editInMarkFrame(overlay, 35, 40, (x, y) => resizeTextBubbleFrom(overlay, 'se', x, y))
    expect(overlay.w).toBeCloseTo(25)
    expect(overlay.h).toBeCloseTo(15)
    expect(overlay.x).toBeCloseTo(47.5)
    expect(overlay.y).toBeCloseTo(47.5)
  })

  it('keeps a Shift-dragged arrow end on 15° steps from the other end', () => {
    const flat = snapLineEnd(10, 50, 60, 52)
    expect(flat.x).toBeCloseTo(60.03, 1)
    expect(flat.y).toBeCloseTo(50)
    const upright = snapLineEnd(50, 10, 51, 60)
    expect(upright.x).toBeCloseTo(50)
    expect(snapLineEnd(5, 5, 5, 5)).toEqual({ x: 5, y: 5 })
  })
})
