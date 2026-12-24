import { afterEach, describe, expect, it } from 'vitest'

import { persistUiLanguageCookie, UI_LANGUAGE_COOKIE } from '@/utils/uiLanguageCookie'

describe('persistUiLanguageCookie', () => {
  afterEach(() => {
    document.cookie = `${UI_LANGUAGE_COOKIE}=; Path=/; Max-Age=0`
  })

  it('writes the interface language for backend HTML pages', () => {
    persistUiLanguageCookie('zh')
    expect(document.cookie).toContain(`${UI_LANGUAGE_COOKIE}=zh`)
  })
})
