import { describe, expect, it } from 'vitest'

import { textBubbleFaceStyle } from '@/config/trainingTextBubbles'
import {
  TRAINING_TEXT_LEADING_DEFAULT,
  applyTextFormat,
  applyTextList,
  continueTextList,
  renumberTextList,
  textFont,
  textFontStack,
  textLeading,
  toggleTextList,
} from '@/config/trainingTextFormat'
import type { TrainingStepOverlay } from '@/types/training'

function box(extra: Partial<TrainingStepOverlay> = {}): TrainingStepOverlay {
  return { kind: 'text', x: 50, y: 50, ...extra }
}

describe('font and leading', () => {
  it('falls back to sans and the default leading for unknown values', () => {
    const overlay = box({ font: 'serif', leading: 1.5 })
    expect(textFont(overlay)).toBe('serif')
    expect(textLeading(overlay)).toBe(1.5)
    expect(textFont(box())).toBe('sans')
    expect(textLeading(box({ leading: 7 }))).toBe(TRAINING_TEXT_LEADING_DEFAULT)
  })

  it('stores only non-default choices', () => {
    const overlay = box()
    applyTextFormat(overlay, { font: 'kai' })
    applyTextFormat(overlay, { leading: 2 })
    expect([overlay.font, overlay.leading]).toEqual(['kai', 2])
    applyTextFormat(overlay, { font: 'sans' })
    applyTextFormat(overlay, { leading: TRAINING_TEXT_LEADING_DEFAULT })
    expect(overlay.font).toBeUndefined()
    expect(overlay.leading).toBeUndefined()
  })

  it('feeds the face style', () => {
    const style = textBubbleFaceStyle(box({ font: 'mono', leading: 1.2 }))
    expect(style.fontFamily).toBe(textFontStack(box({ font: 'mono' })))
    expect(style.lineHeight).toBe('1.2')
  })
})

describe('lists', () => {
  it('adds, switches and removes markers on non-empty lines', () => {
    expect(applyTextList('a\n\nb', 'bullet')).toBe('• a\n\n• b')
    expect(applyTextList('• a\n• b', 'number')).toBe('1. a\n2. b')
    expect(applyTextList('1. a\n2. b', null)).toBe('a\nb')
  })

  it('toggles a list kind off when picked again', () => {
    const overlay = box({ text: 'a\nb' })
    toggleTextList(overlay, 'number')
    expect([overlay.list, overlay.text]).toEqual(['number', '1. a\n2. b'])
    toggleTextList(overlay, 'number')
    expect(overlay.list).toBeUndefined()
    expect(overlay.text).toBe('a\nb')
  })

  it('continues a numbered list on Enter and renumbers the rest', () => {
    const text = '1. a\n2. b'
    const next = continueTextList(text, 4, 'number')
    expect(next.text).toBe('1. a\n2. \n3. b')
    expect(next.caret).toBe(8)
  })

  it('ends the item when Enter is pressed on an empty marker', () => {
    const next = continueTextList('• a\n• ', 6, 'bullet')
    expect(next.text).toBe('• a\n')
    expect(next.caret).toBe(4)
  })

  it('renumbers after an edit and keeps the caret by its character', () => {
    const next = renumberTextList('1. a\nb', 6, 'number')
    expect(next.text).toBe('1. a\n2. b')
    expect(next.caret).toBe(9)
  })
})
