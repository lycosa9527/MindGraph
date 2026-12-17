/**
 * Visible management panel tabs (capability + feature gated).
 */
import { computed, onMounted } from 'vue'

import { hasVisibleFeatureDevNav } from '@/composables/admin/adminFeatureDevNav'
import { ADMIN_PANEL_TAB_CONFIG } from '@/composables/admin/adminPanelTabs'
import { useAdminAccess } from '@/composables/admin/useAdminAccess'
import { useFeatureFlags } from '@/composables/core/useFeatureFlags'

export function useAdminPanelTabs(options?: { loadOnMount?: boolean }) {
  const {
    featureSmartResponse,
    featureTeacherUsage,
    featureKittyAgent,
    featureMindmateExport,
    featureThinkingCoins,
    featureVod,
    featureStudentLearningSpace,
  } = useFeatureFlags()
  const { canViewTab, canViewSettingsSubtab, loadCapabilities } = useAdminAccess()

  const tabs = computed(() => {
    let visible = ADMIN_PANEL_TAB_CONFIG.filter((tab) => canViewTab(tab.name))
    // Showcase admin is capability-gated only (not hidden when FEATURE_SHOWCASE is off).
    if (!featureThinkingCoins.value) {
      visible = visible.filter((tab) => tab.name !== 'thinking_coins')
    }
    if (!featureVod.value) {
      visible = visible.filter((tab) => tab.name !== 'vod')
    }
    if (!featureStudentLearningSpace.value) {
      visible = visible.filter((tab) => tab.name !== 'learning_space')
    }
    const featureDevVisible = hasVisibleFeatureDevNav({
      canViewSettingsSubtab,
      featureSmartResponse: featureSmartResponse.value,
      featureTeacherUsage: featureTeacherUsage.value,
      featureKittyAgent: featureKittyAgent.value,
      featureMindmateExport: featureMindmateExport.value,
    })
    if (!featureDevVisible) {
      visible = visible.filter((tab) => tab.name !== 'feature_dev')
    }
    return visible
  })

  if (options?.loadOnMount !== false) {
    onMounted(() => {
      void loadCapabilities()
    })
  }

  return {
    tabs,
    loadCapabilities,
  }
}
