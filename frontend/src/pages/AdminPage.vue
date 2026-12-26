<script setup lang="ts">
/**
 * Admin Page — unified management panel; tab navigation lives in the sidebar.
 */
import { computed, defineAsyncComponent, onMounted } from 'vue'
import { useRoute } from 'vue-router'

import { storeToRefs } from 'pinia'

import { Plus } from '@element-plus/icons-vue'

import AdminFeaturesHeaderToolbar from '@/components/admin/AdminFeaturesHeaderToolbar.vue'
import AdminMindMateExportHeaderToolbar from '@/components/admin/AdminMindMateExportHeaderToolbar.vue'
import AdminRolesHeaderToolbar from '@/components/admin/AdminRolesHeaderToolbar.vue'
import AdminTeachingDesignHeaderToolbar from '@/components/admin/AdminTeachingDesignHeaderToolbar.vue'
import I18nText from '@/components/common/I18nText.vue'
import SchoolDashboardOrgPicker from '@/components/school/SchoolDashboardOrgPicker.vue'
import { useAdminAccess } from '@/composables/admin/useAdminAccess'
import { useAdminEventBus } from '@/composables/admin/useAdminEventBus'
import { useAdminHeaderBreadcrumb } from '@/composables/admin/useAdminHeaderBreadcrumb'
import { useAdminPanelTabs } from '@/composables/admin/useAdminPanelTabs'
import { useAdminRouteSync } from '@/composables/admin/useAdminRouteSync'
import { useAdminPanelStore } from '@/stores/adminPanel'
import { useAuthStore } from '@/stores/auth'
import { isAdminPublicDashboardRoute } from '@/utils/publicDashboardRoute'
import { isSchoolDashboardGraphTab } from '@/utils/schoolDashboardGraphTab'

/** Each tab is its own chunk, so the shell does not ship ECharts, the editor, or KaTeX. */
const AdminDataCenterTab = defineAsyncComponent(
  () => import('@/components/admin/AdminDataCenterTab.vue')
)
const AdminUsersPanel = defineAsyncComponent(() => import('@/components/admin/AdminUsersPanel.vue'))
const AdminSchoolsTab = defineAsyncComponent(() => import('@/components/admin/AdminSchoolsTab.vue'))
const AdminInviteUsersTab = defineAsyncComponent(
  () => import('@/components/admin/AdminInviteUsersTab.vue')
)
const AdminShowcaseTab = defineAsyncComponent(
  () => import('@/components/admin/AdminShowcaseTab.vue')
)
/** VOD SDK packages may be absent locally; keep the other tabs loadable. */
const AdminVodTab = defineAsyncComponent(() => import('@/components/admin/AdminVodTab.vue'))
const AdminLearningSpaceTab = defineAsyncComponent(
  () => import('@/components/admin/AdminLearningSpaceTab.vue')
)
const AdminFeatureDevTab = defineAsyncComponent(
  () => import('@/components/admin/AdminFeatureDevTab.vue')
)
const AdminSystemSettingsTab = defineAsyncComponent(
  () => import('@/components/admin/AdminSystemSettingsTab.vue')
)
const AdminThinkingCoinManageTab = defineAsyncComponent(
  () => import('@/components/admin/AdminThinkingCoinManageTab.vue')
)
const AdminSchoolDashboardGraphExportToolbar = defineAsyncComponent(
  () => import('@/components/admin/AdminSchoolDashboardGraphExportToolbar.vue')
)

const route = useRoute()
const { can, canEditTab, isTabReadOnly, loadCapabilities, isReadOnly, canViewSettingsSubtab } =
  useAdminAccess()
const { tabs } = useAdminPanelTabs({ loadOnMount: false })
const { activeTab } = useAdminRouteSync({ tabs })
const adminPanel = useAdminPanelStore()
const authStore = useAuthStore()
const { selectedOrgId, schoolDashboardTab } = storeToRefs(adminPanel)
const { emit: emitAdminEvent } = useAdminEventBus('AdminPage')

const hasGlobalScope = computed(() => can('scope.global'))

