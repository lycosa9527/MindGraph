/**
 * UI Store - Pinia store for UI state management
 * Migrated from StateManager.ui
 */
import { computed, ref } from 'vue'

import { defineStore } from 'pinia'

import { eventBus } from '@/composables/core/useEventBus'
import { E_BLACKBOARD_OPTIMIZE_KEY } from '@/config/canvasInputMode'
import {
  htmlLangForLocale,
  invalidateLocaleMessages,
  loadLocaleMessages,
  setI18nLocale,
} from '@/i18n'
import { authPageSecondaryLocale } from '@/i18n/authPageBilingual'
import type { LocaleCode, PromptOutputLanguageCode } from '@/i18n/locales'
import {
  UI_LOCALE_CODES,
  detectBrowserLocale,
  isPromptOutputLanguageCode,
  isUiLocale,
  matchedPromptLanguageForUiLocale,
} from '@/i18n/locales'
import { translateForUiLocale } from '@/i18n/translateForUiLocale'
import {
  BILINGUAL_UI_KEY,
  PRESENTER_UI_LOCALE_KEY,
  allowedPromptLanguage,
  allowedUiLocale,
  complementaryUiLocale,
  defaultPresenterUiLocale,
} from '@/stores/bilingualUiPrefs'
import { createCanvasInputMode } from '@/stores/canvasInputModeState'
import { publishExtensionAccountLanguage } from '@/utils/extensionAccountLanguage'
import { computeIsMobileClient } from '@/utils/isMobileClient'
import { isOfficeEmbedDesktop } from '@/utils/officeEmbed'
import { notifySimplifiedChineseUnsupported } from '@/utils/simplifiedChineseNotice'
import { persistUiLanguageCookie } from '@/utils/uiLanguageCookie'

export type Theme = 'light' | 'dark' | 'system'
export type Language = LocaleCode
export type PromptLanguage = PromptOutputLanguageCode

export type AppMode = 'mindmate' | 'mindgraph'
export type UiVersion = 'chinese' | 'international'
export type MindMapCanvasMode = 'legacy' | 'v2'

/** Leftover stored classic (`legacy`) and `v3` open on the new canvas. */
export function parseMindMapCanvasMode(value: string | null | undefined): MindMapCanvasMode | null {
  if (value === 'v2' || value === 'legacy' || value === 'v3') {
    return 'v2'
  }
  return null
}

const THEME_KEY = 'mindgraph_theme'
const LANGUAGE_KEY = 'language'
const PROMPT_LANGUAGE_KEY = 'mindgraph_prompt_language'
const MATCH_PROMPT_TO_UI_KEY = 'mindgraph_match_prompt_to_ui'
const UI_LANGUAGE_EXPLICIT_KEY = 'mindgraph_ui_language_explicit'
const BROWSER_LOCALE_HINT_KEY = 'mindgraph_browser_locale_hint_dismissed'
const UI_VERSION_KEY = 'mindgraph_ui_version'
export const MINDMAP_CANVAS_MODE_KEY = 'mindgraph_mindmap_canvas_mode'
/**
 * First v2-default stamp. Left in place so older browsers still record that pass.
 * It no longer preserves an explicit Classic choice.
 */
export const MINDMAP_CANVAS_V2_DEFAULT_MIGRATION_KEY =
  'mindgraph_mindmap_canvas_v2_default_migrated'
/**
 * Classic canvas is archived. This stamp forces every browser onto New canvas,
 * including one that opted into Classic after the first v2-default migration.
 */
export const MINDMAP_CANVAS_LEGACY_ARCHIVED_KEY = 'mindgraph_mindmap_canvas_legacy_archived'

type CanvasModeStorage = Pick<Storage, 'getItem' | 'setItem'>

/**
 * Force New (v2) canvas for every browser. Classic stored after the first
 * v2-default pass is overwritten. Idempotent via
 * {@link MINDMAP_CANVAS_LEGACY_ARCHIVED_KEY}.
 */
