/**
 * Persist the SPA interface language so backend HTML pages, such as the
 * interactive-page login gate, can follow the same choice.
 */

export const UI_LANGUAGE_COOKIE = 'mg_ui_language'

export function persistUiLanguageCookie(locale: string): void {
  if (typeof document === 'undefined' || !locale) {
    return
  }
  const secure = window.location.protocol === 'https:' ? '; Secure' : ''
  document.cookie =
    `${UI_LANGUAGE_COOKIE}=${encodeURIComponent(locale)}; Path=/; Max-Age=31536000; SameSite=Lax${secure}`
}
