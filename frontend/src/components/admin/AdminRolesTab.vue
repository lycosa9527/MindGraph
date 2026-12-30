<script setup lang="ts">
/**
 * Admin Roles Tab — four platform roles with members listed per tab.
 */
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { ElTable } from 'element-plus'

import { Loading, UserFilled } from '@element-plus/icons-vue'

import AdminRoleAddMemberDialog from '@/components/admin/AdminRoleAddMemberDialog.vue'
import AdminRoleSchoolBindingDialog from '@/components/admin/AdminRoleSchoolBindingDialog.vue'
import { useLanguage } from '@/composables'
import { ROLE_CONTROL_TABS, isRoleControlTab } from '@/composables/admin/adminRoleControlNav'
import { useAdminAccess } from '@/composables/admin/useAdminAccess'
import { useAdminEventBus } from '@/composables/admin/useAdminEventBus'
import { type RoleMemberRow, useAdminRoleControl } from '@/composables/admin/useAdminRoleControl'
import { useAdminPanelStore } from '@/stores'
import { formatBeijingDateTime } from '@/utils/formatBeijingDateTime'

const route = useRoute()
const router = useRouter()
const { isZh, t } = useLanguage()
const dateTimeLocale = computed(() => (isZh.value ? 'zh-CN' : 'en-US'))
const { canEditTab } = useAdminAccess()
const adminPanel = useAdminPanelStore()
const { on: onAdminEvent } = useAdminEventBus('AdminRolesTab')

const {
  activeTab,
  activeRows,
  activeTabDescKey,
  addGrantingId,
  addModalVisible,
  addSearchHasRun,
  addSearchLoading,
  addSearchQuery,
  addSearchResults,
  grantActiveRole,
  isEnvRow,
  isLoading,
  loadActiveTab,
  openAddModal,
  revokeMember,
  revokingId,
  roleLabel,
  searchUsersToAdd,
  tabLabel,
} = useAdminRoleControl()

function registrationTimeLabel(row: RoleMemberRow): string {
  if (isEnvRow(row)) return '—'
  if (!row.created_at?.trim()) return '—'
  return formatBeijingDateTime(row.created_at, dateTimeLocale.value)
}

const canEdit = computed(() => canEditTab('settings'))
const showSchoolColumn = computed(() => activeTab.value === 'school_admin')
const showBoundSchoolsColumn = computed(() => activeTab.value === 'regional_expert')
const showSuperadminColumns = computed(() => activeTab.value === 'superadmin')
const bindingDialogVisible = ref(false)
const bindingUserId = ref<number | null>(null)
const bindingMemberName = ref('')

function boundSchoolsLabel(row: RoleMemberRow): string {
  if (!('bound_schools' in row) || !row.bound_schools?.length) {
    return t('admin.userSchoolBindingNone')
  }
  return row.bound_schools.map((school) => school.name?.trim() || String(school.id)).join('、')
}

function openSchoolBinding(row: RoleMemberRow): void {
  if (!canEdit.value || !('id' in row) || row.id <= 0) {
    return
  }
  bindingUserId.value = row.id
  bindingMemberName.value = row.name?.trim() || row.phone || String(row.id)
  bindingDialogVisible.value = true
}

async function onSchoolBindingsSaved(): Promise<void> {
  await loadActiveTab()
}

function syncRoleTabToRoute(tab: typeof activeTab.value): void {
  if (route.query.subtab !== 'roles') {
    return
  }
  const current = route.query.role_tab
  if (current === tab) {
    return
  }
  void router.replace({ query: { ...route.query, role_tab: tab } })
}

watch(
  () => route.query.role_tab,
  (roleTab) => {
    if (route.query.subtab !== 'roles' || typeof roleTab !== 'string') {
      return
    }
    if (isRoleControlTab(roleTab) && roleTab !== activeTab.value) {
      activeTab.value = roleTab
    }
  }
)

watch(activeTab, (tab) => {
  syncRoleTabToRoute(tab)
  adminPanel.patchRolesToolbar({ activeRoleTab: tab })
})

watch(canEdit, (value) => {
  adminPanel.patchRolesToolbar({ canEdit: value })
})

watch(isLoading, (value) => {
  adminPanel.patchRolesToolbar({ isRefreshing: value })
})

onAdminEvent('admin:toolbar_action', (payload) => {
  if (payload.tab !== 'settings') {
    return
  }
  if (payload.action === 'roles_refresh') {
    void loadActiveTab()
  } else if (payload.action === 'roles_open_add') {
    openAddModal()
  }
})

onMounted(() => {
  const fromQuery = route.query.role_tab
  if (isRoleControlTab(fromQuery) && fromQuery !== activeTab.value) {
    activeTab.value = fromQuery
  } else {
    void loadActiveTab()
  }

  adminPanel.setRolesToolbar({
    activeRoleTab: activeTab.value,
    canEdit: canEdit.value,
    isRefreshing: isLoading.value,
  })
  syncRoleTabToRoute(activeTab.value)
})

onUnmounted(() => {
  adminPanel.clearRolesToolbar()
})
</script>