export function ensureMindMapCanvasV2DefaultMigration(
  storage: CanvasModeStorage = localStorage
): void {
  storage.setItem(MINDMAP_CANVAS_MODE_KEY, 'v2')
  storage.setItem(MINDMAP_CANVAS_V2_DEFAULT_MIGRATION_KEY, '1')
  storage.setItem(MINDMAP_CANVAS_LEGACY_ARCHIVED_KEY, '1')
}

function detectDefaultUiVersion(): UiVersion {
  return 'international'
}

function isValidLanguage(value: string | null): value is Language {
  return isUiLocale(value)
}

function isValidPromptLanguage(value: string | null): value is PromptLanguage {
  return isPromptOutputLanguageCode(value)
}

/** Diagram template slot specs; copy lives in i18n (`diagramTemplates.*`). */
export interface DiagramTemplate {
  i18nKey: string
  slots: string[]
}

export const DIAGRAM_TEMPLATES: Record<string, DiagramTemplate> = {
  圆圈图: { i18nKey: 'diagramTemplates.circle_map', slots: ['topic'] },
  气泡图: { i18nKey: 'diagramTemplates.bubble_map', slots: ['topic'] },
  双气泡图: { i18nKey: 'diagramTemplates.double_bubble_map', slots: ['itemA', 'itemB'] },
  树形图: { i18nKey: 'diagramTemplates.tree_map', slots: ['criterion', 'subject'] },
  括号图: { i18nKey: 'diagramTemplates.brace_map', slots: ['subject'] },
  流程图: { i18nKey: 'diagramTemplates.flow_map', slots: ['process'] },
  复流程图: { i18nKey: 'diagramTemplates.multi_flow_map', slots: ['event'] },
  桥形图: { i18nKey: 'diagramTemplates.bridge_map', slots: ['relation'] },
  思维导图: { i18nKey: 'diagramTemplates.mindmap', slots: ['theme'] },
}

/** Body text for the selected diagram template in the given UI language */
export function getDiagramTemplateBody(def: DiagramTemplate, lang: Language): string {
  return translateForUiLocale(def.i18nKey, lang)
}

function listJoinSeparator(lang: Language): string {
  return translateForUiLocale('common.listJoin.separator', lang)
}

