import { describe, expect, it } from 'vitest'

import {
  applyMarkFormat,
  canPaintFormat,
  pickMarkFormat,
} from '@/composables/training/trainingFormatPainter'
import { markKeyAction } from '@/composables/training/trainingMarkKeys'
import {
  cropImageFrom,
  imageCrop,
  imageInnerStyle,
  imageMarkSize,
  resetImageCrop,
} from '@/config/trainingImageMark'
import {
  insertShapeForm,
  shadeTableCell,
  spliceTableShade,
  tableDeleteCol,
  tableDeleteRow,
  tableInsertCol,
  tableInsertRow,
  tableMatrix,
  tableShade,
} from '@/config/trainingInsert'
import {
  shapeDashArray,
  shapeFill,
  shapeHasFill,
  shapePath,
  shapeTextColor,
} from '@/config/trainingShapes'
import { resizeTextBubbleFrom } from '@/config/trainingTextBubbles'
import type { TrainingStepOverlay } from '@/types/training'

function formatOf(overlay: TrainingStepOverlay) {
  const format = pickMarkFormat(overlay)
  if (!format) throw new Error('no format')
  return format
}

describe('picture objects', () => {
  it('sizes a picture at its own proportions on the 16:9 page', () => {
    expect(imageMarkSize(1600, 900)).toEqual({ w: 36, h: 36 })
    const tall = imageMarkSize(600, 1200)
    expect(tall.h).toBe(56)
    expect(tall.w).toBeCloseTo(15.8, 1)
  })

  it('crops from one side while the shown part keeps its scale', () => {
    const image: TrainingStepOverlay = { kind: 'image', x: 50, y: 50, w: 40, h: 40 }
    cropImageFrom(image, 'e', 60, 50)
    expect(imageCrop(image).r).toBe(0.25)
    expect(image.w).toBe(30)
    expect(image.x).toBe(45)
    expect(imageInnerStyle(image).width).toBe(`${100 / 0.75}%`)
    resetImageCrop(image)
    expect(image.crop).toBeNull()
    expect(image.w).toBe(40)
  })

  it('keeps proportions when a ratio is given', () => {
    const box: TrainingStepOverlay = { kind: 'image', x: 50, y: 50, w: 40, h: 20 }
    resizeTextBubbleFrom(box, 'se', 80, 62, 2)
    expect(box.w).toBe(50)
    expect(box.h).toBe(25)
  })
})

describe('shapes', () => {
  it('knows the new forms and falls back to a rectangle', () => {
    expect(insertShapeForm('star')).toBe('star')
    expect(insertShapeForm('box')).toBe('rect')
    expect(shapePath('arrow', 0)).toContain('M2 30')
  })

  it('reads fill, dash and a readable text colour', () => {
    expect(shapeFill({ kind: 'shape', ink: 'none' })).toBe('transparent')
    expect(shapeDashArray({ kind: 'shape', weight: 2, dash: 'dash' })).toBe('6 4')
    expect(shapeDashArray({ kind: 'shape' })).toBeUndefined()
    expect(shapeTextColor({ kind: 'shape', ink: '#1c1917' })).toBe('#ffffff')
    expect(shapeTextColor({ kind: 'shape', ink: '#fafaf9' })).toBe('#1c1917')
  })
})

describe('tables', () => {
  const grid = JSON.stringify([
    ['a', 'b'],
    ['c', 'd'],
  ])

  it('inserts and deletes rows and columns', () => {
    expect(tableMatrix(tableInsertRow(grid, 1))).toEqual([
      ['a', 'b'],
      ['', ''],
      ['c', 'd'],
    ])
    expect(tableMatrix(tableInsertCol(grid, 0))).toEqual([
      ['', 'a', 'b'],
      ['', 'c', 'd'],
    ])
    expect(tableMatrix(tableDeleteRow(grid, 0))).toEqual([['c', 'd']])
    expect(tableMatrix(tableDeleteCol(grid, 1))).toEqual([['a'], ['c']])
  })

  it('refuses to drop the last row or column', () => {
    expect(tableDeleteRow(JSON.stringify([['a', 'b']]), 0)).toBeNull()
    expect(tableDeleteCol(JSON.stringify([['a'], ['b']]), 0)).toBeNull()
  })

  it('shades single cells and keeps shading aligned with row / column edits', () => {
    const table: TrainingStepOverlay = {
      kind: 'table',
      text: JSON.stringify([
        ['a', 'b'],
        ['c', 'd'],
      ]),
    }
    expect(tableShade(table)).toEqual([
      ['', ''],
      ['', ''],
    ])
    table.shade = shadeTableCell(table, 1, 0, '#e7e5e4')
    expect(table.shade).toEqual([
      ['', ''],
      ['#e7e5e4', ''],
    ])
    expect(spliceTableShade(tableShade(table), 'row', 0, false)).toEqual([
      ['', ''],
      ['', ''],
      ['#e7e5e4', ''],
    ])
    expect(spliceTableShade(tableShade(table), 'col', 0, true)).toEqual([[''], ['']])
    expect(shadeTableCell(table, 1, 0, '')).toBeUndefined()
  })
})

describe('format painter', () => {
  it('copies every style between objects of the same kind', () => {
    const from: TrainingStepOverlay = { kind: 'shape', ink: '#e7e5e4', weight: 6, dash: 'dot' }
    const to: TrainingStepOverlay = { kind: 'shape', ink: '#ffffff', bold: true }
    expect(applyMarkFormat(to, formatOf(from))).toBe(true)
    expect(to).toEqual({ kind: 'shape', ink: '#e7e5e4', weight: 6, dash: 'dot' })
  })

  it('only copies text styling across kinds', () => {
    const from: TrainingStepOverlay = { kind: 'text', ink: '#dc2626', size: 24, bold: true }
    const to: TrainingStepOverlay = { kind: 'shape', ink: '#ffffff' }
    applyMarkFormat(to, formatOf(from))
    expect(to).toEqual({ kind: 'shape', ink: '#ffffff', size: 24, bold: true })
    expect(canPaintFormat({ kind: 'arrow' })).toBe(false)
  })

  it('maps Ctrl+Shift+C / V to copy and paste formatting', () => {
    const copy = new KeyboardEvent('keydown', { key: 'C', ctrlKey: true, shiftKey: true })
    const paste = new KeyboardEvent('keydown', { key: 'V', ctrlKey: true, shiftKey: true })
    expect(markKeyAction(copy)).toEqual({ kind: 'copyFormat' })
    expect(markKeyAction(paste)).toEqual({ kind: 'pasteFormat' })
  })
})

describe('line shape', () => {
  it('draws a diagonal stroke with no fill', () => {
    const line: TrainingStepOverlay = { kind: 'shape', form: 'line', ink: '#e7e5e4' }
    expect(insertShapeForm(line.form)).toBe('line')
    expect(shapePath('line', 0)).toBe('M2 98 L98 2')
    expect(shapeHasFill(line)).toBe(false)
    expect(shapeHasFill({ kind: 'shape', form: 'rect' })).toBe(true)
  })
})
