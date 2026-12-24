/**
 * Teacher handout catalogs: Simplified Chinese and English only.
 * The signed-in app keeps the full locale glob in `@/i18n`.
 */
import { ref } from 'vue'
import { createI18n } from 'vue-i18n'

import type { Language } from 'element-plus/es/locale'
import enElementLocale from 'element-plus/es/locale/lang/en'

import { notifyLocaleLoaded } from '@/i18n/localeLabelCache'
import type { LocaleCode } from '@/i18n/locales'
import { htmlLangForUiCode } from '@/i18n/locales'
import enMessages from '@/locales/messages/en'
import zhMessages from '@/locales/messages/zh'

export type { LocaleCode } from '@/i18n/locales'
export { intlLocaleForUiCode } from '@/i18n/locales'
export type { MessageSchema } from '@/i18n/messageSchema'

const TEACHER_LOCALES = new Set<LocaleCode>(['zh', 'en'])

export const EAGER_LOCALES = ['zh', 'en'] as const satisfies readonly LocaleCode[]

const loadedLocales = new Set<LocaleCode>(TEACHER_LOCALES)

export const localeCatalogRevision = ref(0)

export const i18n = createI18n({
  legacy: false,
  globalInjection: true,
  locale: 'zh',
  fallbackLocale: 'en',
  messages: {
    zh: zhMessages as Record<string, string>,
    en: enMessages as Record<string, string>,
  },
  missingWarn: false,
  fallbackWarn: false,
})

export function hasLazyLocaleBundle(locale: LocaleCode): boolean {
  return TEACHER_LOCALES.has(locale)
}

export function isLocaleLoaded(locale: LocaleCode): boolean {
  return loadedLocales.has(locale)
}

export async function loadLocaleMessages(locale: LocaleCode): Promise<void> {
  if (loadedLocales.has(locale) || !TEACHER_LOCALES.has(locale)) {
    return
  }
  loadedLocales.add(locale)
  notifyLocaleLoaded()
}

export function setI18nLocale(locale: LocaleCode): void {
  const loc = i18n.global.locale as { value: LocaleCode }
  loc.value = TEACHER_LOCALES.has(locale) ? locale : 'en'
}

export async function syncI18nLocale(locale: LocaleCode): Promise<void> {
  await loadLocaleMessages(locale)
  setI18nLocale(locale)
}

export function htmlLangForLocale(locale: LocaleCode): string {
  return htmlLangForUiCode(locale)
}

export function invalidateLocaleMessages(locale: LocaleCode): void {
  if (!TEACHER_LOCALES.has(locale)) {
    loadedLocales.delete(locale)
  }
}

export function lazyLocaleModuleKey(locale: LocaleCode): string {
  return `./messages/${locale}.ts`
}

export async function reloadLocaleMessages(locale: LocaleCode): Promise<void> {
  invalidateLocaleMessages(locale)
  await loadLocaleMessages(locale)
  localeCatalogRevision.value += 1
}

export function requestMissingKeyReload(locale: LocaleCode, key: string): void {
  if (locale === 'en' || key.length === 0) {
    return
  }
}

export async function loadElementPlusLocale(code: string): Promise<Language> {
  if (code === 'zh') {
    return (await import('element-plus/es/locale/lang/zh-cn')).default
  }
  return enElementLocale
}
