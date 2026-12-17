import { SUPPORTED_UI_LOCALES } from '@/i18n/supportedUiLocales'

/**
 * Tags Chrome's on-device Translator publishes, besides the simplified-Chinese source.
 * Asking about any other tag makes Chrome log a warning and return unavailable.
 * https://developer.chrome.com/docs/modern-web-guidance/guides/built-in-ai/translator
 */
const CHROME_TRANSLATOR_TAGS = new Set([
  'ar',
  'bg',
  'bn',
  'cs',
  'da',
  'de',
  'el',
  'en',
  'es',
  'fi',
  'fr',
  'he',
  'hi',
  'hr',
  'hu',
  'id',
  'it',
  'ja',
  'kn',
  'ko',
  'lt',
  'nl',
  'no',
  'pl',
  'pt',
  'ro',
  'ru',
  'sk',
  'sl',
  'sv',
  'ta',
  'te',
  'th',
  'tr',
  'uk',
  'vi',
  'zh-Hant',
])

/** Locale codes whose Chrome tag differs from the code stored on the language menu. */
const CHROME_TAG_BY_LOCALE: Record<string, string> = {
  'zh-tw': 'zh-Hant',
}

export interface CaptionLanguage {
  code: string
  nativeName: string
  tag: string
}

export function chromeTranslatorTag(code: string): string {
  return CHROME_TAG_BY_LOCALE[code] ?? code
}

export function chromeCanTranslate(code: string): boolean {
  return CHROME_TRANSLATOR_TAGS.has(chromeTranslatorTag(code))
}

/** Interface languages Chrome may translate Chinese captions into. */
export function captionTranslationLocales(): CaptionLanguage[] {
  return SUPPORTED_UI_LOCALES.filter(
    (item) => item.enabled && item.code !== 'zh' && chromeCanTranslate(item.code)
  ).map((item) => ({
    code: item.code,
    nativeName: item.nativeName,
    tag: chromeTranslatorTag(item.code),
  }))
}
