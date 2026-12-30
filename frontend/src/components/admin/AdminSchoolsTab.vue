<script setup lang="ts">
/**
 * Admin Schools Tab - List organizations (Swiss panel)
 * Click school row to open chart + token cards modal
 */
import { computed, onMounted, ref } from 'vue'

import { Edit, Loading } from '@element-plus/icons-vue'

import { Building2, Handshake } from '@lucide/vue'

import mindmateAvatarMd from '@/assets/mindmate-avatar-md.png'
import AdminSchoolsFilterBar from '@/components/admin/AdminSchoolsFilterBar.vue'
import AdminSchoolsKpiCard from '@/components/admin/AdminSchoolsKpiCard.vue'
import { useLanguage, useNotifications } from '@/composables'
import {
  loadRegionalAdminNamesByOrg,
  regionalAdminNamesFromRow,
} from '@/composables/admin/orgRegionalAdminNames'
import { useAdminAccess } from '@/composables/admin/useAdminAccess'
import { useAdminEventBus } from '@/composables/admin/useAdminEventBus'
import { useAdminSchoolsTableView } from '@/composables/admin/useAdminSchoolsTableView'
import {
  resolveSchoolMindmateAgentName,
  resolveSchoolMindmateAvatarUrl,
} from '@/composables/mindmate/useMindMateBranding'
import { fetchAdminOrganizationInvitationCode, useAdminOrganizations } from '@/composables/queries'
import '@/styles/admin-schools-swiss.css'
import { formatStorageBytes } from '@/utils/formatStorageBytes'
import { isOrgPrivatized, isPrivatizedPartnerOrg } from '@/utils/orgPrivatization'

import AdminPrivatizedSchoolsDialog from './AdminPrivatizedSchoolsDialog.vue'
import AdminSchoolCreateDialog from './AdminSchoolCreateDialog.vue'
import AdminSchoolShareDialog from './AdminSchoolShareDialog.vue'
import AdminTrendChartModal from './AdminTrendChartModal.vue'

const SWISS_FILTER_POPPER = 'admin-swiss-school-filter-popper'

withDefaults(
  defineProps<{
    readOnly?: boolean
  }>(),
  {
    readOnly: false,
  }
)

const { t, isZh } = useLanguage()
const notify = useNotifications()
const { can } = useAdminAccess()
const { on: onAdminEvent } = useAdminEventBus('AdminSchoolsTab')

const dateLocale = computed(() => (isZh.value ? 'zh-CN' : 'en-US'))

const canEditOrganizations = computed(() => can('tab.organizations.edit'))
const canEditExpertBindings = computed(
  () => can('scope.global') && (can('tab.organizations.edit') || can('tab.users.view'))
)
const canFillRegionalAdmins = computed(() => can('scope.global') && can('tab.users.view'))
const regionalAdminNamesByOrg = ref<Record<number, string[]>>({})
const regionalAdminNamesLoading = ref(false)
/** Experts (invited-org scope, no global): usage / teachers / activity only. */
const schoolDialogMode = computed<'manage' | 'insights'>(() =>
  (can('scope.invited_orgs') || can('scope.bound_orgs')) && !can('scope.global')
    ? 'insights'
    : 'manage'
)
const canCreateSchool = computed(
  () =>
    (can('tab.invites.edit') || can('tab.organizations.edit')) &&
    (can('scope.global') || can('scope.invited_orgs')) &&
    !(can('scope.bound_orgs') && !can('scope.global'))
)

const organizationsQuery = useAdminOrganizations()

const isLoading = computed(
  () => organizationsQuery.isFetching.value || regionalAdminNamesLoading.value
)
const schools = computed(
  () => (organizationsQuery.data.value ?? []) as unknown as Record<string, unknown>[]
)
const createModalVisible = ref(false)
const shareModalVisible = ref(false)
const shareInvitationCode = ref('')
const shareOrganizationName = ref('')
const privatizedListVisible = ref(false)
const orgCount = computed(() => schools.value.length)
const privatizedSchools = computed(() => schools.value.filter((row) => isPrivatizedPartnerOrg(row)))
const privatizedOrgCount = computed(() => privatizedSchools.value.length)

