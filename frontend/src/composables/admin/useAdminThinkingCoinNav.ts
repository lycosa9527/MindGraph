/**
 * Sidebar state for 思维币管理.
 */
import type { ComputedRef } from 'vue'
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import {
  THINKING_COIN_NAV_ITEMS,
  type ThinkingCoinAdminSubtab,
  defaultThinkingCoinAdminSubtab,
  resolveThinkingCoinAdminSubtab,
  thinkingCoinSidebarSubtab,
} from '@/composables/admin/adminThinkingCoinNav'

export function useAdminThinkingCoinNav(options: { currentAdminTab: ComputedRef<string | null> }) {
  const router = useRouter()
  const route = useRoute()
  const thinkingCoinNavExpanded = ref(false)

  const currentThinkingCoinSubtab = computed((): ThinkingCoinAdminSubtab | null => {
    if (options.currentAdminTab.value !== 'thinking_coins') {
      return null
    }
    const raw = route.query.subtab
    return resolveThinkingCoinAdminSubtab(typeof raw === 'string' ? raw : null)
  })

  function navigateThinkingCoinSubtab(subtab: ThinkingCoinAdminSubtab): void {
    const query: Record<string, string> = {
      tab: 'thinking_coins',
      subtab,
    }
    const orgId = route.query.organization_id
    if (typeof orgId === 'string' && orgId.trim()) {
      query.organization_id = orgId
    }
    void router.push({ path: '/admin', query })
  }

  function toggleThinkingCoinNav(): void {
    if (options.currentAdminTab.value === 'thinking_coins') {
      thinkingCoinNavExpanded.value = !thinkingCoinNavExpanded.value
      return
    }
    thinkingCoinNavExpanded.value = true
    navigateThinkingCoinSubtab(currentThinkingCoinSubtab.value ?? defaultThinkingCoinAdminSubtab())
  }

  function thinkingCoinSubItemClass(subtab: ThinkingCoinAdminSubtab) {
    const current = currentThinkingCoinSubtab.value
    return {
      'is-active': current !== null && thinkingCoinSidebarSubtab(current) === subtab,
    }
  }

  watch(
    () => options.currentAdminTab.value,
    (tab) => {
      if (tab === 'thinking_coins') {
        thinkingCoinNavExpanded.value = true
      }
    },
    { immediate: true }
  )

  return {
    thinkingCoinNavExpanded,
    thinkingCoinNavItems: THINKING_COIN_NAV_ITEMS,
    currentThinkingCoinSubtab,
    navigateThinkingCoinSubtab,
    toggleThinkingCoinNav,
    thinkingCoinSubItemClass,
  }
}
