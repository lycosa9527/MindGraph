<script setup lang="ts">
/**
 * Apply button for 系统设置 → 功能 (AdminPage header, top right).
 */
import { computed } from 'vue'

import { storeToRefs } from 'pinia'

import { useAdminEventBus } from '@/composables/admin/useAdminEventBus'
import { useAdminPanelStore } from '@/stores'

const adminPanel = useAdminPanelStore()
const { featuresToolbar } = storeToRefs(adminPanel)
const { emit: emitAdminEvent } = useAdminEventBus('AdminFeaturesHeaderToolbar')

const saving = computed(() => featuresToolbar.value?.saving ?? false)

function onApply(): void {
  emitAdminEvent('admin:toolbar_action', { action: 'features_save', tab: 'settings' })
}
</script>

<template>
  <el-button
    v-if="featuresToolbar"
    type="primary"
    size="small"
    class="admin-features-apply-btn shrink-0"
    :loading="saving"
    @click="onApply"
  >
    <I18nText k="admin.featuresSave" />
  </el-button>
</template>

<style scoped>
.admin-features-apply-btn {
  --el-button-bg-color: #247aeb;
  --el-button-border-color: #247aeb;
  --el-button-text-color: #ffffff;
  --el-button-hover-bg-color: #1b6be3;
  --el-button-hover-border-color: #1b6be3;
  --el-button-hover-text-color: #ffffff;
  --el-button-active-bg-color: #1b6be3;
  --el-button-active-border-color: #1b6be3;
  background: linear-gradient(90deg, #247aeb 0%, #47adfa 100%);
  box-shadow: 0 4px 10px rgb(38 115 217 / 0.25);
  font-weight: 500;
  border-radius: 6px;
}
</style>