const orgTableEmptyText = computed(() => {
  if ((can('scope.invited_orgs') || can('scope.bound_orgs')) && !can('scope.global')) {
    return t('admin.inviteOrgsEmpty')
  }
  return t('admin.noData')
})
const searchInput = ref('')
const {
  privatizedFilter,
  nameQuery,
  tokenSortOrder,
  expiresAtSortOrder,
  userCountSortOrder,
  managerCountSortOrder,
  resourceUsageSortOrder,
  privatizedFilterOptions,
  tokenTotal,
  userCountTotal,
  managerCountTotal,
  resourceUsageTotal,
  expiresAtDatePart,
  expiresAtLabel,
  sortTriangle,
  tokenSortAriaSort,
  expiresAtSortAriaSort,
  userCountSortAriaSort,
  managerCountSortAriaSort,
  resourceUsageSortAriaSort,
  displayedSchools,
  setPrivatizedFilter,
  setNameQuery,
  cycleTokenSort,
  cycleExpiresAtSort,
  cycleUserCountSort,
  cycleManagerCountSort,
  cycleResourceUsageSort,
} = useAdminSchoolsTableView(schools, t, dateLocale)
const trendModalVisible = ref(false)
const trendOrgInvitationCode = ref('')
const trendOrg = ref<{
  name: string
  id?: number
  display_name?: string
  public_subdomain?: string | null
  is_active?: boolean
  user_count?: number
  expires_at?: string | null
  school_tier?: string | null
  city?: string | null
  city_inferred?: boolean
  institution_type?: string | null
  institution_type_inferred?: boolean
  extra_member_seats?: number
  custom_llm_api_type?: string | null
  custom_llm_base_url?: string | null
  custom_llm_api_key_masked?: string | null
  custom_llm_model?: string | null
  dify_api_base_url?: string | null
  dify_api_key_masked?: string | null
  dify_api_base_url_2?: string | null
  dify_api_key_2_masked?: string | null
  dify_active_server?: number
  dify_failover_enabled?: boolean
  dify_timeout_seconds?: number
  dingtalk_ai_card_streaming_max_chars?: number
  show_chain_of_thought?: boolean
  mindmate_agent_name?: string | null
  mindmate_agent_alias?: string | null
  mindmate_agent_avatar_url?: string | null
  initial_tab?: 'usage' | 'teachers' | 'activity' | 'general'
  initial_trend_period?: 'today' | 'week' | 'month' | 'total'
} | null>(null)

function regionalAdminLabel(row: Record<string, unknown>): string {
  const fromRow = regionalAdminNamesFromRow(row)
  if (fromRow.length > 0) {
    return fromRow.join('、')
  }
  const orgId = Number(row.id)
  const fromBindings = Number.isFinite(orgId) ? (regionalAdminNamesByOrg.value[orgId] ?? []) : []
  if (fromBindings.length > 0) {
    return fromBindings.join('、')
  }
  return '—'
}

function openRegionalAdminBinding(row: Record<string, unknown>): void {
  if (!canEditExpertBindings.value) {
    return
  }
  openTrendModal(row, 'general')
}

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

function orgShowChainOfThought(row: Record<string, unknown>): boolean {
  return Boolean(
    row.show_chain_of_thought_oto ||
    row.show_chain_of_thought_internal_group ||
    row.show_chain_of_thought_cross_org_group
  )
}

