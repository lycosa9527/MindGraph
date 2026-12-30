<script setup lang="ts">
/**
 * Data center view tabs shown beside the admin header title.
 * The school dashboard tab expands into a school picker when it is selected.
 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { ChartColumn, ChartLine, ChevronDown, School } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables'
import {
  DATA_CENTER_VIEWS,
  type DataCenterView,
  canViewDataCenterSubView,
  defaultDataCenterView,
  isDataCenterView,
} from '@/composables/admin/adminDataCenterViews'
import { useAdminAccess } from '@/composables/admin/useAdminAccess'
import { useAdminOrgScope } from '@/composables/admin/useAdminOrgScope'
import { userHasOrgOnlyPanelScope } from '@/composables/admin/useCurrentUserOrganizationId'
import { useAuthStore } from '@/stores/auth'

const VIEW_ICONS = {
  operations: ChartColumn,
  usage: ChartLine,
  school_dashboard: School,
} as const

const SCHOOL_PICKER_POPPER_CLASS = 'admin-data-center-school-picker-popper'

const route = useRoute()
const router = useRouter()
const { t } = useLanguage()
const { can, capabilities } = useAdminAccess()
const authStore = useAuthStore()
const {
  organizations,
  selectedOrgId,
  effectiveOrgName,
  refetchOrganizations,
  syncSelectedOrgFromUser,
} = useAdminOrgScope()

const schoolPickerVisible = ref(false)
const schoolQuery = ref('')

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

const visibleViews = computed(() =>
  DATA_CENTER_VIEWS.filter((view) => canViewDataCenterSubView(view.name, capabilities.value))
)

const canPickSchool = computed(() => {
  if (userHasOrgOnlyPanelScope() || authStore.isSchoolAdmin) {
    return false
  }
  return can('scope.global') || can('scope.bound_orgs')
})

const showSchoolPicker = computed(
  () => canPickSchool.value && dataCenterView.value === 'school_dashboard'
)

const showTabsBar = computed(() => visibleViews.value.length > 1 || showSchoolPicker.value)

const schoolTabLabel = computed(() => {
  const school = effectiveOrgName.value.trim()
  if (dataCenterView.value !== 'school_dashboard' || school.length === 0) {
    return ''
  }
  return t('admin.schoolDashboardWithSchool', { school })
})

const filteredSchools = computed(() => {
  const query = schoolQuery.value.trim().toLowerCase()
  if (query.length === 0) {
    return organizations.value
  }
  return organizations.value.filter((org) => org.name.toLowerCase().includes(query))
})

function onViewChange(name: DataCenterView): void {
  if (name === dataCenterView.value) {
    return
  }
  if (!canViewDataCenterSubView(name, capabilities.value)) {
    return
  }
  void router.replace({ query: { ...route.query, tab: 'data_center', view: name } })
}

function onSchoolSelect(orgId: number): void {
  selectedOrgId.value = orgId
  schoolPickerVisible.value = false
}

watch(schoolPickerVisible, (open) => {
  if (!open) {
    schoolQuery.value = ''
  }
})

watch(dataCenterView, () => {
  schoolPickerVisible.value = false
})

onMounted(() => {
  syncSelectedOrgFromUser()
  void refetchOrganizations().then(() => {
    syncSelectedOrgFromUser()
  })
})
</script>

<template>
  <div
    v-if="showTabsBar"
    class="admin-data-center-view-tabs"
    role="tablist"
  >
    <template
      v-for="view in visibleViews"
      :key="view.name"
    >
      <el-popover
        v-if="view.name === 'school_dashboard' && showSchoolPicker"
        v-model:visible="schoolPickerVisible"
        placement="bottom-start"
        :width="280"
        trigger="click"
        :popper-class="SCHOOL_PICKER_POPPER_CLASS"
      >
        <template #reference>
          <button
            type="button"
            class="admin-data-center-view-tab is-active"
            :class="{ 'is-open': schoolPickerVisible }"
            role="tab"
            aria-selected="true"
            :aria-expanded="schoolPickerVisible"
            :title="schoolTabLabel || undefined"
          >
            <School :size="15" />
            <span class="admin-data-center-view-tab__label">
              <template v-if="schoolTabLabel">{{ schoolTabLabel }}</template><I18nText v-else k="admin.schoolDashboard" />
            </span>
            <ChevronDown :size="14" />
          </button>
        </template>
        <div class="admin-data-center-school-picker">
          <el-input
            v-model="schoolQuery"
            size="small"
            clearable
            :placeholder="t('admin.selectSchool')"
          />
          <div class="admin-data-center-school-picker__list">
            <button
              v-for="org in filteredSchools"
              :key="org.id"
              type="button"
              class="admin-data-center-school-picker__item"
              :class="{ 'is-selected': org.id === selectedOrgId }"
              @click="onSchoolSelect(org.id)"
            >
              {{ org.name }}
            </button>
          </div>
        </div>
      </el-popover>
      <button
        v-else
        type="button"
        class="admin-data-center-view-tab"
        :class="{ 'is-active': view.name === dataCenterView }"
        role="tab"
        :aria-selected="view.name === dataCenterView"
        @click="onViewChange(view.name)"
      >
        <component
          :is="VIEW_ICONS[view.name]"
          :size="15"
        />
        <span
          v-if="view.name === 'school_dashboard' && schoolTabLabel"
          class="admin-data-center-view-tab__label"
        >
          {{ schoolTabLabel }}
        </span>
        <I18nText
          v-else
          :k="view.labelKey"
          primary-only
          dense
        />
      </button>
    </template>
  </div>
</template>

<style scoped>
.admin-data-center-view-tabs {
  display: flex;
  align-items: center;
  gap: 0.35rem;
  min-width: 0;
}

.admin-data-center-view-tab {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  max-width: min(28rem, 52vw);
  padding: 0.38rem 0.72rem;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: #8a9ab5;
  font-size: 0.875rem;
  font-weight: 500;
  line-height: 1.2;
  white-space: nowrap;
  cursor: pointer;
}

.admin-data-center-view-tab__label {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
}

.admin-data-center-view-tab:hover,
.admin-data-center-view-tab.is-active,
.admin-data-center-view-tab.is-open {
  background: #eef4ff;
  color: #1b6be3;
}

.admin-data-center-view-tab:hover :deep(.i18n-label__primary),
.admin-data-center-view-tab.is-active :deep(.i18n-label__primary),
.admin-data-center-view-tab.is-active .admin-data-center-view-tab__label,
.admin-data-center-view-tab:hover .admin-data-center-view-tab__label {
  text-decoration: underline;
  text-underline-offset: 3px;
}

.admin-data-center-school-picker {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
  min-width: 0;
}

.admin-data-center-school-picker__list {
  display: flex;
  flex-direction: column;
  gap: 0.15rem;
  max-height: 16rem;
  overflow-y: auto;
}

.admin-data-center-school-picker__item {
  display: block;
  width: 100%;
  padding: 0.4rem 0.6rem;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: #2c4467;
  font-size: 0.8125rem;
  font-weight: 500;
  line-height: 1.3;
  text-align: left;
  cursor: pointer;
}

.admin-data-center-school-picker__item:hover,
.admin-data-center-school-picker__item.is-selected {
  background: #eaf2fe;
  color: #1b6be3;
}
</style>

<style>
.admin-data-center-school-picker-popper.el-popover.el-popper {
  padding: 0.65rem 0.7rem;
}
</style>
