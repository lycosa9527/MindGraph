import { createPinia, setActivePinia } from 'pinia'

import { beforeEach, describe, expect, it, vi } from 'vitest'

import {
  allowedPromptLanguage,
  allowedUiLocale,
  complementaryUiLocale,
  defaultPresenterUiLocale,
} from '@/stores/bilingualUiPrefs'
import { useUIStore } from '@/stores/ui'

vi.mock('@/composables/core/notifications', () => ({
  notify: { warning: vi.fn(), error: vi.fn(), success: vi.fn(), info: vi.fn() },
}))

describe('overseas accounts get Traditional Chinese in place of Simplified', () => {
  beforeEach(() => {
    vi.stubGlobal(
      'matchMedia',
      vi.fn(() => ({
        matches: false,
        media: '',
        onchange: null,
        addListener: vi.fn(),
        removeListener: vi.fn(),
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
        dispatchEvent: vi.fn(),
      }))
    )
    setActivePinia(createPinia())
    localStorage.clear()
  })

  it('maps Simplified codes only when Simplified is not allowed', () => {
    expect(allowedUiLocale('zh', false)).toBe('zh-tw')
    expect(allowedUiLocale('zh', true)).toBe('zh')
    expect(allowedUiLocale('ja', false)).toBe('ja')
    expect(allowedPromptLanguage('zh', false)).toBe('zh-hant')
    expect(allowedPromptLanguage('zh', true)).toBe('zh')
    expect(allowedPromptLanguage('en', false)).toBe('en')
  })

  it('offers Traditional Chinese as the second interface language', () => {
    expect(defaultPresenterUiLocale(false)).toBe('zh-tw')
    expect(complementaryUiLocale('en', false)).toBe('zh-tw')
    expect(complementaryUiLocale('zh-tw', false)).toBe('en')
    expect(complementaryUiLocale('en', true)).toBe('zh')
  })

  it('moves a Simplified interface and output language to Traditional on sign-in', () => {
    const ui = useUIStore()
    ui.setLanguage('zh')
    expect(ui.promptLanguage).toBe('zh')
    ui.setLanguagePolicyAllowZh(false)
    expect(ui.language).toBe('zh-tw')
    expect(ui.promptLanguage).toBe('zh-hant')
  })

  it('keeps an explicit output language Traditional when match-to-interface is off', () => {
    const ui = useUIStore()
    ui.setMatchPromptToUi(false)
    ui.setLanguage('en')
    ui.setPromptLanguage('zh')
    ui.setLanguagePolicyAllowZh(false)
    expect(ui.language).toBe('en')
    expect(ui.promptLanguage).toBe('zh-hant')
    ui.setPromptLanguage('zh')
    expect(ui.promptLanguage).toBe('zh-hant')
  })
})
