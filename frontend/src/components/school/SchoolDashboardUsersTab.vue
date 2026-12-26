<script setup lang="ts">
/**
 * School dashboard — org-scoped user list, edit, unlock, delete
 */
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'

import { Search } from '@element-plus/icons-vue'

import AdminSwissPagination from '@/components/admin/AdminSwissPagination.vue'
import AdminUserEditModal from '@/components/admin/AdminUserEditModal.vue'
import AdminUsersTable from '@/components/admin/AdminUsersTable.vue'
import { useLanguage, useNotifications } from '@/composables'
import { useAdminEventBus } from '@/composables/admin/useAdminEventBus'
import { useAdminUsersSchoolFilterRoute } from '@/composables/admin/useAdminUsersSchoolFilterRoute'
import { useAdminSchoolUsers } from '@/composables/queries'
import { useAdminPanelStore, useAuthStore } from '@/stores'

const props = withDefaults(
  defineProps<{
    orgId: number
    registerHeaderToolbar?: boolean
  }>(),
  { registerHeaderToolbar: false }
)

const authStore = useAuthStore()
const adminPanel = useAdminPanelStore()
const { t } = useLanguage()
const notify = useNotifications()
const { on: onAdminEvent } = useAdminEventBus('SchoolDashboardUsersTab')
const { orgFilter, onOrgFilterChange } = useAdminUsersSchoolFilterRoute()
const showSchoolFilterInHeader = computed(
  () => props.registerHeaderToolbar && authStore.isSuperAdmin
)

const pagination = ref({
  page: 1,
  page_size: 20,
  total: 0,
  total_pages: 0,
})
const searchQuery = ref('')
const createdAtSort = ref<'asc' | 'desc' | ''>('')

const schoolUsersParams = computed(() => ({
  page: pagination.value.page,
  page_size: pagination.value.page_size,
  search: searchQuery.value,
  organization_id: props.orgId,
  sort_order: createdAtSort.value || undefined,
}))

const schoolUsersQuery = useAdminSchoolUsers(schoolUsersParams)

const editModalVisible = ref(false)
const editUserId = ref<number | null>(null)

const isLoading = computed(() => schoolUsersQuery.isFetching.value)
const users = computed(
  () => (schoolUsersQuery.data.value?.users ?? []) as Record<string, unknown>[]
)

watch(
  () => schoolUsersQuery.data.value?.pagination,
  (nextPagination) => {
    if (!nextPagination) {
      return
    }
    pagination.value.total = nextPagination.total
    pagination.value.total_pages = nextPagination.total_pages
    pagination.value.page_size = nextPagination.page_size
  }
)

async function loadUsers() {
  try {
    await schoolUsersQuery.refetch()
  } catch {
    notify.errorKey('admin.schoolUsersLoadError')
  }
}

function openEditModal(user: unknown): void {
  const u = user as Record<string, unknown>
  const uid = u.id
  if (typeof uid !== 'number') {
    return
  }
  editUserId.value = uid
  editModalVisible.value = true
}

function doSearch() {
  pagination.value.page = 1
  loadUsers()
}

function onCreatedAtSort(order: 'asc' | 'desc'): void {
  createdAtSort.value = order
  pagination.value.page = 1
}

function goToPreviousUserPage() {
  if (pagination.value.page > 1) {
    pagination.value.page -= 1
  }
}

function goToNextUserPage() {
  if (pagination.value.page < pagination.value.total_pages) {
    pagination.value.page += 1
  }
}

const showPaginationBar = computed(() => !isLoading.value && schoolUsersQuery.data.value != null)

const pageInfo = computed(() => {
  const p = pagination.value
  if (p.total <= 0) {
    return t('admin.listRangeEmpty')
  }
  const start = (p.page - 1) * p.page_size + 1
  const end = Math.min(p.page * p.page_size, p.total)
  return t('admin.listRange', { start, end, total: p.total })
})

function syncUsersToolbarState(): void {
  if (!props.registerHeaderToolbar) {
    return
  }
  adminPanel.setUsersToolbar({
    searchQuery: searchQuery.value,
    orgFilter: orgFilter.value,
    roleFilter: '',
    showSchoolFilter: showSchoolFilterInHeader.value,
    showRoleFilter: false,
    scopedOrgId: props.orgId,
    hasResetFilters: false,
  })
}

watch(searchQuery, (value) => {
  if (props.registerHeaderToolbar) {
    adminPanel.patchUsersToolbar({ searchQuery: value })
  }
})

watch(
  () => adminPanel.usersToolbar?.searchQuery,
  (value) => {
    if (!props.registerHeaderToolbar || value === undefined) {
      return
    }
    if (value !== searchQuery.value) {
      searchQuery.value = value
    }
  }
)

onAdminEvent('admin:toolbar_action', (payload) => {
  if (!props.registerHeaderToolbar || payload.tab !== 'users') {
    return
  }
  if (payload.action === 'users_search') {
    doSearch()
  } else if (payload.action === 'users_org_filter_change') {
    const raw = payload.payload?.value
    const value = raw === '' || typeof raw === 'number' ? raw : orgFilter.value
    onOrgFilterChange(value)
    pagination.value.page = 1
  }
})

onAdminEvent('admin:mutation_completed', ({ domain }) => {
  if (domain === 'school_users' || domain === 'users' || domain === 'all') {
    void loadUsers()
  }
})

onMounted(() => {
  if (props.registerHeaderToolbar) {
    syncUsersToolbarState()
  }
  loadUsers()
})

onBeforeUnmount(() => {
  if (props.registerHeaderToolbar) {
    adminPanel.clearUsersToolbar()
  }
})

watch(
  () => props.orgId,
  () => {
    pagination.value.page = 1
    loadUsers()
    if (props.registerHeaderToolbar) {
      adminPanel.patchUsersToolbar({ scopedOrgId: props.orgId })
    }
  }
)
</script>

<template>
  <div class="school-dashboard-users-tab">
    <el-card
      shadow="never"
      class="admin-users-card"
    >
      <template
        v-if="!registerHeaderToolbar"
        #header
      >
        <div class="flex items-center justify-between flex-wrap gap-4">
          <span class="font-medium"><I18nText k="admin.schoolUsersTitle" /></span>
          <div class="admin-swiss-toolbar">
            <el-input
              v-model="searchQuery"
              :placeholder="t('admin.search')"
              clearable
              size="small"
              class="admin-swiss-input"
              @keyup.enter="doSearch"
            >
              <template #prefix>
                <el-icon><Search /></el-icon>
              </template>
            </el-input>
            <el-button
              size="small"
              class="admin-swiss-btn"
              @click="doSearch"
            >
              <I18nText k="admin.search" />
            </el-button>
          </div>
        </div>
      </template>

      <AdminUsersTable
        :users="users"
        :is-loading="isLoading"
        :show-school-column="false"
        :link-name-and-tokens="false"
        :created-at-sort="createdAtSort"
        @edit="openEditModal"
        @sort-created-at="onCreatedAtSort"
      />

      <template
        v-if="showPaginationBar"
        #footer
      >
        <AdminSwissPagination
          :page-info="pageInfo"
          :page="pagination.page"
          :total-pages="pagination.total_pages"
          @previous="goToPreviousUserPage"
          @next="goToNextUserPage"
        />
      </template>
    </el-card>

    <AdminUserEditModal
      v-model:visible="editModalVisible"
      :user-id="editUserId"
      mode="school"
      :school-org-id="props.orgId"
      @saved="loadUsers"
      @deleted="loadUsers"
    />
  </div>
</template>

<style scoped src="@/styles/admin-swiss-controls.css"></style>
