import { describe, expect, it } from 'vitest'

import {
  TRAINING_SUBTITLE_DEFAULT,
  estimateSpeechSeconds,
  resolveSubtitle,
  subtitlePhraseAt,
  subtitlePhrases,
} from '@/config/trainingSubtitles'
import type { TrainingCourseStep } from '@/types/training'

describe('subtitlePhrases', () => {
  it('splits Chinese sentences at their end marks', () => {
    expect(subtitlePhrases('大家好。欢迎来到课程！我们开始吧？')).toEqual([
      '大家好。',
      '欢迎来到课程！',
      '我们开始吧？',
    ])
  })

  it('breaks a long sentence at commas and keeps every phrase short', () => {
    const line =
      '在这里你看到的就是我们常说的八大思维图示，每一种图示都针对一个具体的思维进行培养，帮助学生把想法画出来。'
    const phrases = subtitlePhrases(line)
    expect(phrases.length).toBeGreaterThan(1)
    expect(phrases.join('')).toBe(line)
    for (const phrase of phrases) expect(phrase.length).toBeLessThanOrEqual(22)
  })

  it('splits English sentences after a period', () => {
    expect(subtitlePhrases('Welcome to the demo. Tap to continue.')).toEqual([
      'Welcome to the demo.',
      'Tap to continue.',
    ])
  })
})

describe('subtitlePhraseAt', () => {
  const phrases = ['一二三四', '五六七八']

  it('paces phrases over the reading by length', () => {
    expect(subtitlePhraseAt(phrases, 0.5, 4)).toBe('一二三四')
    expect(subtitlePhraseAt(phrases, 2.5, 4)).toBe('五六七八')
  })

  it('shows nothing outside the reading', () => {
    expect(subtitlePhraseAt(phrases, 4, 4)).toBe('')
    expect(subtitlePhraseAt(phrases, -1, 4)).toBe('')
  })
})

describe('resolveSubtitle', () => {
  it('uses the default look when the slide has none', () => {
    const step: TrainingCourseStep = { position: 0, type: 'canvas' }
    expect(resolveSubtitle(step)).toEqual(TRAINING_SUBTITLE_DEFAULT)
    step.subtitle = { show: false, position: 'top', size: 'lg', look: 'card' }
    expect(resolveSubtitle(step).look).toBe('card')
  })

  it('estimates a slower reading at a lower rate', () => {
    expect(estimateSpeechSeconds('一二三四五六七八九十'.repeat(3), 0.7)).toBeGreaterThan(
      estimateSpeechSeconds('一二三四五六七八九十'.repeat(3), 1.4)
    )
  })
})