<template>
  <div class="admin-roles-tab">
    <el-tabs
      v-model="activeTab"
      class="admin-swiss-tabs"
    >
      <el-tab-pane
        v-for="roleTab in ROLE_CONTROL_TABS"
        :key="roleTab"
        :label="tabLabel(roleTab)"
        :name="roleTab"
      />
    </el-tabs>

    <p class="admin-roles-tab__desc">
      <I18nText :k="activeTabDescKey" />
    </p>

    <div
      v-if="isLoading"
      class="admin-roles-tab__empty"
    >
      <el-icon
        class="is-loading"
        :size="32"
      >
        <Loading />
      </el-icon>
    </div>

    <div
      v-else-if="activeRows.length === 0"
      class="admin-roles-tab__empty"
    >
      <el-icon :size="32"><UserFilled /></el-icon>
      <p class="admin-roles-tab__empty-title"><I18nText k="admin.noRoleMembersFound" /></p>
      <p
        v-if="canEdit"
        class="admin-roles-tab__empty-hint"
      >
        <I18nText k="admin.noRoleMembersEmptyHint" />
      </p>
    </div>

    <ElTable
      v-else
      :data="activeRows"
      class="admin-swiss-table w-full"
      stripe
      size="small"
    >
      <el-table-column
        prop="phone"
        width="140"
      >
        <template #header>
          <I18nText k="admin.phone" />
        </template>
      </el-table-column>
      <el-table-column
        prop="name"
        width="140"
      >
        <template #header>
          <I18nText k="admin.name" />
        </template>
        <template #default="{ row }">
          {{ row.name || row.phone || '—' }}
        </template>
      </el-table-column>
      <el-table-column
        v-if="showSchoolColumn"
        prop="organization_name"
        min-width="160"
      >
        <template #header>
          <I18nText k="admin.schoolName" />
        </template>
        <template #default="{ row }">
          {{ row.organization_name || row.organization_code || '—' }}
        </template>
      </el-table-column>
      <el-table-column
        v-if="showBoundSchoolsColumn"
        min-width="200"
      >
        <template #header>
          <I18nText k="admin.userSchoolBindingLabel" />
        </template>
        <template #default="{ row }">
          <button
            v-if="canEdit"
            type="button"
            class="admin-roles-tab__bound-schools admin-roles-tab__bound-link"
            :title="boundSchoolsLabel(row as RoleMemberRow)"
            @click="openSchoolBinding(row as RoleMemberRow)"
          >
            {{ boundSchoolsLabel(row as RoleMemberRow) }}
          </button>
          <span
            v-else
            class="admin-roles-tab__bound-schools"
            :title="boundSchoolsLabel(row as RoleMemberRow)"
          >
            {{ boundSchoolsLabel(row as RoleMemberRow) }}
          </span>
        </template>
      </el-table-column>
      <el-table-column
        v-if="showSuperadminColumns"
        width="120"
      >
        <template #header>
          <I18nText k="admin.schoolUserColumnRole" />
        </template>
        <template #default="{ row }">
          {{ 'role' in row ? roleLabel(row.role) : '—' }}
        </template>
      </el-table-column>
      <el-table-column
        prop="created_at"
        width="200"
      >
        <template #header>
          <I18nText k="admin.registrationTime" />
        </template>
        <template #default="{ row }">
          {{ registrationTimeLabel(row as RoleMemberRow) }}
        </template>
      </el-table-column>
      <el-table-column
        v-if="showSuperadminColumns"
        prop="source"
        width="120"
      >
        <template #header>
          <I18nText k="admin.source" />
        </template>
        <template #default="{ row }">
          <I18nText
            v-if="isEnvRow(row as RoleMemberRow)"
            k="admin.sourceEnv"
          /><I18nText
            v-else
            k="admin.sourceDatabase"
          />
        </template>
      </el-table-column>
      <el-table-column :width="showBoundSchoolsColumn ? 220 : 140">
        <template #header>
          <I18nText k="admin.actions" />
        </template>
        <template #default="{ row }">
          <el-button
            v-if="canEdit && showBoundSchoolsColumn && !isEnvRow(row as RoleMemberRow)"
            type="primary"
            link
            size="small"
            @click="openSchoolBinding(row as RoleMemberRow)"
          >
            <I18nText k="admin.userSchoolBindingAssign" />
          </el-button>
          <el-button
            v-if="canEdit && !isEnvRow(row as RoleMemberRow)"
            type="danger"
            link
            size="small"
            :loading="revokingId === row.id"
            @click="revokeMember(row as RoleMemberRow)"
          >
            <I18nText k="admin.revokeRole" />
          </el-button>
          <span
            v-else-if="isEnvRow(row as RoleMemberRow)"
            class="admin-roles-tab__env-note"
          >
            <I18nText k="admin.envAdminsNote" />
          </span>
          <span
            v-else
            class="admin-roles-tab__muted"
          >
            —
          </span>
        </template>
      </el-table-column>
    </ElTable>

    <AdminRoleAddMemberDialog
      v-model:visible="addModalVisible"
      v-model:search-query="addSearchQuery"
      :role-tab-label="tabLabel(activeTab)"
      :results="addSearchResults"
      :loading="addSearchLoading"
      :has-run="addSearchHasRun"
      :granting-id="addGrantingId"
      :role-label-for="roleLabel"
      :show-school-in-results="showSchoolColumn"
      @search="searchUsersToAdd"
      @grant="grantActiveRole"
    />

    <AdminRoleSchoolBindingDialog
      v-model:visible="bindingDialogVisible"
      :user-id="bindingUserId"
      :member-name="bindingMemberName"
      @saved="onSchoolBindingsSaved"
    />
  </div>
</template>

<style scoped src="@/styles/admin-swiss-controls.css"></style>
<style scoped src="@/styles/admin-swiss-table.css"></style>
