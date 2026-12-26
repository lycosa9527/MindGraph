<script setup lang="ts">
/**
 * Super-admin school dashboard — export the current analysis tab graphs as a ZIP.
 */
import { computed, ref } from 'vue'

import { storeToRefs } from 'pinia'

import { Download } from '@element-plus/icons-vue'

import { useLanguage, useNotifications } from '@/composables'
import { useAdminOrgScope } from '@/composables/admin/useAdminOrgScope'
import { useAdminPanelStore } from '@/stores/adminPanel'
import { exportSchoolDashboardGraphsZip } from '@/utils/schoolDashboardGraphExport'
import { isSchoolDashboardGraphTab } from '@/utils/schoolDashboardGraphTab'

const { t } = useLanguage()
const notify = useNotifications()
const adminPanel = useAdminPanelStore()
const { schoolDashboardTab } = storeToRefs(adminPanel)
const { effectiveOrgName } = useAdminOrgScope()
const exporting = ref(false)

const graphTab = computed(() => {
  const tab = schoolDashboardTab.value
  return isSchoolDashboardGraphTab(tab) ? tab : null
})

const tabLabel = computed(() => {
  if (graphTab.value === 'feature_usage') {
    return t('admin.schoolFeatureUsage.tab')
  }
  return t('admin.schoolActivity.tab')
})

async function onExport(): Promise<void> {
  const tab = graphTab.value
  if (!tab || exporting.value) {
    return
  }
  exporting.value = true
  try {
    const result = await exportSchoolDashboardGraphsZip({
      orgName: effectiveOrgName.value,
      tabLabel: tabLabel.value,
    })
    if (result === 'empty') {
      notify.errorKey('admin.schoolDashboard.exportGraphsZipEmpty')
      return
    }
    if (result === 'cancelled') {
      return
    }
    notify.successKey('admin.schoolDashboard.exportGraphsZipSuccess')
  } catch {
    notify.errorKey('admin.schoolDashboard.exportGraphsZipError')
  } finally {
    exporting.value = false
  }
}
</script>

<template>
  <el-button
    size="small"
    class="admin-school-graph-export-btn shrink-0"
    :loading="exporting"
    :disabled="graphTab == null"
    @click="onExport"
  >
    <el-icon class="mr-1"><Download /></el-icon>
    <I18nText
      k="admin.schoolDashboard.exportGraphsZip"
      dense
    />
  </el-button>
</template>

<style scoped>
.admin-school-graph-export-btn {
  --el-button-bg-color: #e7e5e4;
  --el-button-border-color: #d6d3d1;
  --el-button-hover-bg-color: #d6d3d1;
  --el-button-hover-border-color: #a8a29e;
  --el-button-hover-text-color: #1c1917;
  --el-button-active-bg-color: #a8a29e;
  --el-button-active-border-color: #78716c;
  --el-button-text-color: #1c1917;
  font-weight: 500;
  border-radius: 9999px;
}
</style>
