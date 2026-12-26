<script setup lang="ts">
/**
 * Token usage chart + period summary cards (user modal — Usage tab).
 */
import { ref } from 'vue'

import { Loading } from '@element-plus/icons-vue'

import AdminSwissPeriodCard from '@/components/admin/swiss/AdminSwissPeriodCard.vue'
import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables'

defineProps<{
  chartLoading: boolean
  chartHasData: boolean
  period: 'today' | 'week' | 'month' | 'total'
  periodCards: { today: string; week: string; month: string; total: string }
}>()

const emit = defineEmits<{
  (e: 'switchPeriod', p: 'today' | 'week' | 'month' | 'total'): void
}>()

const { t } = useLanguage()

const chartRef = ref<HTMLCanvasElement | null>(null)

defineExpose({ chartRef })
</script>

<template>
  <div class="user-token-tab school-token-tab space-y-4">
    <div
      v-if="chartLoading"
      class="flex justify-center items-center h-56"
    >
      <el-icon
        class="is-loading admin-geek-trend-dialog__loading"
        :size="32"
      >
        <Loading />
      </el-icon>
    </div>
    <template v-else>
      <div
        v-if="!chartHasData"
        class="admin-geek-trend-dialog__empty flex justify-center items-center h-56"
      >
        <I18nText k="admin.trendChartNoData" />
      </div>
      <div
        v-else
        class="school-modal-chart-panel relative h-56 min-h-[220px] w-full min-w-0"
      >
        <canvas
          ref="chartRef"
          class="block w-full h-full"
        />
      </div>
      <div class="grid grid-cols-1 min-[400px]:grid-cols-2 lg:grid-cols-4 gap-3">
        <AdminSwissPeriodCard
          v-for="item in [
            { key: 'today' as const, label: t('admin.today'), value: periodCards.today },
            { key: 'week' as const, label: t('admin.pastWeek'), value: periodCards.week },
            { key: 'month' as const, label: t('admin.pastMonth'), value: periodCards.month },
            { key: 'total' as const, label: t('admin.allTime'), value: periodCards.total },
          ]"
          :key="item.key"
          :label="item.label"
          :value="item.value"
          :active="period === item.key"
          theme="storage"
          @click="emit('switchPeriod', item.key)"
        />
      </div>
    </template>
  </div>
</template>