function openTrendModal(
  row: Record<string, unknown>,
  initialTab: 'usage' | 'teachers' | 'activity' | 'general' = 'usage',
  initialTrendPeriod: 'today' | 'week' | 'month' | 'total' = 'week'
) {
  trendOrg.value = {
    name: String(row.name ?? ''),
    id: row.id as number | undefined,
    display_name: row.display_name as string | undefined,
    public_subdomain: (row.public_subdomain as string | null | undefined) ?? null,
    is_active: row.is_active as boolean | undefined,
    user_count: (row.user_count as number) ?? 0,
    expires_at: row.expires_at as string | null | undefined,
    school_tier: row.school_tier as string | null | undefined,
    city: (row.city as string | null | undefined) ?? null,
    city_inferred: row.city_inferred === true,
    institution_type: (row.institution_type as string | null | undefined) ?? null,
    institution_type_inferred: row.institution_type_inferred === true,
    extra_member_seats: (row.extra_member_seats as number | undefined) ?? 0,
    custom_llm_api_type: row.custom_llm_api_type as string | null | undefined,
    custom_llm_base_url: row.custom_llm_base_url as string | null | undefined,
    custom_llm_api_key_masked: row.custom_llm_api_key_masked as string | null | undefined,
    custom_llm_model: row.custom_llm_model as string | null | undefined,
    dify_api_base_url: row.dify_api_base_url as string | null | undefined,
    dify_api_key_masked: row.dify_api_key_masked as string | null | undefined,
    dify_api_base_url_2: row.dify_api_base_url_2 as string | null | undefined,
    dify_api_key_2_masked: row.dify_api_key_2_masked as string | null | undefined,
    dify_active_server: (row.dify_active_server as number | undefined) ?? 1,
    dify_failover_enabled: (row.dify_failover_enabled as boolean | undefined) ?? true,
    dify_timeout_seconds: (row.dify_timeout_seconds as number | undefined) ?? 300,
    dingtalk_ai_card_streaming_max_chars:
      (row.dingtalk_ai_card_streaming_max_chars as number | undefined) ?? 6500,
    show_chain_of_thought: orgShowChainOfThought(row),
    mindmate_agent_name: row.mindmate_agent_name as string | null | undefined,
    mindmate_agent_alias: row.mindmate_agent_alias as string | null | undefined,
    mindmate_agent_avatar_url: row.mindmate_agent_avatar_url as string | null | undefined,
    initial_tab: initialTab,
    initial_trend_period: initialTrendPeriod,
  }
  trendModalVisible.value = true
  void loadTrendOrgInvitationCode(row.id as number | undefined)
}

async function loadTrendOrgInvitationCode(orgId: number | undefined): Promise<void> {
  trendOrgInvitationCode.value = ''
  if (orgId == null) {
    return
  }
  try {
    const payload = await fetchAdminOrganizationInvitationCode(orgId)
    if (trendOrg.value?.id === orgId) {
      trendOrgInvitationCode.value = String(payload.invitation_code ?? '').trim()
    }
  } catch {
    if (trendOrg.value?.id === orgId) {
      trendOrgInvitationCode.value = ''
    }
  }
}

function formatNumber(num: number): string {
  if (num >= 1000000) return (num / 1000000).toFixed(1) + 'M'
  if (num >= 1000) return (num / 1000).toFixed(1) + 'K'
  return num.toLocaleString()
}

