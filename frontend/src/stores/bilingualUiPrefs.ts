/**
 * Bilingual UI chrome prefs — localStorage keys and presenter default.
 * Accounts that cannot use Simplified Chinese get Traditional Chinese in its place.
 */
import type { LocaleCode } from '@/i18n/locales'

export const BILINGUAL_UI_KEY = 'mindgraph_bilingual_ui'
export const PRESENTER_UI_LOCALE_KEY = 'mindgraph_presenter_ui_locale'

const TRADITIONAL_UI_LOCALE: LocaleCode = 'zh-tw'
const TRADITIONAL_PROMPT_LANGUAGE = 'zh-hant'

/** The Chinese interface locale this account may use. */
export function chineseUiLocale(allowZh: boolean): LocaleCode {
  return allowZh ? 'zh' : TRADITIONAL_UI_LOCALE
}

/** Interface locale with Simplified Chinese replaced by Traditional when it is not allowed. */
export function allowedUiLocale(code: LocaleCode, allowZh: boolean): LocaleCode {
  return !allowZh && code === 'zh' ? TRADITIONAL_UI_LOCALE : code
}

/** Output language with Simplified Chinese replaced by Traditional when it is not allowed. */
export function allowedPromptLanguage(code: string, allowZh: boolean): string {
  return !allowZh && code === 'zh' ? TRADITIONAL_PROMPT_LANGUAGE : code
}

export function defaultPresenterUiLocale(allowZh: boolean): LocaleCode {
  return chineseUiLocale(allowZh)
}

/** A second interface language that is not the primary one. */
export function complementaryUiLocale(primary: LocaleCode, allowZh: boolean): LocaleCode {
  const chinese = chineseUiLocale(allowZh)
  return primary !== chinese ? chinese : 'en'
}
