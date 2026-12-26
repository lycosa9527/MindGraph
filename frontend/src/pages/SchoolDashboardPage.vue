<script setup lang="ts">
/**
 * School Dashboard - Org-scoped dashboard for managers (principals)
 * Admins can use dropdown to preview any school's dashboard
 */
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'

import {
  Connection,
  DocumentCopy,
  FolderOpened,
  Key,
  Loading,
  Plus,
  RefreshRight,
  Stamp,
  User,
} from '@element-plus/icons-vue'

import AdminOrgTokenTrendDialog from '@/components/admin/AdminOrgTokenTrendDialog.vue'
import AdminTokenUsageByServicePanel from '@/components/admin/AdminTokenUsageByServicePanel.vue'
import AdminTrendChartModal from '@/components/admin/AdminTrendChartModal.vue'
import AdminSwissKpiCard from '@/components/admin/swiss/AdminSwissKpiCard.vue'
import SchoolAddMemberDialog from '@/components/school/SchoolAddMemberDialog.vue'
import SchoolDashboardActivityTab from '@/components/school/SchoolDashboardActivityTab.vue'
import SchoolDashboardFeatureUsageTab from '@/components/school/SchoolDashboardFeatureUsageTab.vue'
import SchoolDashboardOrgPicker from '@/components/school/SchoolDashboardOrgPicker.vue'
import SchoolDashboardQuotaCard from '@/components/school/SchoolDashboardQuotaCard.vue'
import SchoolDashboardSeminarsTab from '@/components/school/SchoolDashboardSeminarsTab.vue'
import SchoolDashboardUsersTab from '@/components/school/SchoolDashboardUsersTab.vue'
import {
  schoolInviteSiteUrl,
  swissGlassConfirm,
  useLanguage,
  useNotifications,
  usePublicSiteUrl,
} from '@/composables'
import { useAdminAccess } from '@/composables/admin/useAdminAccess'
import { useAdminEventBus } from '@/composables/admin/useAdminEventBus'
import { useAdminOrgScope } from '@/composables/admin/useAdminOrgScope'
import type { TokenTrendPeriod, TokenTrendService } from '@/composables/admin/useOrgTokenTrendModal'
import { useSchoolDashboardStats } from '@/composables/admin/useSchoolDashboardStats'
import { useRotateSchoolInvitationCode } from '@/composables/queries'
import { useSchoolDashboardQuotas } from '@/composables/school/useSchoolDashboardQuotas'
import { isManagerAssignmentUnavailable, isUnlimitedMemberLimit } from '@/constants/schoolTier'
import { useAdminPanelStore, useAuthStore } from '@/stores'
import { copySchoolInvitationPayload } from '@/utils/admin/copySchoolInvitationCode'

const { t } = useLanguage()
const notify = useNotifications()
const { publicSiteUrl } = usePublicSiteUrl()

const props = withDefaults(
  defineProps<{
    embedded?: boolean
  }>(),
  { embedded: false }
)

const authStore = useAuthStore()
const adminPanel = useAdminPanelStore()
const { loadCapabilities, can, isReadOnly } = useAdminAccess()
const {
  effectiveOrgId,
  refetchOrganizations,
  syncSelectedOrgFromUser,
  showPicker,
  effectiveOrgName,
} = useAdminOrgScope()
const { on: onAdminEvent, emit: emitAdminEvent } = useAdminEventBus('SchoolDashboardPage')

const orgTrendDialogRef = ref<InstanceType<typeof AdminOrgTokenTrendDialog> | null>(null)

const userTrendModalVisible = ref(false)
const userTrendUserId = ref<number>()
const userTrendUserName = ref<string>()

const effectiveOrgIdRef = computed(() => effectiveOrgId.value)
const { isLoading, stats, topUsers, loadStats } = useSchoolDashboardStats(effectiveOrgIdRef)

const addMemberVisible = ref(false)

const showAddMemberButton = computed(
  () =>
    effectiveOrgId.value != null &&
    !isReadOnly.value &&
    (can('tab.users.edit') ||
      (can('scope.org') && (can('tab.school_dashboard.view') || can('tab.data_center.view'))))
)

