<script setup lang="ts">
/**
 * Org-scoped token trend dialog — chart + synced period summary cards.
 */
import AdminGeekTrendDialog from '@/components/admin/AdminGeekTrendDialog.vue'
import {
  type TokenTrendPeriod,
  type TokenTrendService,
  useOrgTokenTrendModal,
} from '@/composables/admin/useOrgTokenTrendModal'

const {
  trendModalVisible,
  trendChartTitle,
  trendChartLoading,
  trendChartHasData,
  geekTrendDialogRef,
  periodCards,
  trendPeriod,
  showTrendChart,
  switchTrendPeriod,
  closeTrendModal,
} = useOrgTokenTrendModal()

export interface OpenOrgTokenTrendOptions {
  orgId?: number
  orgName: string
  period?: TokenTrendPeriod
  service?: TokenTrendService
  useSchoolStatsEndpoint?: boolean
}

function openTrend(options: OpenOrgTokenTrendOptions): void {
  void showTrendChart(options)
}

defineExpose({
  openTrend,
  closeTrendModal,
})
</script>

<template>
  <AdminGeekTrendDialog
    ref="geekTrendDialogRef"
    v-model:visible="trendModalVisible"
    :title="trendChartTitle"
    :loading="trendChartLoading"
    :has-data="trendChartHasData"
    :period="trendPeriod"
    :period-cards="periodCards"
    @switch-period="switchTrendPeriod"
    @close="closeTrendModal"
  />
</template>