export const useUIStore = defineStore('ui', () => {
  // State
  const theme = ref<Theme>('light')
  const language = ref<Language>('zh')
  const promptLanguage = ref<PromptLanguage>('zh')
  /** When true, interface language changes also update generation / prompt language. */
  const matchPromptToUi = ref(true)
  const uiLanguageExplicit = ref(false)
  const browserLocaleHintDismissed = ref(false)
  const uiVersion = ref<UiVersion>(detectDefaultUiVersion())
  /** Mind map canvas chrome: legacy (Option 1) or v2 side-toolbar layout (Option 2). Default: v2. */
  const mindMapCanvasMode = ref<MindMapCanvasMode>('v2')
  const {
    canvasInputMode,
    readCanvasInputFromStorage,
    setCanvasInputMode,
    hydrateCanvasInputFromDevice,
    markCanvasInputDeviceStale,
  } = createCanvasInputMode()
  /** Dual-language UI chrome: audience locale + presenter locale. */
  const bilingualUiEnabled = ref(false)
  const presenterUiLocale = ref<Language>(defaultPresenterUiLocale(true))
  /**
   * `/auth` only. Not written to localStorage. Primary stays the browser locale.
   * A second line is Simplified Chinese, except Chinese browsers stay one line.
   */
  const authPageBilingual = ref(false)
  const isMobile = ref(false)
  // Word task panes are narrow — start collapsed; user can expand.
  const sidebarCollapsed = ref(isOfficeEmbedDesktop())

  // New: App mode state (MindMate chat vs MindGraph diagram)
  const currentMode = ref<AppMode>('mindmate')

  /** Wireframe mode: black & white / line sketch view for diagram canvas */
  const wireframeMode = ref(false)
  /** Temporary outline-only styling while a mind-map export capture runs. */
  const exportWireframeOutline = ref(false)
  /** Hide canvas chrome (dot grid, pane fill) during raster export capture. */
  const exportRasterCapture = ref(false)
  const selectedChartType = ref<string>('选择具体图示')
  const templateSlots = ref<Record<string, string>>({})
  const freeInputValue = ref<string>('')
  /**
   * When false, Simplified Chinese (`zh`) is omitted from locale cycling (set from auth on login).
   * Guests default to true.
   */
  const languagePolicyAllowZh = ref(true)

  /** Guards async locale loads when the user toggles language rapidly. */
  let languageSwitchSeq = 0

  // Getters
  const effectiveTheme = computed(() => {
    if (theme.value === 'system') {
      return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
    }
    return theme.value
  })

  const isDark = computed(() => effectiveTheme.value === 'dark')

  // Stored for cleanup on reset (avoids leak if reset called in full-teardown)
  let mediaQuery: MediaQueryList | null = null
  let mediaQueryHandler: (() => void) | null = null

  // Actions
  function setupMediaQueryListener(): void {
    if (typeof window === 'undefined' || mediaQuery) return
    mediaQuery = window.matchMedia('(prefers-color-scheme: dark)')
    mediaQueryHandler = () => {
      if (theme.value === 'system') {
        applyTheme()
      }
    }
    mediaQuery.addEventListener('change', mediaQueryHandler)
  }

  /**
   * Apply locale from signed-in user profile (server). Missing server fields keep the current
   * client values (guest localStorage / browser) instead of re-detecting the browser.
   */
  function applyLanguageFromServerProfile(
    ui: string | null | undefined,
    prompt: string | null | undefined,
    options?: {
      matchPromptToUi?: boolean | null
      bilingualUiEnabled?: boolean | null
      presenterUiLocale?: string | null
    }
  ): void {
    if (options?.matchPromptToUi !== undefined && options.matchPromptToUi !== null) {
      setMatchPromptToUi(options.matchPromptToUi)
    }
    if (options?.bilingualUiEnabled !== undefined && options.bilingualUiEnabled !== null) {
      setBilingualUiEnabled(options.bilingualUiEnabled)
    }
    if (options?.presenterUiLocale !== undefined && options.presenterUiLocale !== null) {
      setPresenterUiLocale(options.presenterUiLocale)
    }
    const nextUi: Language = isValidLanguage(ui ?? null) ? (ui as Language) : language.value
    let nextPrompt: PromptLanguage
    if (isValidPromptLanguage(prompt ?? null)) {
      nextPrompt = prompt as PromptLanguage
    } else if (matchPromptToUi.value) {
      const matched = matchedPromptLanguageForUiLocale(nextUi)
      nextPrompt = matched !== null ? matched : promptLanguage.value
    } else {
      nextPrompt = promptLanguage.value
    }

    setLanguage(nextUi)
    if (!matchPromptToUi.value) {
      setPromptLanguage(nextPrompt)
    }
  }

  /**
   * Guest: align with navigator only when there is no saved interface language yet
   * (first visit or cleared storage). Does not override explicit user choices.
   */
  function applyGuestLocaleFromBrowser(): void {
    if (uiLanguageExplicit.value) {
      return
    }
    const stored = localStorage.getItem(LANGUAGE_KEY)
    if (isValidLanguage(stored)) {
      return
    }
    const loc = detectBrowserLocale()
    setLanguage(loc)
    if (!matchPromptToUi.value) {
      const matched = matchedPromptLanguageForUiLocale(loc)
      const pr: PromptLanguage = matched !== null ? matched : 'en'
      setPromptLanguage(pr)
    }
  }

  /**
   * Login modal and /auth: while the user is not signed in, align UI and prompt
   * languages with the browser on every open (guest experience).
   */
  function syncGuestLocaleFromBrowser(): void {
    const loc = detectBrowserLocale()
    if (!matchPromptToUi.value) {
      const matched = matchedPromptLanguageForUiLocale(loc)
      const pr: PromptLanguage = matched !== null ? matched : 'en'
      if (language.value === loc && promptLanguage.value === pr) {
        persistUiLanguageCookie(language.value)
        return
      }
      if (language.value === loc) {
        setPromptLanguage(pr)
        persistUiLanguageCookie(language.value)
        return
      }
    } else if (language.value === loc) {
      persistUiLanguageCookie(language.value)
      return
    }
    setLanguage(loc)
    if (!matchPromptToUi.value) {
      const matched = matchedPromptLanguageForUiLocale(loc)
      const pr: PromptLanguage = matched !== null ? matched : 'en'
      setPromptLanguage(pr)
    }
  }

  function initFromStorage(): void {
    const storedTheme = localStorage.getItem(THEME_KEY) as Theme
    const storedLanguage = localStorage.getItem(LANGUAGE_KEY)
    const storedPrompt = localStorage.getItem(PROMPT_LANGUAGE_KEY)

    if (storedTheme) theme.value = storedTheme

    uiLanguageExplicit.value = localStorage.getItem(UI_LANGUAGE_EXPLICIT_KEY) === '1'
    browserLocaleHintDismissed.value = localStorage.getItem(BROWSER_LOCALE_HINT_KEY) === '1'
    matchPromptToUi.value = localStorage.getItem(MATCH_PROMPT_TO_UI_KEY) !== '0'

    uiVersion.value = detectDefaultUiVersion()
    if (localStorage.getItem(UI_VERSION_KEY) !== 'international') {
      localStorage.setItem(UI_VERSION_KEY, 'international')
    }

    ensureMindMapCanvasV2DefaultMigration()
    mindMapCanvasMode.value = 'v2'
    if (localStorage.getItem(MINDMAP_CANVAS_MODE_KEY) !== 'v2') {
      localStorage.setItem(MINDMAP_CANVAS_MODE_KEY, 'v2')
    }

    readCanvasInputFromStorage()
    bilingualUiEnabled.value = localStorage.getItem(BILINGUAL_UI_KEY) === '1'
    const storedPresenter = localStorage.getItem(PRESENTER_UI_LOCALE_KEY)
    if (isValidLanguage(storedPresenter)) {
      presenterUiLocale.value = storedPresenter
    } else {
      presenterUiLocale.value = defaultPresenterUiLocale(languagePolicyAllowZh.value)
    }
    if (bilingualUiEnabled.value) {
      void loadLocaleMessages(presenterUiLocale.value).catch(() => undefined)
    }

    if (isValidLanguage(storedLanguage)) {
      language.value = storedLanguage
    } else if (!uiLanguageExplicit.value) {
      const loc = detectBrowserLocale()
      language.value = loc
      localStorage.setItem(LANGUAGE_KEY, loc)
    }

    if (isValidPromptLanguage(storedPrompt)) {
      promptLanguage.value = storedPrompt
    } else if (!uiLanguageExplicit.value) {
      const loc = language.value
      const matched = matchedPromptLanguageForUiLocale(loc)
      const pr: PromptLanguage = matched !== null ? matched : 'en'
      promptLanguage.value = pr
      localStorage.setItem(PROMPT_LANGUAGE_KEY, pr)
    } else if (matchPromptToUi.value) {
      const matched = matchedPromptLanguageForUiLocale(language.value)
      if (matched !== null) {
        promptLanguage.value = matched
        localStorage.setItem(PROMPT_LANGUAGE_KEY, matched)
      }
    }

    if (bilingualUiEnabled.value) {
      lockOutputLanguageToInterface()
      keepPresenterDistinct()
    }

    if (typeof document !== 'undefined') {
      document.documentElement.lang = htmlLangForLocale(language.value)
      persistUiLanguageCookie(language.value)
    }

    // Check mobile
    checkMobile()
    window.addEventListener('resize', checkMobile)

    // Apply theme
    applyTheme()
    setupMediaQueryListener()
    announceExtensionLanguage()
  }

  function removeListeners(): void {
    window.removeEventListener('resize', checkMobile)
    if (mediaQuery && mediaQueryHandler) {
      mediaQuery.removeEventListener('change', mediaQueryHandler)
      mediaQuery = null
      mediaQueryHandler = null
    }
  }

  function setTheme(newTheme: Theme): void {
    theme.value = newTheme
    localStorage.setItem(THEME_KEY, newTheme)
    applyTheme()
  }

  function toggleTheme(): void {
    setTheme(theme.value === 'light' ? 'dark' : 'light')
  }

  function applyTheme(): void {
    const html = document.documentElement
    if (effectiveTheme.value === 'dark') {
      html.classList.add('dark')
    } else {
      html.classList.remove('dark')
    }
  }

  function setLanguage(requested: Language): void {
    if (!languagePolicyAllowZh.value && requested === 'zh') {
      notifySimplifiedChineseUnsupported(language.value)
    }
    const newLanguage = allowedUiLocale(requested, languagePolicyAllowZh.value)
    if (matchPromptToUi.value) {
      const matched = matchedPromptLanguageForUiLocale(newLanguage)
      if (matched !== null && promptLanguage.value !== matched) {
        promptLanguage.value = matched
        localStorage.setItem(PROMPT_LANGUAGE_KEY, matched)
      }
    }
    const changed = language.value !== newLanguage
    if (changed) {
      language.value = newLanguage
      localStorage.setItem(LANGUAGE_KEY, newLanguage)
      languageSwitchSeq += 1
    }
    document.documentElement.lang = htmlLangForLocale(newLanguage)
    persistUiLanguageCookie(newLanguage)
    if (authPageBilingual.value) {
      const secondary = authPageSecondaryLocale(newLanguage)
      if (secondary !== null) {
        void loadLocaleMessages(secondary).catch(() => undefined)
      }
    }
    // Always (re)sync vue-i18n — even when Pinia already has this code — so HMR /
    // failed lazy loads cannot leave the switcher on "zh" while copy stays English.
    if (bilingualUiEnabled.value) {
      keepPresenterDistinct()
    }
    const seq = languageSwitchSeq
    // Drop a stale in-memory catalog before reload. Lazy zh chunks can look
    // "loaded" after HMR while I18nText still resolves account chrome to English.
    invalidateLocaleMessages(newLanguage)
    void loadLocaleMessages(newLanguage)
      .then(() => {
        if (seq !== languageSwitchSeq) {
          return
        }
        setI18nLocale(newLanguage)
      })
      .catch(() => {
        // Keep fallbackLocale (`en`) rather than crashing the shell.
      })
    announceExtensionLanguage()
  }

  function keepPresenterDistinct(): void {
    if (!bilingualUiEnabled.value || presenterUiLocale.value !== language.value) {
      return
    }
    const next = complementaryUiLocale(language.value, languagePolicyAllowZh.value)
    if (next === language.value) {
      return
    }
    setPresenterUiLocale(next)
  }

  function lockOutputLanguageToInterface(): void {
    if (!matchPromptToUi.value) {
      matchPromptToUi.value = true
      localStorage.setItem(MATCH_PROMPT_TO_UI_KEY, '1')
    }
    const matched = matchedPromptLanguageForUiLocale(language.value)
    if (matched !== null && promptLanguage.value !== matched) {
      promptLanguage.value = matched
      localStorage.setItem(PROMPT_LANGUAGE_KEY, matched)
    }
  }

  function setPromptLanguage(requested: PromptLanguage): void {
    if (!languagePolicyAllowZh.value && requested === 'zh') {
      notifySimplifiedChineseUnsupported(language.value)
    }
    const lang = allowedPromptLanguage(requested, languagePolicyAllowZh.value) as PromptLanguage
    const next = bilingualUiEnabled.value
      ? (matchedPromptLanguageForUiLocale(language.value) ?? lang)
      : lang
    if (promptLanguage.value === next) {
      return
    }
    promptLanguage.value = next
    localStorage.setItem(PROMPT_LANGUAGE_KEY, next)
    announceExtensionLanguage()
  }

  function setMatchPromptToUi(value: boolean): void {
    const next = bilingualUiEnabled.value ? true : value
    if (matchPromptToUi.value === next) {
      return
    }
    matchPromptToUi.value = next
    localStorage.setItem(MATCH_PROMPT_TO_UI_KEY, next ? '1' : '0')
    announceExtensionLanguage()
  }

  function setUiLanguageExplicit(value: boolean): void {
    uiLanguageExplicit.value = value
    localStorage.setItem(UI_LANGUAGE_EXPLICIT_KEY, value ? '1' : '0')
  }

  function setBrowserLocaleHintDismissed(value: boolean): void {
    browserLocaleHintDismissed.value = value
    localStorage.setItem(BROWSER_LOCALE_HINT_KEY, value ? '1' : '0')
  }

  function announceExtensionLanguage(): void {
    publishExtensionAccountLanguage({
      uiLanguage: language.value,
      promptLanguage: promptLanguage.value,
      matchPromptToUi: matchPromptToUi.value,
      allowsSimplifiedChinese: languagePolicyAllowZh.value,
    })
  }

  function setLanguagePolicyAllowZh(allow: boolean): void {
    languagePolicyAllowZh.value = allow
    if (allow) {
      announceExtensionLanguage()
      return
    }
    if (language.value === 'zh') {
      setLanguage(allowedUiLocale('zh', false))
    }
    if (promptLanguage.value === 'zh') {
      const traditional = allowedPromptLanguage('zh', false) as PromptLanguage
      promptLanguage.value = traditional
      localStorage.setItem(PROMPT_LANGUAGE_KEY, traditional)
    }
    if (presenterUiLocale.value === 'zh') {
      setPresenterUiLocale(allowedUiLocale('zh', false))
    }
    announceExtensionLanguage()
  }

  function setBilingualUiEnabled(value: boolean): void {
    bilingualUiEnabled.value = value
    localStorage.setItem(BILINGUAL_UI_KEY, value ? '1' : '0')
    if (!value) {
      return
    }
    void loadLocaleMessages(presenterUiLocale.value).catch(() => undefined)
    lockOutputLanguageToInterface()
    keepPresenterDistinct()
  }

  function setAuthPageBilingual(active: boolean): void {
    authPageBilingual.value = active
    if (!active) {
      return
    }
    const secondary = authPageSecondaryLocale(language.value)
    if (secondary !== null) {
      void loadLocaleMessages(secondary).catch(() => undefined)
    }
  }

  function setPresenterUiLocale(value: string): void {
    const next: Language = isValidLanguage(value)
      ? value
      : defaultPresenterUiLocale(languagePolicyAllowZh.value)
    let coerced: Language = allowedUiLocale(next, languagePolicyAllowZh.value)
    if (bilingualUiEnabled.value && coerced === language.value) {
      const alt = complementaryUiLocale(language.value, languagePolicyAllowZh.value)
      if (alt !== coerced) {
        coerced = alt
      }
    }
    presenterUiLocale.value = coerced
    localStorage.setItem(PRESENTER_UI_LOCALE_KEY, coerced)
    if (bilingualUiEnabled.value) {
      void loadLocaleMessages(coerced).catch(() => undefined)
    }
  }

  function toggleLanguage(): void {
    const order = languagePolicyAllowZh.value
      ? UI_LOCALE_CODES
      : UI_LOCALE_CODES.filter((c) => c !== 'zh')
    if (order.length === 0) {
      return
    }
    let idx = order.indexOf(language.value)
    if (idx < 0) {
      idx = 0
    }
    const next = order[(idx + 1) % order.length]
    setLanguage(next)
  }

  function setUiVersion(_version: UiVersion): void {
    if (uiVersion.value === 'international') {
      return
    }
    uiVersion.value = 'international'
    localStorage.setItem(UI_VERSION_KEY, 'international')
  }

  /**
   * @param persist - When false, update in-memory mode only without writing storage.
   */
  function setMindMapCanvasMode(
    mode: MindMapCanvasMode,
    options: { persist?: boolean } = {}
  ): void {
    const persist = options.persist !== false
    const nextMode = parseMindMapCanvasMode(mode) ?? 'v2'
    const previousMode = mindMapCanvasMode.value
    if (previousMode === nextMode) {
      // Keep storage aligned when the in-memory mode already matches.
      if (persist && localStorage.getItem(MINDMAP_CANVAS_MODE_KEY) !== nextMode) {
        localStorage.setItem(MINDMAP_CANVAS_MODE_KEY, nextMode)
      }
      return
    }
    mindMapCanvasMode.value = nextMode
    if (persist) {
      localStorage.setItem(MINDMAP_CANVAS_MODE_KEY, nextMode)
    }
    eventBus.emit('mindmap:canvas_mode_changed', { previousMode, newMode: nextMode })
  }

  function applyUiVersionFromServerProfile(_version: string | null | undefined): void {
    setUiVersion('international')
  }

  function checkMobile(): void {
    isMobile.value = computeIsMobileClient()
  }

  function setSidebarCollapsed(collapsed: boolean): void {
    sidebarCollapsed.value = collapsed
  }

  function toggleSidebar(): void {
    sidebarCollapsed.value = !sidebarCollapsed.value
  }

  function toggleWireframe(): void {
    wireframeMode.value = !wireframeMode.value
  }

  function setExportWireframeOutline(active: boolean): void {
    exportWireframeOutline.value = active
  }

  function setExportRasterCapture(active: boolean): void {
    exportRasterCapture.value = active
  }

  // Mode management
  function setCurrentMode(mode: AppMode): void {
    currentMode.value = mode
  }

  function toggleMode(): void {
    currentMode.value = currentMode.value === 'mindmate' ? 'mindgraph' : 'mindmate'
  }

  // Chart type and template management
  function setSelectedChartType(type: string): void {
    selectedChartType.value = type
    templateSlots.value = {}
    if (type !== '选择具体图示') {
      freeInputValue.value = ''
    }
  }

  function setTemplateSlot(slotName: string, value: string): void {
    templateSlots.value = { ...templateSlots.value, [slotName]: value }
  }

  function clearTemplateSlots(): void {
    templateSlots.value = {}
  }

  function setFreeInputValue(value: string): void {
    freeInputValue.value = value
  }

  function hasValidSlots(): boolean {
    if (selectedChartType.value === '选择具体图示') {
      return freeInputValue.value.trim() !== ''
    }
    const template = DIAGRAM_TEMPLATES[selectedChartType.value]
    if (!template) return false
    return template.slots.every(
      (slot) => templateSlots.value[slot] && templateSlots.value[slot].trim() !== ''
    )
  }

  function getTemplateText(): string {
    if (selectedChartType.value === '选择具体图示') {
      return freeInputValue.value.trim()
    }
    const template = DIAGRAM_TEMPLATES[selectedChartType.value]
    if (!template) return ''

    let text = getDiagramTemplateBody(template, language.value)
    for (const slot of template.slots) {
      const value = templateSlots.value[slot]?.trim() ?? ''
      text = text.replace(`【${slot}】`, value)
    }
    return text
  }

  /**
   * Get topic-only prompt when a specific diagram is selected.
   * Returns user's slot values as the topic (no template wrapper).
   * Used when diagram_type is forced - topic is fixed from user input.
   */
  function getTemplateTopic(): string {
    if (selectedChartType.value === '选择具体图示') {
      return freeInputValue.value.trim()
    }
    const template = DIAGRAM_TEMPLATES[selectedChartType.value]
    if (!template) return ''

    const slots = template.slots
    const values = slots.map((s) => templateSlots.value[s]?.trim() || '').filter(Boolean)
    if (values.length === 0) return ''
    if (values.length === 1) return values[0]
    return values.join(listJoinSeparator(language.value))
  }

  /**
   * Get dimension_preference for tree/brace map when specific diagram selected.
   */
  function getTemplateDimensionPreference(): string | null {
    if (selectedChartType.value !== '树形图' && selectedChartType.value !== '括号图') {
      return null
    }
    const v = templateSlots.value['criterion']?.trim()
    return v || null
  }

  /**
   * Get fixed_dimension for bridge map when specific diagram selected.
   */
  function getTemplateFixedDimension(): string | null {
    if (selectedChartType.value !== '桥形图') return null
    const v = templateSlots.value['relation']?.trim()
    return v || null
  }

  function reset(): void {
    removeListeners()
    theme.value = 'light'
    language.value = 'zh'
    promptLanguage.value = 'zh'
    matchPromptToUi.value = true
    uiLanguageExplicit.value = false
    browserLocaleHintDismissed.value = false
    isMobile.value = false
    sidebarCollapsed.value = isOfficeEmbedDesktop()
    wireframeMode.value = false
    exportWireframeOutline.value = false
    exportRasterCapture.value = false
    currentMode.value = 'mindmate'
    selectedChartType.value = '选择具体图示'
    templateSlots.value = {}
    freeInputValue.value = ''
    languagePolicyAllowZh.value = true
    bilingualUiEnabled.value = false
    presenterUiLocale.value = defaultPresenterUiLocale(true)
    authPageBilingual.value = false
    uiVersion.value = detectDefaultUiVersion()
    localStorage.removeItem(THEME_KEY)
    localStorage.removeItem(LANGUAGE_KEY)
    localStorage.removeItem(PROMPT_LANGUAGE_KEY)
    localStorage.removeItem(MATCH_PROMPT_TO_UI_KEY)
    localStorage.removeItem(UI_LANGUAGE_EXPLICIT_KEY)
    localStorage.removeItem(BROWSER_LOCALE_HINT_KEY)
    localStorage.removeItem(UI_VERSION_KEY)
    localStorage.removeItem(MINDMAP_CANVAS_MODE_KEY)
    localStorage.removeItem(MINDMAP_CANVAS_V2_DEFAULT_MIGRATION_KEY)
    localStorage.removeItem(MINDMAP_CANVAS_LEGACY_ARCHIVED_KEY)
    markCanvasInputDeviceStale()
    localStorage.removeItem(E_BLACKBOARD_OPTIMIZE_KEY)
    localStorage.removeItem('mindgraph_sidebar_poem_enabled')
    localStorage.removeItem('mindgraph_sidebar_subtitle_mode')
    localStorage.removeItem('mindgraph_sidebar_subtitle_org_default_migrated')
    localStorage.removeItem(BILINGUAL_UI_KEY)
    localStorage.removeItem(PRESENTER_UI_LOCALE_KEY)
    applyTheme()
    initFromStorage()
  }

  // Initialize
  initFromStorage()

  return {
    // State
    theme,
    language,
    promptLanguage,
    matchPromptToUi,
    uiLanguageExplicit,
    browserLocaleHintDismissed,
    uiVersion,
    mindMapCanvasMode,
    canvasInputMode,
    bilingualUiEnabled,
    presenterUiLocale,
    authPageBilingual,
    isMobile,
    sidebarCollapsed,
    wireframeMode,
    exportWireframeOutline,
    exportRasterCapture,
    currentMode,
    selectedChartType,
    templateSlots,
    freeInputValue,

    // Getters
    effectiveTheme,
    isDark,

    // Actions
    initFromStorage,
    setTheme,
    toggleTheme,
    setLanguage,
    setPromptLanguage,
    setMatchPromptToUi,
    setUiLanguageExplicit,
    setBrowserLocaleHintDismissed,
    toggleLanguage,
    languagePolicyAllowZh,
    setLanguagePolicyAllowZh,
    setUiVersion,
    setMindMapCanvasMode,
    setCanvasInputMode,
    hydrateCanvasInputFromDevice,
    setBilingualUiEnabled,
    setPresenterUiLocale,
    setAuthPageBilingual,
    applyUiVersionFromServerProfile,
    applyLanguageFromServerProfile,
    applyGuestLocaleFromBrowser,
    syncGuestLocaleFromBrowser,
    checkMobile,
    setSidebarCollapsed,
    toggleSidebar,
    toggleWireframe,
    setExportWireframeOutline,
    setExportRasterCapture,
    setCurrentMode,
    toggleMode,
    setSelectedChartType,
    setTemplateSlot,
    clearTemplateSlots,
    setFreeInputValue,
    hasValidSlots,
    getTemplateText,
    getTemplateTopic,
    getTemplateDimensionPreference,
    getTemplateFixedDimension,
    reset,
  }
})
