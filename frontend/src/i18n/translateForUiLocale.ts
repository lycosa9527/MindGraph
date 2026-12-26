import { i18n, isLocaleLoaded, localeCatalogRevision, requestMissingKeyReload } from '@/i18n'
import type { LocaleCode } from '@/i18n/locales'

type GlobalTForLocale = (
  key: string,
  params: Record<string, unknown>,
  options: { locale: LocaleCode }
) => string

type GlobalTeForLocale = (key: string, locale: LocaleCode) => boolean

const globalTForLocale = i18n.global.t as GlobalTForLocale
const globalTeForLocale = i18n.global.te as GlobalTeForLocale

/**
 * vue-i18n JIT compile throws SyntaxError on a literal `@` (linked-message
 * syntax). Production reports that as ``SyntaxError: 10`` (INVALID_LINKED_FORMAT).
 * Return the key so I18nText still has a string instead of crashing the render.
 */
function translateOrKey(key: string, locale: LocaleCode, params: Record<string, unknown>): string {
  try {
    return String(globalTForLocale(key, params, { locale }))
  } catch (err) {
    if (err instanceof SyntaxError) return key
    throw err
  }
}

function localeHasKey(key: string, locale: LocaleCode): boolean {
  try {
    if (globalTeForLocale(key, locale)) return true
  } catch {
    // te() can throw on some broken catalogs; fall through to bag probe.
  }
  const bundle = i18n.global.getLocaleMessage(locale) as Record<string, unknown> | undefined
  if (!bundle) return false
  // Prefer `in` over hasOwnProperty: vue-i18n may wrap catalogs so own-property
  // checks miss keys that still resolve through te()/t().
  return key in bundle
}

/**
 * Translate for a specific UI locale without spamming missing-key warnings for
 * lazy-loaded bundles: if that locale is not registered yet (or lacks the key),
 * resolve via English only. Module-level helpers that iterate all locale codes
 * run before `loadLocaleMessages` for every language; this avoids intlify noise.
 */
export function translateForUiLocale(
  key: string,
  locale: LocaleCode,
  params?: Record<string, unknown>
): string {
  const safeParams = params ?? {}
  // Track lazy catalog registration so bilingual labels refresh after the chunk loads.
  void localeCatalogRevision.value
  if (!isLocaleLoaded(locale)) {
    return translateOrKey(key, 'en', safeParams)
  }
  if (localeHasKey(key, locale)) {
    return translateOrKey(key, locale, safeParams)
  }
  if (localeHasKey(key, 'en')) {
    requestMissingKeyReload(locale, key)
  }
  return translateOrKey(key, 'en', safeParams)
}

/** True when the key exists in the locale catalog, or in English while that locale is still loading. */
export function uiMessageExists(key: string, locale: LocaleCode): boolean {
  void localeCatalogRevision.value
  const locales: LocaleCode[] = locale === 'en' ? ['en'] : [locale, 'en']
  for (const code of locales) {
    if (!isLocaleLoaded(code)) continue
    if (localeHasKey(key, code)) return true
  }
  return false
}