const headerBreadcrumb = useAdminHeaderBreadcrumb({
  activeTab,
  route,
  tabs,
  hasGlobalScope,
})

const showSchoolDashboardPicker = computed(() => {
  if (activeTab.value !== 'data_center') {
    return false
  }
  if (!(can('scope.global') || can('scope.bound_orgs'))) {
    return false
  }
  if (route.query.view === 'school_dashboard') {
    return true
  }
  return can('scope.bound_orgs') && !can('scope.global')
})

const showSchoolAddMemberButton = computed(
  () =>
    activeTab.value === 'data_center' &&
    route.query.view === 'school_dashboard' &&
    selectedOrgId.value != null &&
    !isReadOnly.value &&
    (can('tab.users.edit') ||
      (can('scope.org') && (can('tab.school_dashboard.view') || can('tab.data_center.view'))))
)

const showSchoolGraphExportButton = computed(
  () =>
    authStore.isSuperAdmin &&
    activeTab.value === 'data_center' &&
    route.query.view === 'school_dashboard' &&
    isSchoolDashboardGraphTab(schoolDashboardTab.value)
)

const showFeaturesApplyButton = computed(
  () =>
    activeTab.value === 'settings' && route.query.subtab === 'features' && canEditTab('settings')
)

const showRolesHeaderToolbar = computed(
  () =>
    activeTab.value === 'settings' && route.query.subtab === 'roles' && can('tab.settings.roles')
)

const showTeachingDesignHeaderToolbar = computed(
  () =>
    activeTab.value === 'settings' &&
    route.query.subtab === 'teaching_design' &&
    can('tab.settings.teaching_design')
)

const showMindMateExportHeaderToolbar = computed(
  () => activeTab.value === 'feature_dev' && route.query.subtab === 'mindmate_export'
)

const showTabReadOnlyBadge = computed(() => isTabReadOnly(activeTab.value))

/** Super-admin national map dashboard: full-bleed, no admin chrome. */
const isPublicDashboardFullscreen = computed(
  () => isAdminPublicDashboardRoute(route) && canViewSettingsSubtab('public_dashboard')
)

function onHeaderAddSchoolMember(): void {
  emitAdminEvent('admin:toolbar_action', {
    action: 'open_add_school_member',
    tab: 'data_center',
  })
}

onMounted(async () => {
  await loadCapabilities()
})
</script>