function syncTrendOrgFromSchools() {
  const trendId = trendOrg.value?.id
  const currentTrend = trendOrg.value
  if (trendId == null || !currentTrend) {
    return
  }
  const updated = schools.value.find((s: Record<string, unknown>) => s.id === trendId)
  if (updated) {
    trendOrg.value = {
      ...currentTrend,
      name: String(updated.name ?? currentTrend.name),
      display_name: updated.display_name as string | undefined,
      public_subdomain: (updated.public_subdomain as string | null | undefined) ?? null,
      is_active: updated.is_active as boolean | undefined,
      user_count: (updated.user_count as number) ?? 0,
      expires_at: updated.expires_at as string | null | undefined,
      school_tier: updated.school_tier as string | null | undefined,
      city: (updated.city as string | null | undefined) ?? null,
      city_inferred: updated.city_inferred === true,
      institution_type: (updated.institution_type as string | null | undefined) ?? null,
      institution_type_inferred: updated.institution_type_inferred === true,
      extra_member_seats: (updated.extra_member_seats as number | undefined) ?? 0,
      dify_api_base_url: updated.dify_api_base_url as string | null | undefined,
      dify_api_key_masked: updated.dify_api_key_masked as string | null | undefined,
      dify_api_base_url_2: updated.dify_api_base_url_2 as string | null | undefined,
      dify_api_key_2_masked: updated.dify_api_key_2_masked as string | null | undefined,
      dify_active_server: (updated.dify_active_server as number | undefined) ?? 1,
      dify_failover_enabled: (updated.dify_failover_enabled as boolean | undefined) ?? true,
      dify_timeout_seconds: (updated.dify_timeout_seconds as number | undefined) ?? 300,
      dingtalk_ai_card_streaming_max_chars:
        (updated.dingtalk_ai_card_streaming_max_chars as number | undefined) ?? 6500,
      show_chain_of_thought: orgShowChainOfThought(updated),
      mindmate_agent_name: updated.mindmate_agent_name as string | null | undefined,
      mindmate_agent_alias: updated.mindmate_agent_alias as string | null | undefined,
      mindmate_agent_avatar_url: updated.mindmate_agent_avatar_url as string | null | undefined,
      custom_llm_api_type: updated.custom_llm_api_type as string | null | undefined,
      custom_llm_base_url: updated.custom_llm_base_url as string | null | undefined,
      custom_llm_api_key_masked: updated.custom_llm_api_key_masked as string | null | undefined,
      custom_llm_model: updated.custom_llm_model as string | null | undefined,
      initial_tab: currentTrend.initial_tab,
      initial_trend_period: currentTrend.initial_trend_period,
    }
  }
}

async function fillRegionalAdminNames(): Promise<void> {
  if (!canFillRegionalAdmins.value) {
    regionalAdminNamesByOrg.value = {}
    return
  }
  regionalAdminNamesLoading.value = true
  try {
    regionalAdminNamesByOrg.value = await loadRegionalAdminNamesByOrg()
  } catch {
    regionalAdminNamesByOrg.value = {}
  } finally {
    regionalAdminNamesLoading.value = false
  }
}

async function loadSchools(_options?: { silent?: boolean }): Promise<void> {
  try {
    await organizationsQuery.refetch()
    syncTrendOrgFromSchools()
    await fillRegionalAdminNames()
  } catch {
    notify.errorKey('admin.schoolsLoadError')
  }
}

function openCreateModal(): void {
  createModalVisible.value = true
}

function openPrivatizedList(): void {
  privatizedListVisible.value = true
}

const hasOrgFilters = computed(
  () => searchInput.value.trim() !== '' || nameQuery.value !== '' || privatizedFilter.value !== ''
)

function applyOrgSearch(): void {
  setNameQuery(searchInput.value)
}

function resetOrgFilters(): void {
  searchInput.value = ''
  setNameQuery('')
  setPrivatizedFilter('')
}

function onPrivatizedOrgOpen(row: Record<string, unknown>): void {
  privatizedListVisible.value = false
  openTrendModal(row, 'usage')
}

function openShareModalWithCode(code: string, orgName = ''): void {
  shareInvitationCode.value = code
  shareOrganizationName.value = orgName
  shareModalVisible.value = true
}

function onSchoolCreated(payload: { invitation_code?: string; name?: string }): void {
  void loadSchools({ silent: true })
  if (payload.invitation_code) {
    openShareModalWithCode(payload.invitation_code, payload.name ?? '')
  }
}

onAdminEvent('admin:toolbar_action', (payload) => {
  if (payload.action === 'open_create_school' && payload.tab === 'organizations') {
    if (canCreateSchool.value) {
      openCreateModal()
    }
  }
})

