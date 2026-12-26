<script setup lang="ts">
import { computed, onMounted, watch } from 'vue'

import { storeToRefs } from 'pinia'

import { Search } from '@element-plus/icons-vue'

import { useLanguage } from '@/composables'
import { useAdminEventBus } from '@/composables/admin/useAdminEventBus'
import { useAdminOrganizations } from '@/composables/queries'
import { useAdminPanelStore } from '@/stores'
import { userRoleLabel, userRoleLabelKey, userRoleSelectTiers } from '@/utils/userRoleDisplay'

const { t } = useLanguage()
const adminPanel = useAdminPanelStore()
const { usersToolbar } = storeToRefs(adminPanel)
const { emit: emitAdminEvent } = useAdminEventBus('AdminUsersHeaderToolbar')
const orgsQuery = useAdminOrganizations()
const organizations = computed(() => orgsQuery.data.value ?? [])
const roleSelectTiers = computed(() => userRoleSelectTiers())

const searchQuery = computed({
  get: () => usersToolbar.value?.searchQuery ?? '',
  set: (value: string) => {
    adminPanel.patchUsersToolbar({ searchQuery: value })
  },
})

const orgFilter = computed({
  get: () => usersToolbar.value?.orgFilter ?? '',
  set: (value: number | '') => {
    adminPanel.patchUsersToolbar({ orgFilter: value })
  },
})

const roleFilter = computed({
  get: () => usersToolbar.value?.roleFilter ?? '',
  set: (value: string) => {
    adminPanel.patchUsersToolbar({ roleFilter: value || '' })
  },
})

const showSchoolFilter = computed(() => usersToolbar.value?.showSchoolFilter === true)
const showRoleFilter = computed(() => usersToolbar.value?.showRoleFilter === true)

const SCHOOL_SELECT_POPPER_CLASS = 'admin-users-school-select-popper'
const ROLE_SELECT_POPPER_CLASS = 'admin-swiss-role-select-popper'

onMounted(() => {
  if (showSchoolFilter.value) {
    void orgsQuery.refetch()
  }
})

watch(showSchoolFilter, (enabled) => {
  if (enabled) {
    void orgsQuery.refetch()
  }
})

function onSearch(): void {
  emitAdminEvent('admin:toolbar_action', { action: 'users_search', tab: 'users' })
}

function onReset(): void {
  emitAdminEvent('admin:toolbar_action', { action: 'users_reset_filters', tab: 'users' })
}

function onOrgFilterChange(value: number | ''): void {
  emitAdminEvent('admin:toolbar_action', {
    action: 'users_org_filter_change',
    tab: 'users',
    payload: { value },
  })
}

function onRoleFilterChange(value: string): void {
  emitAdminEvent('admin:toolbar_action', {
    action: 'users_role_filter_change',
    tab: 'users',
    payload: { value: value || '' },
  })
}
</script>

<template>
  <div
    v-if="usersToolbar"
    class="admin-users-filter-bar"
  >
    <label class="admin-users-filter-field admin-users-filter-field--keyword">
      <span class="admin-users-filter-label"><I18nText k="admin.usersFilterKeyword" /></span>
      <el-input
        v-model="searchQuery"
        :placeholder="t('admin.usersFilterKeywordPlaceholder')"
        clearable
        class="admin-swiss-input"
        @keyup.enter="onSearch"
      >
        <template #suffix>
          <el-icon><Search /></el-icon>
        </template>
      </el-input>
    </label>
    <label
      v-if="showSchoolFilter"
      class="admin-users-filter-field admin-users-filter-field--school"
    >
      <span class="admin-users-filter-label"><I18nText k="admin.usersFilterSchool" /></span>
      <el-select
        v-model="orgFilter"
        filterable
        :placeholder="t('admin.allSchools')"
        class="admin-swiss-select admin-swiss-select--school"
        :fit-input-width="false"
        :popper-class="SCHOOL_SELECT_POPPER_CLASS"
        @change="onOrgFilterChange"
      >
        <el-option
          value=""
          :label="t('admin.allSchools')"
          ><span class="admin-swiss-school-option__label"><I18nText k="admin.allSchools" /></span>
        </el-option>
        <el-option
          v-for="org in organizations"
          :key="org.id"
          :label="org.name"
          :value="org.id"
        >
          <span class="admin-swiss-school-option__label">{{ org.name }}</span>
        </el-option>
      </el-select>
    </label>
    <label
      v-if="showRoleFilter"
      class="admin-users-filter-field"
    >
      <span class="admin-users-filter-label"><I18nText k="admin.usersFilterRole" /></span>
      <el-select
        v-model="roleFilter"
        filterable
        :placeholder="t('admin.usersAllRoles')"
        class="admin-swiss-select admin-swiss-select--role"
        :popper-class="ROLE_SELECT_POPPER_CLASS"
        @change="onRoleFilterChange"
      >
        <el-option
          value=""
          :label="t('admin.usersAllRoles')"
        >
          <I18nText k="admin.usersAllRoles" />
        </el-option>
        <el-option-group
          v-for="tier in roleSelectTiers"
          :key="tier.tierLabelKey"
          :label="t(tier.tierLabelKey)"
        >
          <el-option
            v-for="role in tier.roles"
            :key="role"
            :label="userRoleLabel(t, role)"
            :value="role"
          >
            <I18nText
              v-if="userRoleLabelKey(role)"
              :k="userRoleLabelKey(role) ?? ''"
            />
          </el-option>
        </el-option-group>
      </el-select>
    </label>
    <div class="admin-users-filter-actions">
      <el-button
        class="admin-swiss-btn admin-swiss-btn--primary"
        @click="onSearch"
      >
        <I18nText k="admin.usersQuery" />
      </el-button>
      <el-button
        v-if="usersToolbar?.hasResetFilters"
        class="admin-swiss-btn admin-swiss-btn--ghost"
        @click="onReset"
      >
        <I18nText k="admin.reset" />
      </el-button>
    </div>
  </div>
</template>

<style scoped src="@/styles/admin-swiss-controls.css"></style>
