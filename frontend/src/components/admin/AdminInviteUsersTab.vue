<script setup lang="ts">
/**
 * Invite users tab — organization table with invitation codes.
 */
import { computed, ref } from 'vue'

import { DocumentCopy, Loading } from '@element-plus/icons-vue'

import mindmateAvatarMd from '@/assets/mindmate-avatar-md.png'
import { schoolInviteSiteUrl, useLanguage, useNotifications, usePublicSiteUrl } from '@/composables'
import { useAdminAccess } from '@/composables/admin/useAdminAccess'
import { useAdminEventBus } from '@/composables/admin/useAdminEventBus'
import {
  resolveSchoolMindmateAgentName,
  resolveSchoolMindmateAvatarUrl,
} from '@/composables/mindmate/useMindMateBranding'
import { useAdminOrganizationInvites } from '@/composables/queries'
import '@/styles/admin-schools-swiss.css'
import {
  buildPrivatizedColumnFilters,
  filterOrgByPrivatized,
  isOrgPrivatized,
} from '@/utils/orgPrivatization'

import AdminSchoolCreateDialog from './AdminSchoolCreateDialog.vue'
import AdminSchoolShareDialog from './AdminSchoolShareDialog.vue'

const { t } = useLanguage()
const notify = useNotifications()
const { publicSiteUrl } = usePublicSiteUrl()
const { can, canEditTab } = useAdminAccess()
const { on: onAdminEvent } = useAdminEventBus('AdminInviteUsersTab')

const showOrgInvites = computed(
  () => can('scope.org') || can('scope.global') || can('scope.invited_orgs')
)

const invitesQuery = useAdminOrganizationInvites({
  enabled: showOrgInvites,
})

const isLoading = computed(() => invitesQuery.isFetching.value)
const organizations = computed(() => {
  const data = invitesQuery.data.value
  return Array.isArray(data) ? (data as unknown as Record<string, unknown>[]) : []
})
const createModalVisible = ref(false)
const shareModalVisible = ref(false)
const shareInvitationCode = ref('')
const shareOrganizationName = ref('')

const canEditInvites = computed(() => canEditTab('invites'))

const orgTableEmptyText = computed(() => {
  if (can('scope.invited_orgs')) {
    return t('admin.inviteOrgsEmpty')
  }
  return t('admin.noData')
})

function agentDisplayName(row: Record<string, unknown>): string {
  const customName = resolveSchoolMindmateAgentName(
    row.mindmate_agent_name as string | null | undefined
  )
  return customName ?? (t('sidebar.mindMate') as string)
}

function agentAvatarSrc(row: Record<string, unknown>): string {
  return (
    resolveSchoolMindmateAvatarUrl(row.mindmate_agent_avatar_url as string | null | undefined) ??
    mindmateAvatarMd
  )
}

function onAgentAvatarError(event: Event) {
  const img = event.target as HTMLImageElement | null
  if (img && img.src !== mindmateAvatarMd) {
    img.src = mindmateAvatarMd
  }
}

const privatizedColumnFilters = computed(() =>
  buildPrivatizedColumnFilters(
    t('admin.orgPrivateDifyYes') as string,
    t('admin.orgPrivateDifyNo') as string
  )
)

function formatNumber(num: number): string {
  if (num >= 1000000) return (num / 1000000).toFixed(1) + 'M'
  if (num >= 1000) return (num / 1000).toFixed(1) + 'K'
  return num.toLocaleString()
}

function invitationCodeFor(row: Record<string, unknown>): string {
  return String(row.invitation_code ?? '').trim()
}

async function loadOrganizations(): Promise<void> {
  try {
    await invitesQuery.refetch()
  } catch {
    notify.errorKey('admin.schoolsLoadError')
  }
}

async function copyInvite(row: Record<string, unknown>): Promise<void> {
  const code = invitationCodeFor(row)
  if (!code) {
    return
  }
  const orgName = String(row.name ?? '').trim() || (t('admin.organizationName') as string)
  const text = t('admin.schoolInviteCopyPayload', {
    orgName,
    siteUrl: schoolInviteSiteUrl(
      typeof row.public_hostname === 'string' ? row.public_hostname : '',
      publicSiteUrl.value
    ),
    code,
  })
  try {
    await navigator.clipboard.writeText(text)
    notify.successKey('notification.copied')
  } catch {
    notify.errorKey('notification.copyFailed')
  }
}

function openCreateModal(): void {
  createModalVisible.value = true
}

function openShareModalWithCode(code: string, orgName = ''): void {
  shareInvitationCode.value = code
  shareOrganizationName.value = orgName
  shareModalVisible.value = true
}

function onSchoolCreated(payload: { invitation_code?: string; name?: string }): void {
  void loadOrganizations()
  if (payload.invitation_code) {
    openShareModalWithCode(payload.invitation_code, payload.name ?? '')
  }
}

onAdminEvent('admin:toolbar_action', (payload) => {
  if (payload.action === 'open_create_school' && payload.tab === 'invites') {
    openCreateModal()
  }
})

