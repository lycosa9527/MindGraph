<script setup lang="ts">
/**
 * System settings — roles, database, performance, and integrations.
 */
import { computed, defineAsyncComponent, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import AdminActivitiesTab from '@/components/admin/AdminActivitiesTab.vue'
import AdminCosTab from '@/components/admin/AdminCosTab.vue'
import AdminDatabaseTab from '@/components/admin/AdminDatabaseTab.vue'
import AdminErrorsTab from '@/components/admin/AdminErrorsTab.vue'
import AdminFeaturesTab from '@/components/admin/AdminFeaturesTab.vue'
import AdminLibraryTab from '@/components/admin/AdminLibraryTab.vue'
import AdminLlmControlTab from '@/components/admin/AdminLlmControlTab.vue'
import AdminPerformanceTab from '@/components/admin/AdminPerformanceTab.vue'
import AdminRolesTab from '@/components/admin/AdminRolesTab.vue'
import AdminTeachingDesignTemplateTab from '@/components/admin/AdminTeachingDesignTemplateTab.vue'
import AdminUserDropdownTab from '@/components/admin/AdminUserDropdownTab.vue'
import {
  type SettingsSubtab,
  defaultSettingsSubtab,
  isSettingsSubtab,
  visibleSettingsSubtabs,
} from '@/composables/admin/adminSettingsNav'
import { useAdminAccess } from '@/composables/admin/useAdminAccess'
import { useFeatureFlags } from '@/composables/core/useFeatureFlags'

/** China-map dashboard ships ECharts. Load it only on that subtab. */
const AdminPublicDashboardTab = defineAsyncComponent(
  () => import('@/components/admin/AdminPublicDashboardTab.vue')
)
const MindAgentOpsTab = defineAsyncComponent(() => import('@/mindagent/ops/MindAgentOpsTab.vue'))

const route = useRoute()
const router = useRouter()
const { canViewSettingsSubtab } = useAdminAccess()
const { featureLibrary, featureMindagent } = useFeatureFlags()

const activeSubtab = ref<SettingsSubtab>(
  isSettingsSubtab(route.query.subtab as string)
    ? (route.query.subtab as SettingsSubtab)
    : defaultSettingsSubtab()
)

const allowedSubtabs = computed(() =>
  visibleSettingsSubtabs({
    canViewSettingsSubtab,
    featureLibrary: featureLibrary.value,
    featureMindagent: featureMindagent.value,
  })
)

watch(
  () => route.query.subtab,
  (sub) => {
    if (sub && typeof sub === 'string' && isSettingsSubtab(sub)) {
      activeSubtab.value = sub
    }
  }
)

watch(activeSubtab, (sub) => {
  const current = route.query.subtab as string
  if (sub !== current) {
    const query: Record<string, string | string[]> = {
      ...route.query,
      tab: 'settings',
      subtab: sub,
    }
    if (sub !== 'roles') {
      delete query.role_tab
    }
    router.replace({ query })
  }
})

watch(
  allowedSubtabs,
  (names) => {
    if (names.length > 0 && !names.includes(activeSubtab.value)) {
      activeSubtab.value = names[0]
    }
  },
  { immediate: true }
)
</script>

<template>
  <div
    class="embedded-settings-body"
    :class="{ 'embedded-settings-body--fullscreen': activeSubtab === 'public_dashboard' }"
  >
    <AdminFeaturesTab v-if="activeSubtab === 'features'" />
    <AdminTeachingDesignTemplateTab v-else-if="activeSubtab === 'teaching_design'" />
    <AdminUserDropdownTab v-else-if="activeSubtab === 'user_dropdown'" />
    <AdminActivitiesTab v-else-if="activeSubtab === 'admin_activities'" />
    <AdminRolesTab v-else-if="activeSubtab === 'roles'" />
    <AdminLibraryTab v-else-if="activeSubtab === 'library'" />
    <AdminDatabaseTab v-else-if="activeSubtab === 'database'" />
    <AdminLlmControlTab v-else-if="activeSubtab === 'llm_control'" />
    <MindAgentOpsTab
      v-else-if="activeSubtab === 'mindagent_ops' && allowedSubtabs.includes('mindagent_ops')"
    />
    <AdminCosTab v-else-if="activeSubtab === 'cos'" />
    <AdminPerformanceTab v-else-if="activeSubtab === 'performance'" />
    <AdminErrorsTab v-else-if="activeSubtab === 'errors'" />
    <AdminPublicDashboardTab v-else-if="activeSubtab === 'public_dashboard'" />
  </div>
</template>

<style scoped>
.embedded-settings-body--fullscreen {
  position: relative;
  width: 100%;
  height: 100%;
  min-height: 0;
}
</style>
