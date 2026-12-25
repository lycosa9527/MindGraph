/**
 * Ribbon height + last tab. Account default in Postgres; no browser storage.
 * File is a destination tab and is never persisted as the landing tab.
 * Tools start collapsed; click a tab to expand, click the active tab again
 * to collapse. `classic` is the expanded tools row.
 */
import { type MaybeRefOrGetter, onUnmounted, ref, toValue, watch } from 'vue'

import { useLearningAiGate } from '@/composables/learningSpace/useLearningAiGate'
import { useAuthStore } from '@/stores'
import { isTeacherOffline } from '@/teacher/runtime'
import { authFetch } from '@/utils/api'

import {
  DEFAULT_MIND_MAP_RIBBON_TAB,
  type MindMapRibbonTabId,
  resolveLandingMindMapRibbonTab,
} from './mindMapRibbonTypes'

const API_PATH = '/api/auth/diagram-preferences'
const PERSIST_DEBOUNCE_MS = 400

export function useMindMapRibbonState(options?: { advancedLayout?: MaybeRefOrGetter<boolean> }) {
  const authStore = useAuthStore()
  const { showCanvasAiFeatures } = useLearningAiGate()
  const classic = ref(false)
  const activeTab = ref<MindMapRibbonTabId>(DEFAULT_MIND_MAP_RIBBON_TAB)
  const advancedLayoutOn = () => toValue(options?.advancedLayout) === true
  let persistTimer = 0
  let persistInFlight = false

  function hydrateFromUser(): void {
    const user = authStore.user
    if (!user) {
      classic.value = false
      activeTab.value = DEFAULT_MIND_MAP_RIBBON_TAB
      return
    }
    classic.value = user.v3RibbonClassic === true
    activeTab.value = studentSafeRibbonTab(resolveLandingMindMapRibbonTab(user.v3RibbonTab))
  }

  hydrateFromUser()

  watch(
    () => [authStore.user?.id, authStore.user?.v3RibbonClassic, authStore.user?.v3RibbonTab],
    () => {
      if (persistInFlight || persistTimer !== 0) return
      hydrateFromUser()
    }
  )

  function studentSafeRibbonTab(tab: MindMapRibbonTabId): MindMapRibbonTabId {
    if ((authStore.user?.role === 'student' || isTeacherOffline()) && tab === 'research') {
      return DEFAULT_MIND_MAP_RIBBON_TAB
    }
    if (!showCanvasAiFeatures.value && tab === 'ai') {
      return DEFAULT_MIND_MAP_RIBBON_TAB
    }
    if (tab === 'advanced' && !advancedLayoutOn()) {
      return DEFAULT_MIND_MAP_RIBBON_TAB
    }
    return tab
  }

  watch(
    () => advancedLayoutOn(),
    (on) => {
      if (!on && activeTab.value === 'advanced') {
        activeTab.value = DEFAULT_MIND_MAP_RIBBON_TAB
        return
      }
      if (on && resolveLandingMindMapRibbonTab(authStore.user?.v3RibbonTab) === 'advanced') {
        activeTab.value = 'advanced'
      }
    }
  )

  watch(showCanvasAiFeatures, (on) => {
    if (!on && activeTab.value === 'ai') {
      activeTab.value = DEFAULT_MIND_MAP_RIBBON_TAB
    }
  })

  function tabToPersist(): MindMapRibbonTabId {
    if (activeTab.value !== 'file') return activeTab.value
    return studentSafeRibbonTab(resolveLandingMindMapRibbonTab(authStore.user?.v3RibbonTab))
  }

  function patchAuthUser(nextClassic: boolean, nextTab: MindMapRibbonTabId): void {
    if (!authStore.user) return
    authStore.patchPersistedUser({
      v3RibbonClassic: nextClassic,
      v3RibbonTab: nextTab,
    })
  }

  async function persistNow(): Promise<void> {
    if (!authStore.isAuthenticated) return
    persistInFlight = true
    const landingTab = tabToPersist()
    try {
      const response = await authFetch(API_PATH, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          v3_ribbon_classic: classic.value,
          v3_ribbon_tab: landingTab,
        }),
      })
      if (!response.ok) return
      const data = (await response.json().catch(() => ({}))) as {
        v3_ribbon_classic?: boolean
        v3_ribbon_tab?: string | null
      }
      const savedClassic = data.v3_ribbon_classic === true
      const savedTab = studentSafeRibbonTab(resolveLandingMindMapRibbonTab(data.v3_ribbon_tab))
      classic.value = savedClassic
      if (activeTab.value !== 'file') {
        activeTab.value = savedTab
      }
      patchAuthUser(savedClassic, savedTab)
    } finally {
      persistInFlight = false
    }
  }

  function schedulePersist(): void {
    if (!authStore.isAuthenticated) return
    if (persistTimer !== 0) {
      window.clearTimeout(persistTimer)
    }
    persistTimer = window.setTimeout(() => {
      persistTimer = 0
      void persistNow()
    }, PERSIST_DEBOUNCE_MS)
  }

  function setClassic(next: boolean): void {
    if (classic.value === next) return
    classic.value = next
    patchAuthUser(next, tabToPersist())
    schedulePersist()
  }

  function toggleClassic(): void {
    setClassic(!classic.value)
  }

  function setActiveTab(tab: MindMapRibbonTabId): void {
    const next = studentSafeRibbonTab(tab)
    if (activeTab.value === next) return
    activeTab.value = next
    if (next === 'file') return
    patchAuthUser(classic.value, next)
    schedulePersist()
  }

  /**
   * Title-row tab click: collapsed → expand (and switch tab);
   * expanded + same tab → collapse; expanded + other tab → switch.
   */
  function selectTab(tab: MindMapRibbonTabId): void {
    if (!classic.value) {
      setActiveTab(tab)
      setClassic(true)
      return
    }
    if (activeTab.value === tab) {
      setClassic(false)
      return
    }
    setActiveTab(tab)
  }

  onUnmounted(() => {
    if (persistTimer !== 0) {
      window.clearTimeout(persistTimer)
      persistTimer = 0
      void persistNow()
    }
  })

  return {
    classic,
    activeTab,
    setClassic,
    toggleClassic,
    setActiveTab,
    selectTab,
  }
}