onAdminEvent('admin:refresh_requested', ({ domain }) => {
  if (domain === 'invites' || domain === 'all') {
    void loadOrganizations()
  }
})
</script>

<template>
  <div class="admin-schools-tab admin-invite-users-tab">
    <template v-if="showOrgInvites">
      <el-card
        shadow="never"
        class="admin-schools-card"
      >
        <div
          v-if="isLoading"
          class="flex justify-center py-12"
        >
          <el-icon
            class="is-loading"
            :size="32"
          >
            <Loading />
          </el-icon>
        </div>

        <el-table
          v-else
          :data="organizations"
          row-key="id"
          class="admin-schools-table w-full"
          :empty-text="orgTableEmptyText"
          stripe
          size="small"
        >
          <el-table-column
            prop="name"
            min-width="120"
            show-overflow-tooltip
            class-name="admin-schools-col-text"
          >
            <template #header>
              <I18nText k="admin.organizationName" />
            </template>
          </el-table-column>
          <el-table-column
            column-key="is_privatized"
            min-width="96"
            align="center"
            :filters="privatizedColumnFilters"
            :filter-method="filterOrgByPrivatized"
            filter-placement="bottom-end"
          >
            <template #header>
              <I18nText k="admin.orgPrivateDify" />
            </template>
            <template #default="{ row }">
              <span
                class="admin-schools-private"
                :class="
                  isOrgPrivatized(row) ? 'admin-schools-private--yes' : 'admin-schools-private--no'
                "
              >
                <I18nText
                  v-if="isOrgPrivatized(row)"
                  k="admin.orgPrivateDifyYes"
                /><I18nText
                  v-else
                  k="admin.orgPrivateDifyNo"
                />
              </span>
            </template>
          </el-table-column>
          <el-table-column
            min-width="112"
            show-overflow-tooltip
            class-name="admin-schools-col-text"
          >
            <template #header>
              <I18nText k="admin.schoolMindmateAgentName" />
            </template>
            <template #default="{ row }">
              <span class="text-stone-700">{{ agentDisplayName(row) }}</span>
            </template>
          </el-table-column>
          <el-table-column
            min-width="64"
            align="center"
          >
            <template #header>
              <I18nText k="admin.orgAgentAvatar" />
            </template>
            <template #default="{ row }">
              <img
                :src="agentAvatarSrc(row)"
                :alt="agentDisplayName(row)"
                class="admin-schools-agent-avatar"
                width="32"
                height="32"
                @error="onAgentAvatarError"
              />
            </template>
          </el-table-column>
          <el-table-column
            min-width="96"
            align="right"
          >
            <template #header>
              <I18nText k="admin.tokensUsed" />
            </template>
            <template #default="{ row }">
              <span class="tabular-nums text-stone-700">
                {{
                  formatNumber((row.token_stats as { total_tokens?: number })?.total_tokens ?? 0)
                }}
              </span>
            </template>
          </el-table-column>
          <el-table-column
            min-width="80"
            align="center"
          >
            <template #header>
              <I18nText k="admin.status" />
            </template>
            <template #default="{ row }">
              <span
                class="admin-schools-status"
                :class="row.is_active ? 'admin-schools-status--on' : 'admin-schools-status--off'"
              >
                <I18nText
                  v-if="row.is_active"
                  k="admin.enabled"
                /><I18nText
                  v-else
                  k="admin.disabled"
                />
              </span>
            </template>
          </el-table-column>
          <el-table-column
            prop="user_count"
            min-width="72"
            align="right"
          >
            <template #header>
              <I18nText k="admin.usersCount" />
            </template>
            <template #default="{ row }">
              <span class="tabular-nums text-stone-700">{{ row.user_count ?? 0 }}</span>
            </template>
          </el-table-column>
          <el-table-column
            prop="manager_count"
            min-width="80"
            align="right"
          >
            <template #header>
              <I18nText k="admin.managerCount" />
            </template>
            <template #default="{ row }">
              <span class="tabular-nums text-stone-700">{{ row.manager_count ?? 0 }}</span>
            </template>
          </el-table-column>
          <el-table-column
            min-width="140"
            fixed="right"
          >
            <template #header>
              <I18nText k="admin.invitationCode" />
            </template>
            <template #default="{ row }">
              <div class="flex items-center gap-2 min-w-0">
                <span class="font-mono text-sm text-stone-800 truncate">
                  {{ invitationCodeFor(row) || '—' }}
                </span>
                <el-button
                  v-if="canEditInvites && invitationCodeFor(row)"
                  type="primary"
                  link
                  size="small"
                  :title="t('admin.copyShareMessage')"
                  @click="copyInvite(row)"
                >
                  <el-icon><DocumentCopy /></el-icon>
                </el-button>
              </div>
            </template>
          </el-table-column>
        </el-table>
      </el-card>
    </template>

    <AdminSchoolCreateDialog
      v-model="createModalVisible"
      @created="onSchoolCreated"
    />

    <AdminSchoolShareDialog
      v-model="shareModalVisible"
      :invitation-code="shareInvitationCode"
      :organization-name="shareOrganizationName"
    />
  </div>
</template>