<template>
  <div
    class="admin-page flex-1 flex flex-col bg-gray-50 overflow-hidden"
    :class="{ 'admin-page--fullscreen': isPublicDashboardFullscreen }"
  >
    <div
      v-if="!isPublicDashboardFullscreen"
      class="admin-header min-h-16 px-4 py-2 flex items-center justify-between gap-3 shrink-0"
    >
      <nav
        aria-label="breadcrumb"
        class="admin-breadcrumb flex-1 text-sm min-w-0"
      >
        <template
          v-for="(segment, index) in headerBreadcrumb"
          :key="index"
        >
          <span
            v-if="index > 0"
            class="admin-breadcrumb-sep"
            aria-hidden="true"
          >
            /
          </span>
          <span
            class="admin-breadcrumb-segment"
            :class="
              index === headerBreadcrumb.length - 1
                ? 'admin-breadcrumb-current font-semibold'
                : 'admin-breadcrumb-parent'
            "
          >
            <I18nText
              v-if="segment.labelKey"
              :k="segment.labelKey"
              dense
            />
            <template v-else>{{ segment.label }}</template>
          </span>
        </template>
        <span
          v-if="showTabReadOnlyBadge"
          class="text-[#8a9ab5] font-normal ml-2"
        >
          (<I18nText
            k="admin.readOnly"
            dense
          />)
        </span>
      </nav>
      <div class="admin-header-actions flex flex-1 items-center justify-end gap-3 min-w-0">
        <AdminFeaturesHeaderToolbar v-if="showFeaturesApplyButton" />
        <AdminRolesHeaderToolbar v-if="showRolesHeaderToolbar" />
        <AdminTeachingDesignHeaderToolbar v-if="showTeachingDesignHeaderToolbar" />
        <AdminMindMateExportHeaderToolbar v-if="showMindMateExportHeaderToolbar" />
        <SchoolDashboardOrgPicker
          v-if="showSchoolDashboardPicker"
          compact
        />
        <el-button
          v-if="showSchoolAddMemberButton"
          type="primary"
          size="small"
          class="admin-add-member-btn shrink-0"
          @click="onHeaderAddSchoolMember"
        >
          <el-icon class="mr-1"><Plus /></el-icon>
          <I18nText
            k="admin.schoolAddMemberButton"
            dense
          />
        </el-button>
        <AdminSchoolDashboardGraphExportToolbar v-if="showSchoolGraphExportButton" />
      </div>
    </div>

    <div
      class="admin-body flex-1"
      :class="isPublicDashboardFullscreen ? 'overflow-hidden' : 'overflow-y-auto'"
    >
      <div
        class="admin-content"
        :class="isPublicDashboardFullscreen ? 'admin-content--fullscreen' : 'px-6 py-6'"
      >
        <AdminDataCenterTab
          v-if="activeTab === 'data_center'"
          :read-only="isTabReadOnly('data_center')"
        />
        <AdminUsersPanel
          v-else-if="activeTab === 'users'"
          :read-only="isTabReadOnly('users')"
        />
        <AdminSchoolsTab
          v-else-if="activeTab === 'organizations'"
          :read-only="isTabReadOnly('organizations')"
        />
        <AdminInviteUsersTab v-else-if="activeTab === 'invites'" />
        <AdminShowcaseTab v-else-if="activeTab === 'showcase'" />
        <AdminThinkingCoinManageTab v-else-if="activeTab === 'thinking_coins'" />
        <AdminVodTab v-else-if="activeTab === 'vod'" />
        <AdminLearningSpaceTab v-else-if="activeTab === 'learning_space'" />
        <AdminFeatureDevTab v-else-if="activeTab === 'feature_dev'" />
        <AdminSystemSettingsTab v-else-if="activeTab === 'settings'" />
      </div>
    </div>
  </div>
</template>

<style scoped>
.admin-page {
  min-height: 0;
}

.admin-header {
  background: var(--swiss-surface, #fff);
  box-shadow: var(--swiss-header-shadow, 0 2px 8px rgb(38 89 178 / 0.08));
}

:global(html.dark) .admin-header {
  background: #0f172a;
}

.admin-body {
  min-height: 0;
}

.admin-page .admin-content {
  max-width: 1400px;
  margin: 0 auto;
}

.admin-page--fullscreen {
  background: #0a0e27;
}

.admin-page--fullscreen .admin-body {
  position: relative;
}

.admin-page .admin-content--fullscreen {
  position: absolute;
  inset: 0;
  max-width: none;
  margin: 0;
  width: 100%;
  height: 100%;
  padding: 0;
}

.admin-breadcrumb {
  display: flex;
  align-items: center;
  flex-wrap: nowrap;
  gap: 6px;
}

.admin-breadcrumb-sep {
  color: var(--swiss-border-strong, #d6e5f7);
  font-weight: 300;
  user-select: none;
}

.admin-breadcrumb-parent {
  color: var(--swiss-subtle, #8a9ab5);
}

.admin-breadcrumb-current {
  color: var(--swiss-ink, #1e3358);
}

.admin-breadcrumb-segment {
  min-width: 0;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.admin-breadcrumb-segment :deep(.i18n-label) {
  max-width: 100%;
}

.admin-breadcrumb-segment :deep(.i18n-label__primary),
.admin-breadcrumb-segment :deep(.i18n-label__secondary) {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.admin-new-school-btn {
  --el-button-bg-color: #ffffff;
  --el-button-border-color: #d6e5f7;
  --el-button-hover-bg-color: #f5f9fe;
  --el-button-hover-border-color: #d6e5f7;
  --el-button-hover-text-color: #1e3358;
  --el-button-active-bg-color: #eaf2fe;
  --el-button-active-border-color: #1b6be3;
  --el-button-text-color: #2c4467;
  font-weight: 500;
  border-radius: 6px;
}

.admin-add-member-btn {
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
