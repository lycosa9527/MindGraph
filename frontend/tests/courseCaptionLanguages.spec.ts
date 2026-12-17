import { describe, expect, it } from 'vitest'

import {
  captionTranslationLocales,
  chromeCanTranslate,
  chromeTranslatorTag,
} from '@/components/trainingCenter/courseCaptionLanguages'
import { SUPPORTED_UI_LOCALES } from '@/i18n/supportedUiLocales'

describe('caption translation languages', () => {
  it('asks Chrome only for tags its translator publishes', () => {
    const choices = captionTranslationLocales()
    const offered = new Set(choices.map((item) => item.code))
    const skipped = SUPPORTED_UI_LOCALES.filter(
      (item) => item.enabled && item.code !== 'zh' && !offered.has(item.code)
    ).map((item) => item.code)
    expect(choices.find((item) => item.code === 'en')?.tag).toBe('en')
    expect(choices.find((item) => item.code === 'zh-tw')?.tag).toBe('zh-Hant')
    expect(offered.has('zh')).toBe(false)
    expect(skipped).toEqual(expect.arrayContaining(['ig', 'fa', 'sr', 'ms']))
    expect(skipped.length).toBeGreaterThan(30)
    for (const item of choices) expect(chromeCanTranslate(item.code)).toBe(true)
  })

  it('maps a menu code to the tag Chrome expects', () => {
    expect(chromeTranslatorTag('zh-tw')).toBe('zh-Hant')
    expect(chromeTranslatorTag('en')).toBe('en')
    expect(chromeCanTranslate('ig')).toBe(false)
  })
})
