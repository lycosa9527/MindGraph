/**
 * Tell the installed extension the account language without a reload.
 * The content script reads the attribute. Keep the names in sync with
 * chrome-extension/presence-mark.js.
 */

export const EXTENSION_ACCOUNT_LANGUAGE_ATTR = 'data-mindgraph-account-language'
export const EXTENSION_ACCOUNT_LANGUAGE_EVENT = 'mindgraph-account-language'

export function publishExtensionAccountLanguage(prefs: {
  uiLanguage: string
  promptLanguage: string
  matchPromptToUi: boolean
  allowsSimplifiedChinese: boolean
}): void {
  if (typeof document === 'undefined') {
    return
  }
  const root = document.documentElement
  if (!root) {
    return
  }
  const payload = JSON.stringify({
    ui_language: prefs.uiLanguage,
    prompt_language: prefs.promptLanguage,
    match_prompt_to_ui: prefs.matchPromptToUi,
    allows_simplified_chinese: prefs.allowsSimplifiedChinese,
  })
  if (root.getAttribute(EXTENSION_ACCOUNT_LANGUAGE_ATTR) === payload) {
    return
  }
  root.setAttribute(EXTENSION_ACCOUNT_LANGUAGE_ATTR, payload)
  document.dispatchEvent(new CustomEvent(EXTENSION_ACCOUNT_LANGUAGE_EVENT))
}