function onMemberCreated(): void {
  void loadStats()
  emitAdminEvent('admin:mutation_completed', { domain: 'school_users' })
}

const addMemberSchoolName = computed(() =>
  (
    stats.value.organization?.name ||
    effectiveOrgName.value ||
    authStore.user?.schoolName ||
    ''
  ).trim()
)
const {
  storageUsedGb,
  storageLimitGb,
  storageUsedLabel,
  storageLimitLabel,
  storageRemainingLabel,
  memberRemaining,
  managerRemaining,
} = useSchoolDashboardQuotas(computed(() => stats.value.quotas))

const canViewActivityTab = computed(() => can('tab.school_dashboard.activity.view'))
const canViewFeatureUsageTab = computed(() => can('tab.school_dashboard.feature_usage.view'))
const canViewSeminarsTab = computed(() => can('tab.school_dashboard.seminars.view'))
const canCloseSeminars = computed(() => canViewSeminarsTab.value && !isReadOnly.value)
const activeTab = ref<'overview' | 'tokens' | 'users' | 'activity' | 'feature_usage' | 'seminars'>(
  'overview'
)

function openOrgTrend(period: TokenTrendPeriod = 'week', service: TokenTrendService = null): void {
  const orgId = effectiveOrgId.value
  if (orgId == null) {
    return
  }
  orgTrendDialogRef.value?.openTrend({
    orgId,
    orgName: stats.value.organization?.name ?? effectiveOrgName.value ?? '',
    period,
    service,
    useSchoolStatsEndpoint: true,
  })
}

function openUserTrend(userName: string, userId: number): void {
  userTrendUserId.value = userId
  userTrendUserName.value = userName
  userTrendModalVisible.value = true
}

function formatNumber(num: number): string {
  if (num >= 1000000) return (num / 1000000).toFixed(1) + 'M'
  if (num >= 1000) return (num / 1000).toFixed(1) + 'K'
  return num.toLocaleString()
}

const invitationCodeDisplay = computed(
  () => (stats.value.organization?.invitation_code || '').trim() || '—'
)

const canRotateInvitationCode = computed(
  () => effectiveOrgId.value != null && !isReadOnly.value && can('tab.users.edit')
)
const rotateInvitation = useRotateSchoolInvitationCode()
const rotatingInvitationCode = computed(() => rotateInvitation.isPending.value)

async function rotateInvitationCode(event: MouseEvent): Promise<void> {
  event.stopPropagation()
  const orgId = effectiveOrgId.value
  if (orgId == null || rotateInvitation.isPending.value) {
    return
  }
  try {
    await swissGlassConfirm(
      t('admin.refreshInvitationCodeConfirm'),
      t('admin.rotateInvitationCode'),
      {
        confirmButtonText: t('common.confirm'),
        cancelButtonText: t('common.cancel'),
        type: 'warning',
      }
    )
  } catch {
    return
  }
  try {
    await rotateInvitation.mutateAsync(orgId)
    notify.successKey('admin.rotateInvitationCodeSuccess')
  } catch {
    notify.errorKey('admin.trendChartErrors.refreshInvitationCodeFailed')
  }
}

async function copyInvitationCode(event: MouseEvent) {
  event.stopPropagation()
  const text = t('admin.schoolInviteCopyPayload', {
    siteUrl: schoolInviteSiteUrl(stats.value.organization?.public_hostname, publicSiteUrl.value),
    code: (stats.value.organization?.invitation_code || '').trim(),
  })
  await copySchoolInvitationPayload(
    text,
    () => notify.successKey('notification.copied'),
    () => notify.errorKey('notification.copyFailed')
  )
}

onAdminEvent('admin:toolbar_action', (payload) => {
  if (payload.action === 'open_add_school_member' && props.embedded && showAddMemberButton.value) {
    addMemberVisible.value = true
  }
})

onAdminEvent('admin:mutation_completed', ({ domain, entityId }) => {
  if (domain !== 'organizations' || entityId == null || effectiveOrgId.value == null) {
    return
  }
  if (effectiveOrgId.value === Number(entityId)) {
    void loadStats()
  }
})

