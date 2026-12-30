<script setup lang="ts">
/**
 * Super-admin graph ZIP export on the school dashboard activity / usage tabs.
 */
import { computed } from 'vue'
import { useRoute } from 'vue-router'

import { storeToRefs } from 'pinia'

import AdminSchoolDashboardGraphExportToolbar from '@/components/admin/AdminSchoolDashboardGraphExportToolbar.vue'
import {
  type DataCenterView,
  canViewDataCenterSubView,
  defaultDataCenterView,
  isDataCenterView,
} from '@/composables/admin/adminDataCenterViews'
import { useAdminAccess } from '@/composables/admin/useAdminAccess'
import { useAdminPanelStore } from '@/stores/adminPanel'
import { useAuthStore } from '@/stores/auth'
import { isSchoolDashboardGraphTab } from '@/utils/schoolDashboardGraphTab'

const route = useRoute()
const { can, capabilities } = useAdminAccess()
const adminPanel = useAdminPanelStore()
const authStore = useAuthStore()
const { schoolDashboardTab } = storeToRefs(adminPanel)

const hasGlobalDataCenter = computed(() => can('scope.global') && can('tab.data_center.view'))

const dataCenterView = computed((): DataCenterView => {
  const raw = route.query.view
  if (
    typeof raw === 'string' &&
    isDataCenterView(raw) &&
    canViewDataCenterSubView(raw, capabilities.value)
  ) {
    return raw
  }
  return defaultDataCenterView(hasGlobalDataCenter.value)
})

const showGraphExportButton = computed(
  () =>
    authStore.isSuperAdmin &&
    dataCenterView.value === 'school_dashboard' &&
    isSchoolDashboardGraphTab(schoolDashboardTab.value)
)
</script>

<template>
  <AdminSchoolDashboardGraphExportToolbar v-if="showGraphExportButton" />
</template>
