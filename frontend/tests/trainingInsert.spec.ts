import { describe, expect, it } from 'vitest'

import {
  addOverlay,
  blankPageStep,
  removeCourseOverlay,
} from '@/composables/training/trainingBuilderSteps'
import {
  blankTable,
  insertFieldLabel,
  resizeEmoji,
  resizeShapeCorner,
  shapeCornerRadius,
  tableMatrix,
  tableSize,
  writeTableCell,
} from '@/config/trainingInsert'

describe('course builder insert objects', () => {
  it('places a plain text box, a shape, and a table', () => {
    const step = blankPageStep(0)
    addOverlay(step, 'text', { form: 'box', text: '' })
    addOverlay(step, 'shape', { form: 'ellipse' })
    addOverlay(step, 'table', tableSize(2, 3))
    expect(step.overlays?.map((row) => row.kind)).toEqual(['text', 'shape', 'table'])
    expect(step.overlays?.[0]?.form).toBe('box')
    expect(step.overlays?.[1]).toMatchObject({ form: 'ellipse', ink: '#ffffff' })
    expect(tableMatrix(step.overlays?.[2]?.text)).toEqual(blankTable(2, 3))
  })

  it('writes one table cell and formats live fields', () => {
    const next = writeTableCell(JSON.stringify(blankTable(2, 2)), 1, 0, '课')
    expect(tableMatrix(next)[1]?.[0]).toBe('课')
    const now = new Date('2026-12-02T07:04:00Z')
    expect(insertFieldLabel('slide', 4, now, 'en-US')).toBe('4')
    expect(insertFieldLabel('time', 1, now, 'en-US')).toBe('15:04')
    expect(insertFieldLabel('date', 1, now, 'en-US')).toContain('2026')
  })

  it('adjusts a rounded corner, resizes a symbol, and removes the object', () => {
    const step = blankPageStep(0)
    addOverlay(step, 'shape', { form: 'round' })
    addOverlay(step, 'emoji', { glyph: '★', x: 40, y: 40 })
    const shape = step.overlays?.[0]
    const symbol = step.overlays?.[1]
    expect(shape && shapeCornerRadius(shape)).toBe(16)
    if (shape) resizeShapeCorner(shape, 39 + 0.3 * 22)
    expect(shape?.r).toBe(30)
    if (symbol) resizeEmoji(symbol, 55, 40)
    expect(symbol?.size).toBe(30)
    expect(shape && removeCourseOverlay(step, shape)).toBe(true)
    expect(step.overlays?.map((row) => row.kind)).toEqual(['emoji'])
  })
})
