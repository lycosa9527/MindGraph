<script setup lang="ts">
/**
 * School dashboard header action — open the add-member dialog.
 */
import { computed } from 'vue'
import { useRoute } from 'vue-router'

import { Plus } from '@element-plus/icons-vue'

import I18nText from '@/components/common/I18nText.vue'
import {
  type DataCenterView,
  canViewDataCenterSubView,
  defaultDataCenterView,
  isDataCenterView,
} from '@/composables/admin/adminDataCenterViews'
import { useAdminAccess } from '@/composables/admin/useAdminAccess'
import { useAdminEventBus } from '@/composables/admin/useAdminEventBus'
import { useAdminOrgScope } from '@/composables/admin/useAdminOrgScope'

const route = useRoute()
const { can, capabilities, isReadOnly } = useAdminAccess()
const { effectiveOrgId } = useAdminOrgScope()
const { emit: emitAdminEvent } = useAdminEventBus('AdminSchoolAddMemberHeaderButton')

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

const showAddMemberButton = computed(
  () =>
    dataCenterView.value === 'school_dashboard' &&
    effectiveOrgId.value != null &&
    !isReadOnly.value &&
    (can('tab.users.edit') ||
      (can('scope.org') && (can('tab.school_dashboard.view') || can('tab.data_center.view'))))
)

function onAddMember(): void {
  if (!showAddMemberButton.value) {
    return
  }
  emitAdminEvent('admin:toolbar_action', {
    action: 'open_add_school_member',
    tab: 'data_center',
  })
}
</script>

<template>
  <el-button
    v-if="showAddMemberButton"
    type="primary"
    size="small"
    class="admin-swiss-btn admin-swiss-btn--primary admin-school-add-member-header-btn shrink-0"
    @click="onAddMember"
  >
    <el-icon class="mr-1"><Plus /></el-icon>
    <I18nText
      k="admin.schoolAddMemberButton"
      dense
    />
  </el-button>
</template>

<style scoped src="@/styles/admin-swiss-controls.css"></style>
