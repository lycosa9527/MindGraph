<script setup lang="ts">
/**
 * Geek-style trend dialog used by dashboard and org token charts.
 */
import { ref } from 'vue'

import { Loading } from '@element-plus/icons-vue'

import AdminSwissPeriodCard from '@/components/admin/swiss/AdminSwissPeriodCard.vue'
import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables'

defineProps<{
  visible: boolean
  title: string
  loading: boolean
  hasData: boolean
  period: 'today' | 'week' | 'month' | 'total'
  periodCards: { today: string; week: string; month: string; total: string }
}>()

const emit = defineEmits<{
  'update:visible': [value: boolean]
  switchPeriod: [period: 'today' | 'week' | 'month' | 'total']
  close: []
}>()

const { t } = useLanguage()
const chartRef = ref<HTMLCanvasElement | null>(null)

defineExpose({ chartRef })

function onVisibleChange(value: boolean): void {
  emit('update:visible', value)
  if (!value) {
    emit('close')
  }
}
</script>

<template>
  <el-dialog
    :model-value="visible"
    class="school-settings-dialog mindbot-settings-dialog mindbot-swiss-dialog admin-geek-trend-dialog"
    width="min(720px, 94vw)"
    destroy-on-close
    append-to-body
    align-center
    modal-class="mindbot-swiss-backdrop"
    :show-close="true"
    @update:model-value="onVisibleChange"
  >
    <template #header>
      <div class="mindbot-swiss-header mindbot-config-header">
        <span class="mindbot-swiss-header__glyph">◇</span>
        <span class="mindbot-swiss-header__title">{{ title }}</span>
      </div>
    </template>
    <div class="mindbot-config-body">
      <div
        class="mindbot-config-scanlines"
        aria-hidden="true"
      />
      <div class="mindbot-swiss-form-wrap school-token-tab space-y-4">
        <div
          v-if="loading"
          class="admin-geek-trend-dialog__loading flex justify-center items-center h-56"
        >
          <el-icon
            class="is-loading"
            :size="32"
          >
            <Loading />
          </el-icon>
        </div>
        <template v-else>
          <div
            v-if="!hasData"
            class="admin-geek-trend-dialog__empty flex justify-center items-center h-56"
          >
            <I18nText k="admin.trendChartNoData" />
          </div>
          <div
            v-else
            class="school-modal-chart-panel relative h-60 min-h-[240px] w-full min-w-0"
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
    </div>
    <template #footer>
      <div class="mindbot-swiss-footer">
        <button
          type="button"
          class="mindbot-swiss-footer__close"
          @click="onVisibleChange(false)"
        >
          <I18nText k="common.close" />
        </button>
      </div>
    </template>
  </el-dialog>
</template>

<style>
@import '@/styles/admin-geek-trend-dialog.css';
</style>
