<script setup lang="ts">
/**
 * Platform DAU / TPD KPI row for 数据中心 → 平台数据.
 */
import { type Component, computed } from 'vue'

import { Coin, Connection, TrendCharts, User } from '@element-plus/icons-vue'

import AdminPlatformActivityKpiHint from '@/components/admin/AdminPlatformActivityKpiHint.vue'
import AdminSwissKpiCard from '@/components/admin/swiss/AdminSwissKpiCard.vue'
import {
  type PlatformActivityTrendMetric,
  formatAdminTrendNumber,
} from '@/composables/admin/useAdminTrendChart'
import type { AdminSwissStatTheme } from '@/constants/adminSwissStatTheme'

const props = defineProps<{
  dailyActiveUsers: number
  dailyTokenConsumption: number
  tokensPerDau: number
  effectiveTpdRatio: number
}>()

const emit = defineEmits<{
  select: [metric: PlatformActivityTrendMetric]
}>()

interface ActivityKpiCard {
  metric: PlatformActivityTrendMetric
  titleKey: string
  value: string | number
  icon: Component
  theme: AdminSwissStatTheme
  whatKey: string
  whyKey: string
  howKey: string
}

function formatAverageTpd(num: number): string {
  if (num >= 1000000) return `${(num / 1000000).toFixed(1)}M`
  if (num >= 1000) return `${(num / 1000).toFixed(1)}K`
  return num.toLocaleString(undefined, {
    maximumFractionDigits: 1,
    minimumFractionDigits: 0,
  })
}

const cards = computed<ActivityKpiCard[]>(() => {
  const tokensPerDauDisplay =
    props.dailyActiveUsers <= 0 ? '—' : formatAverageTpd(props.tokensPerDau)
  const effectiveRatioDisplay =
    props.dailyTokenConsumption <= 0
      ? '—'
      : `${props.effectiveTpdRatio.toLocaleString(undefined, {
          maximumFractionDigits: 1,
          minimumFractionDigits: 0,
        })}%`

  return [
    {
      metric: 'dau',
      titleKey: 'admin.dailyActiveUsers',
      value: props.dailyActiveUsers,
      icon: User,
      theme: 'platform',
      whatKey: 'admin.dailyActiveUsersHintWhat',
      whyKey: 'admin.dailyActiveUsersHintWhy',
      howKey: 'admin.dailyActiveUsersHintHow',
    },
    {
      metric: 'tpd',
      titleKey: 'admin.dailyTokenConsumption',
      value: formatAdminTrendNumber(props.dailyTokenConsumption),
      icon: Connection,
      theme: 'storage',
      whatKey: 'admin.dailyTokenConsumptionHintWhat',
      whyKey: 'admin.dailyTokenConsumptionHintWhy',
      howKey: 'admin.dailyTokenConsumptionHintHow',
    },
    {
      metric: 'tokens_per_dau',
      titleKey: 'admin.tokensPerDau',
      value: tokensPerDauDisplay,
      icon: TrendCharts,
      theme: 'integration',
      whatKey: 'admin.tokensPerDauHintWhat',
      whyKey: 'admin.tokensPerDauHintWhy',
      howKey: 'admin.tokensPerDauHintHow',
    },
    {
      metric: 'effective_tpd_ratio',
      titleKey: 'admin.effectiveTpdRatio',
      value: effectiveRatioDisplay,
      icon: Coin,
      theme: 'success',
      whatKey: 'admin.effectiveTpdRatioHintWhat',
      whyKey: 'admin.effectiveTpdRatioHintWhy',
      howKey: 'admin.effectiveTpdRatioHintHow',
    },
  ]
})
</script>

<template>
  <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 mt-6">
    <el-tooltip
      v-for="card in cards"
      :key="card.titleKey"
      placement="top"
      :show-after="250"
      popper-class="platform-activity-kpi-hint-popper"
    >
      <div class="min-w-0">
        <AdminSwissKpiCard
          :title-key="card.titleKey"
          :value="card.value"
          :icon="card.icon"
          :theme="card.theme"
          clickable
          @click="emit('select', card.metric)"
        />
      </div>
      <template #content>
        <AdminPlatformActivityKpiHint
          :what-key="card.whatKey"
          :why-key="card.whyKey"
          :how-key="card.howKey"
        />
      </template>
    </el-tooltip>
  </div>
</template>