onAdminEvent('admin:refresh_requested', ({ domain }) => {
  if (domain === 'organizations' || domain === 'all') {
    void loadSchools({ silent: true })
  }
})

onMounted(() => {
  void loadSchools({ silent: true })
})
</script>

<template>
  <div class="admin-schools-tab">
    <div class="admin-schools-top-row">
      <div class="admin-schools-kpi-row">
        <AdminSchoolsKpiCard
          title-key="admin.orgCountKpi"
          :value="orgCount"
          :icon="Building2"
          tone="org"
        />
        <AdminSchoolsKpiCard
          title-key="admin.orgPrivatizedCountKpi"
          :value="privatizedOrgCount"
          :icon="Handshake"
          tone="privatized"
          clickable
          :aria-label="t('admin.orgPrivatizedCountHint')"
          @click="openPrivatizedList"
        />
      </div>
      <AdminSchoolsFilterBar
        v-model:search-query="searchInput"
        v-model:privatized-filter="privatizedFilter"
        :can-create="canCreateSchool"
        :has-reset="hasOrgFilters"
        @query="applyOrgSearch"
        @reset="resetOrgFilters"
        @create="openCreateModal"
      />
    </div>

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
        :data="displayedSchools"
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
          <template #default="{ row }">
            <button
              type="button"
              class="admin-schools-link text-left max-w-full truncate"
              @click="openTrendModal(row, 'usage')"
            >
              {{ row.name }}
            </button>
          </template>
        </el-table-column>
        <el-table-column
          column-key="is_privatized"
          min-width="96"
          align="center"
          header-align="center"
        >
          <template #header>
            <el-dropdown
              trigger="click"
              :popper-class="SWISS_FILTER_POPPER"
              @command="setPrivatizedFilter"
            >
              <button
                type="button"
                class="admin-schools-col-header-trigger"
                :class="{ 'admin-schools-col-header-trigger--active': privatizedFilter !== '' }"
              >
                <I18nText k="admin.orgPrivateDify" />
              </button>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item
                    v-for="opt in privatizedFilterOptions"
                    :key="opt.value || 'all'"
                    :command="opt.value"
                    :class="{ 'is-selected': privatizedFilter === opt.value }"
                  >
                    <I18nText :k="opt.labelKey" />
                  </el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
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
          prop="mindmate_agent_name"
          min-width="112"
          align="center"
          header-align="center"
          show-overflow-tooltip
          class-name="admin-schools-col-text"
        >
          <template #header>
            <I18nText k="admin.schoolMindmateAgentName" />
          </template>
          <template #default="{ row }">
            <span class="text-[#2c4467]">{{ agentDisplayName(row) }}</span>
          </template>
        </el-table-column>
        <el-table-column
          min-width="64"
          align="center"
          header-align="center"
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
          min-width="108"
          align="center"
          header-align="center"
        >
          <template #header>
            <button
              type="button"
              class="admin-schools-col-header-trigger admin-schools-sort-header"
              :class="{ 'admin-schools-col-header-trigger--active': tokenSortOrder !== 'none' }"
              :aria-sort="tokenSortAriaSort"
              @click="cycleTokenSort"
            >
              <span><I18nText k="admin.tokensUsedAllTime" /></span>
              <span
                v-if="tokenSortOrder !== 'none'"
                class="admin-schools-sort-header__dir"
                aria-hidden="true"
              >
                {{ sortTriangle(tokenSortOrder) }}
              </span>
            </button>
          </template>
          <template #default="{ row }">
            <button
              type="button"
              class="admin-schools-link tabular-nums"
              @click="openTrendModal(row, 'usage', 'total')"
            >
              {{ formatNumber(tokenTotal(row)) }}
            </button>
          </template>
        </el-table-column>
        <el-table-column
          min-width="80"
          align="center"
          header-align="center"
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
          min-width="108"
          align="center"
          header-align="center"
        >
          <template #header>
            <button
              type="button"
              class="admin-schools-col-header-trigger admin-schools-sort-header"
              :class="{
                'admin-schools-col-header-trigger--active': expiresAtSortOrder !== 'none',
              }"
              :aria-sort="expiresAtSortAriaSort"
              @click="cycleExpiresAtSort"
            >
              <span><I18nText k="admin.expirationDate" /></span>
              <span
                v-if="expiresAtSortOrder !== 'none'"
                class="admin-schools-sort-header__dir"
                aria-hidden="true"
              >
                {{ sortTriangle(expiresAtSortOrder) }}
              </span>
            </button>
          </template>
          <template #default="{ row }">
            <span
              class="tabular-nums"
              :class="
                expiresAtDatePart(row.expires_at as string | null | undefined)
                  ? 'text-[#2c4467]'
                  : 'text-[#8a9ab5]'
              "
            >
              {{ expiresAtLabel(row) }}
            </span>
          </template>
        </el-table-column>
        <el-table-column
          min-width="72"
          align="center"
          header-align="center"
        >
          <template #header>
            <button
              type="button"
              class="admin-schools-col-header-trigger admin-schools-sort-header"
              :class="{ 'admin-schools-col-header-trigger--active': userCountSortOrder !== 'none' }"
              :aria-sort="userCountSortAriaSort"
              @click="cycleUserCountSort"
            >
              <span><I18nText k="admin.usersCount" /></span>
              <span
                v-if="userCountSortOrder !== 'none'"
                class="admin-schools-sort-header__dir"
                aria-hidden="true"
              >
                {{ sortTriangle(userCountSortOrder) }}
              </span>
            </button>
          </template>
          <template #default="{ row }">
            <span class="tabular-nums text-[#2c4467]">{{ userCountTotal(row) }}</span>
          </template>
        </el-table-column>
        <el-table-column
          min-width="80"
          align="center"
          header-align="center"
        >
          <template #header>
            <button
              type="button"
              class="admin-schools-col-header-trigger admin-schools-sort-header"
              :class="{
                'admin-schools-col-header-trigger--active': managerCountSortOrder !== 'none',
              }"
              :aria-sort="managerCountSortAriaSort"
              @click="cycleManagerCountSort"
            >
              <span><I18nText k="admin.managerCount" /></span>
              <span
                v-if="managerCountSortOrder !== 'none'"
                class="admin-schools-sort-header__dir"
                aria-hidden="true"
              >
                {{ sortTriangle(managerCountSortOrder) }}
              </span>
            </button>
          </template>
          <template #default="{ row }">
            <span class="tabular-nums text-[#2c4467]">{{ managerCountTotal(row) }}</span>
          </template>
        </el-table-column>
        <el-table-column
          min-width="108"
          align="center"
          header-align="center"
        >
          <template #header>
            <button
              type="button"
              class="admin-schools-col-header-trigger admin-schools-sort-header"
              :class="{
                'admin-schools-col-header-trigger--active': resourceUsageSortOrder !== 'none',
              }"
              :aria-sort="resourceUsageSortAriaSort"
              @click="cycleResourceUsageSort"
            >
              <span><I18nText k="admin.resourceUsage" /></span>
              <span
                v-if="resourceUsageSortOrder !== 'none'"
                class="admin-schools-sort-header__dir"
                aria-hidden="true"
              >
                {{ sortTriangle(resourceUsageSortOrder) }}
              </span>
            </button>
          </template>
          <template #default="{ row }">
            <span class="tabular-nums text-[#2c4467]">{{
              formatStorageBytes(resourceUsageTotal(row))
            }}</span>
          </template>
        </el-table-column>
        <el-table-column
          min-width="96"
          fixed="right"
          align="center"
          header-align="center"
        >
          <template #header>
            <I18nText k="admin.actions" />
          </template>
          <template #default="{ row }">
            <el-button
              v-if="canEditOrganizations || canEditExpertBindings"
              type="primary"
              plain
              size="small"
              class="admin-swiss-pill-btn admin-swiss-pill-btn--edit"
              @click="openTrendModal(row, 'general')"
            >
              <el-icon class="mr-0.5"><Edit /></el-icon>
              <I18nText k="common.edit" />
            </el-button>
          </template>
        </el-table-column>
        <el-table-column
          min-width="160"
          fixed="right"
          align="center"
          header-align="center"
          show-overflow-tooltip
          class-name="admin-schools-col-text"
        >
          <template #header>
            <I18nText k="admin.orgRegionalAdmin" />
          </template>
          <template #default="{ row }">
            <button
              v-if="canEditExpertBindings"
              type="button"
              class="admin-schools-link max-w-full truncate"
              @click.stop="openRegionalAdminBinding(row)"
            >
              {{ regionalAdminLabel(row) }}
            </button>
            <span
              v-else
              class="text-[#2c4467]"
            >
              {{ regionalAdminLabel(row) }}
            </span>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <AdminTrendChartModal
      v-model:visible="trendModalVisible"
      type="org"
      :school-dialog-mode="schoolDialogMode"
      :org-name="trendOrg?.name"
      :org-id="trendOrg?.id"
      :org-invitation-code="trendOrgInvitationCode"
      :org-display-name="trendOrg?.display_name"
      :org-public-subdomain="trendOrg?.public_subdomain"
      :org-is-active="trendOrg?.is_active"
      :org-user-count="trendOrg?.user_count ?? 0"
      :org-expires-at="trendOrg?.expires_at"
      :org-school-tier="trendOrg?.school_tier"
      :org-city="trendOrg?.city"
      :org-city-inferred="trendOrg?.city_inferred === true"
      :org-institution-type="trendOrg?.institution_type"
      :org-institution-type-inferred="trendOrg?.institution_type_inferred === true"
      :org-extra-member-seats="trendOrg?.extra_member_seats ?? 0"
      :org-custom-llm-api-type="trendOrg?.custom_llm_api_type"
      :org-custom-llm-base-url="trendOrg?.custom_llm_base_url"
      :org-custom-llm-api-key-masked="trendOrg?.custom_llm_api_key_masked"
      :org-custom-llm-model="trendOrg?.custom_llm_model"
      :org-dify-api-base-url="trendOrg?.dify_api_base_url"
      :org-dify-api-key-masked="trendOrg?.dify_api_key_masked"
      :org-dify-api-base-url2="trendOrg?.dify_api_base_url_2"
      :org-dify-api-key2-masked="trendOrg?.dify_api_key_2_masked"
      :org-dify-active-server="trendOrg?.dify_active_server"
      :org-dify-failover-enabled="trendOrg?.dify_failover_enabled"
      :org-dify-timeout-seconds="trendOrg?.dify_timeout_seconds"
      :org-dingtalk-ai-card-streaming-max-chars="trendOrg?.dingtalk_ai_card_streaming_max_chars"
      :org-show-chain-of-thought="trendOrg?.show_chain_of_thought"
      :org-mindmate-agent-name="trendOrg?.mindmate_agent_name"
      :org-mindmate-agent-alias="trendOrg?.mindmate_agent_alias"
      :org-mindmate-agent-avatar-url="trendOrg?.mindmate_agent_avatar_url"
      :initial-school-tab="trendOrg?.initial_tab"
      :initial-trend-period="trendOrg?.initial_trend_period ?? 'week'"
      :read-only="!canEditOrganizations"
      @refresh="() => loadSchools({ silent: true })"
    />

    <AdminPrivatizedSchoolsDialog
      v-model="privatizedListVisible"
      :schools="privatizedSchools"
      @open-org="onPrivatizedOrgOpen"
    />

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

<style scoped src="@/styles/admin-swiss-controls.css"></style>