watch(
  activeTab,
  (tab) => {
    adminPanel.setSchoolDashboardTab(tab)
  },
  { immediate: true }
)

watch(canViewActivityTab, (allowed) => {
  if (!allowed && activeTab.value === 'activity') {
    activeTab.value = 'overview'
  }
})

watch(canViewFeatureUsageTab, (allowed) => {
  if (!allowed && activeTab.value === 'feature_usage') {
    activeTab.value = 'overview'
  }
})

watch(canViewSeminarsTab, (allowed) => {
  if (!allowed && activeTab.value === 'seminars') {
    activeTab.value = 'overview'
  }
})

watch(
  () => [authStore.adminCapabilitiesLoaded, authStore.user?.schoolId] as const,
  () => {
    syncSelectedOrgFromUser()
  }
)

onMounted(async () => {
  await loadCapabilities()
  syncSelectedOrgFromUser()
  await refetchOrganizations()
  syncSelectedOrgFromUser()
})

onBeforeUnmount(() => {
  adminPanel.setSchoolDashboardTab(null)
})
</script>

<template>
  <div
    class="school-dashboard flex flex-col min-h-0 min-w-0"
    :class="
      embedded
        ? 'school-dashboard--embedded'
        : 'school-dashboard--standalone flex-1 bg-stone-50 overflow-hidden'
    "
  >
    <div
      v-if="!embedded"
      class="school-header h-16 px-4 flex items-center justify-between gap-3 bg-white shadow-[0_2px_8px_rgba(38,89,178,0.08)] shrink-0"
    >
      <h1 class="text-sm font-semibold text-[#1e3358] truncate min-w-0">
        <I18nText k="admin.schoolDashboard" />
      </h1>
      <div class="flex items-center gap-2 shrink-0">
        <el-button
          v-if="showAddMemberButton"
          type="primary"
          round
          class="school-add-member-btn admin-swiss-btn"
          @click="addMemberVisible = true"
        >
          <el-icon class="el-icon--left"><Plus /></el-icon>
          <I18nText k="admin.schoolAddMemberButton" />
        </el-button>
        <SchoolDashboardOrgPicker
          v-if="showPicker"
          compact
        />
      </div>
    </div>

    <div
      class="school-body min-w-0"
      :class="
        embedded ? 'school-body--embedded' : 'school-body--standalone flex-1 overflow-y-auto p-6'
      "
    >
      <div
        v-if="effectiveOrgId == null && !isLoading"
        class="text-center py-20 text-[#7a8ca6]"
      >
        <p><I18nText k="admin.schoolDashboardNoOrg" /></p>
      </div>

      <template v-else-if="effectiveOrgId != null">
        <el-tabs
          v-model="activeTab"
          class="school-tabs admin-swiss-tabs"
        >
          <el-tab-pane name="overview">
            <template #label>
              <I18nText k="admin.dashboard" />
            </template>
          </el-tab-pane>
          <el-tab-pane name="tokens">
            <template #label>
              <I18nText k="admin.tokens" />
            </template>
          </el-tab-pane>
          <el-tab-pane name="users">
            <template #label>
              <I18nText k="admin.schoolUsersTab" />
            </template>
          </el-tab-pane>
          <el-tab-pane
            v-if="canViewActivityTab"
            name="activity"
          >
            <template #label>
              <I18nText k="admin.schoolActivity.tab" />
            </template>
          </el-tab-pane>
          <el-tab-pane
            v-if="canViewFeatureUsageTab"
            name="feature_usage"
          >
            <template #label>
              <I18nText k="admin.schoolFeatureUsage.tab" />
            </template>
          </el-tab-pane>
          <el-tab-pane
            v-if="canViewSeminarsTab"
            name="seminars"
          >
            <template #label>
              <I18nText k="admin.schoolSeminars.tab" />
            </template>
          </el-tab-pane>
        </el-tabs>

        <div
          v-if="activeTab === 'overview' && isLoading"
          class="flex justify-center py-20"
        >
          <el-icon
            class="is-loading"
            :size="32"
          >
            <Loading />
          </el-icon>
        </div>

        <template v-else-if="activeTab === 'overview'">
          <div
            class="grid grid-cols-1 md:grid-cols-3 gap-6"
            :class="embedded ? 'pt-0' : 'pt-4'"
          >
            <SchoolDashboardQuotaCard
              :title="t('admin.memberSeats')"
              :used="stats.quotas.memberCount"
              :limit="stats.quotas.memberLimit"
              :limit-display-override="
                isUnlimitedMemberLimit(stats.quotas.memberLimit) ? t('admin.unlimited') : ''
              "
              :remaining-label="
                memberRemaining === null
                  ? t('admin.unlimitedMembers')
                  : t('admin.seatsRemaining', { count: memberRemaining.toLocaleString() })
              "
              :icon="User"
              accent="blue"
            />
            <SchoolDashboardQuotaCard
              :title="t('admin.managerSeats')"
              :used="stats.quotas.managerCount"
              :limit="stats.quotas.managerLimit"
              :limit-display-override="
                isManagerAssignmentUnavailable(stats.quotas.managerLimit)
                  ? t('admin.noSchoolManagersShort')
                  : ''
              "
              :remaining-label="
                managerRemaining === null
                  ? t('admin.schoolManagerNotAvailableTrial')
                  : t('admin.seatsRemaining', { count: managerRemaining.toLocaleString() })
              "
              :icon="Stamp"
              accent="purple"
            />
            <SchoolDashboardQuotaCard
              :title="t('admin.resourceSpace')"
              :used="storageUsedGb"
              :limit="storageLimitGb"
              :used-display-override="storageUsedLabel"
              :limit-display-override="storageLimitLabel"
              :remaining-label="
                t('admin.storageRemaining', {
                  amount: storageRemainingLabel,
                })
              "
              :icon="FolderOpened"
              accent="orange"
            />
          </div>

          <div class="grid grid-cols-1 md:grid-cols-2 gap-6 mt-6">
            <AdminSwissKpiCard
              :value="formatNumber(stats.totalTokens)"
              :icon="Connection"
              theme="storage"
              clickable
              @click="openOrgTrend('week')"
            >
              <template #title>
                <span class="swiss-stat-card__title-compound">
                  <I18nText k="admin.tokens" />
                  <span class="swiss-stat-card__title-period">
                    <I18nText k="admin.pastWeek" />
                  </span>
                </span>
              </template>
            </AdminSwissKpiCard>
            <AdminSwissKpiCard
              title-key="admin.invitationCode"
              :value="invitationCodeDisplay"
              :icon="Key"
              theme="managers"
            >
              <template #footer>
                <div class="flex flex-wrap items-center gap-2">
                  <el-button
                    type="primary"
                    size="small"
                    round
                    class="!rounded-full"
                    :disabled="!(stats.organization?.invitation_code || '').trim()"
                    @click="copyInvitationCode"
                  >
                    <el-icon class="el-icon--left">
                      <DocumentCopy />
                    </el-icon>
                    <I18nText k="admin.copyShareMessage" />
                  </el-button>
                  <el-button
                    v-if="canRotateInvitationCode"
                    size="small"
                    round
                    class="!rounded-full"
                    :loading="rotatingInvitationCode"
                    @click="rotateInvitationCode"
                  >
                    <el-icon class="el-icon--left">
                      <RefreshRight />
                    </el-icon>
                    <I18nText k="admin.rotateInvitationCode" />
                  </el-button>
                </div>
              </template>
            </AdminSwissKpiCard>
          </div>

          <el-card
            v-if="topUsers.length > 0"
            shadow="hover"
            class="mt-6"
          >
            <template #header>
              <div class="flex flex-wrap items-start justify-between gap-2 w-full">
                <span class="font-medium"><I18nText k="admin.topUsersByTokens" /></span>
                <el-button
                  text
                  size="small"
                  @click="loadStats"
                >
                  <I18nText k="common.refresh" />
                </el-button>
              </div>
              <p class="text-sm text-[#7a8ca6] dark:text-gray-400 mt-2 mb-0">
                <I18nText k="admin.rankingBeijingTodayHint" />
              </p>
            </template>
            <el-table
              :data="topUsers"
              stripe
              size="small"
            >
              <el-table-column prop="name">
                <template #header>
                  <I18nText k="admin.name" />
                </template>
                <template #default="{ row }">
                  <span
                    class="cursor-pointer hover:text-primary-500 hover:underline"
                    @click="openUserTrend(row.name, row.id)"
                  >
                    {{ row.name }}
                  </span>
                </template>
              </el-table-column>
              <el-table-column
                prop="phone"
                width="140"
              >
                <template #header>
                  <I18nText k="admin.phone" />
                </template>
              </el-table-column>
              <el-table-column
                prop="total_tokens"
                width="120"
              >
                <template #header>
                  <I18nText k="admin.tokensUsed" />
                </template>
                <template #default="{ row }">
                  <span
                    class="cursor-pointer hover:text-primary-500"
                    @click="openUserTrend(row.name, row.id)"
                  >
                    {{ formatNumber(row.total_tokens) }}
                  </span>
                </template>
              </el-table-column>
            </el-table>
          </el-card>
        </template>

        <!-- Token Usage Tab -->
        <template v-else-if="activeTab === 'tokens'">
          <div class="mt-4 mb-6">
            <h2 class="text-lg font-semibold text-[#1e3358] dark:text-white mb-2">
              <I18nText k="admin.tokenUsageByService" /> - {{ stats.organization?.name }}
            </h2>
            <p class="text-sm text-[#7a8ca6]">
              <I18nText k="admin.tokenUsageCompare" />
            </p>
          </div>
          <AdminTokenUsageByServicePanel
            v-if="effectiveOrgId != null"
            :organization-id="effectiveOrgId"
            use-school-stats-endpoint
            show-overall-summary
            clickable
            @service-click="openOrgTrend('week', $event)"
            @overall-click="openOrgTrend('week')"
            @period-click="(service, period) => openOrgTrend(period, service)"
          />
        </template>

        <template v-else-if="activeTab === 'users'">
          <SchoolDashboardUsersTab
            v-if="effectiveOrgId != null"
            :org-id="effectiveOrgId"
          />
        </template>

        <template v-else-if="activeTab === 'activity' && canViewActivityTab">
          <SchoolDashboardActivityTab
            v-if="effectiveOrgId != null"
            :org-id="effectiveOrgId"
          />
        </template>

        <template v-else-if="activeTab === 'feature_usage' && canViewFeatureUsageTab">
          <SchoolDashboardFeatureUsageTab
            v-if="effectiveOrgId != null"
            :org-id="effectiveOrgId"
          />
        </template>

        <template v-else-if="activeTab === 'seminars' && canViewSeminarsTab">
          <SchoolDashboardSeminarsTab
            v-if="effectiveOrgId != null"
            :org-id="effectiveOrgId"
            :can-close="canCloseSeminars"
          />
        </template>
      </template>
    </div>

    <AdminOrgTokenTrendDialog ref="orgTrendDialogRef" />

    <AdminTrendChartModal
      v-if="userTrendUserId != null"
      v-model:visible="userTrendModalVisible"
      type="user"
      :user-id="userTrendUserId"
      :user-name="userTrendUserName"
      initial-trend-period="today"
    />

    <SchoolAddMemberDialog
      v-if="effectiveOrgId != null"
      v-model:visible="addMemberVisible"
      :org-id="effectiveOrgId"
      :school-name="addMemberSchoolName"
      @created="onMemberCreated"
    />
  </div>
</template>

<style scoped>
.school-dashboard--embedded {
  background: transparent;
}

.school-body--standalone {
  min-height: 0;
}

.school-dashboard--embedded .admin-swiss-tabs :deep(.el-tabs__header) {
  margin-top: 0;
}

.school-add-member-btn.el-button {
  --el-button-bg-color: #247aeb;
  --el-button-border-color: #247aeb;
  --el-button-text-color: #ffffff;
  --el-button-hover-bg-color: #1b6be3;
  --el-button-hover-border-color: #1b6be3;
  background: linear-gradient(90deg, #247aeb 0%, #47adfa 100%);
  box-shadow: 0 4px 10px rgb(38 115 217 / 0.25);
  border-radius: 6px;
}
</style>

<style scoped src="@/styles/admin-swiss-controls.css"></style>
