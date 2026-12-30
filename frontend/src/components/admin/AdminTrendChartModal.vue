<script setup lang="ts">
/**
 * Admin Trend Chart Modal - Reusable chart + token cards for org/user
 * Used by Schools and Users tabs when clicking a row
 * For org type: also shows managers on the general tab
 */
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'

import { Delete } from '@element-plus/icons-vue'

import type { Chart as ChartInstance } from 'chart.js'

import I18nText from '@/components/common/I18nText.vue'
import I18nTooltip from '@/components/common/I18nTooltip.vue'
import { useLanguage, useNotifications } from '@/composables'
import { useAdminAccess } from '@/composables/admin/useAdminAccess'
import { useAdminEventBus } from '@/composables/admin/useAdminEventBus'
import {
  clearAdminMindBotOrgSession,
  getAdminMindBotOrgSession,
} from '@/composables/admin/useAdminMindBotConfig'
import {
  ADMIN_TREND_CARD_POINTS,
  ADMIN_TREND_CHART_MOUNT_DELAY_MS,
  ADMIN_TREND_DAYS_MAP,
  formatAdminTrendNumber,
  renderAdminTrendLineChart,
  sumRecentTrendPoints,
} from '@/composables/admin/useAdminTrendChart'
import { queryErrorMessage } from '@/composables/admin/useQueryErrorNotification'
import { swissGlassConfirm } from '@/composables/common/useSwissGlassConfirm'
import { useFeatureFlags } from '@/composables/core/useFeatureFlags'
import { useScopedAbort } from '@/composables/core/useScopedAbort'
import {
  fetchAdminOrganizationManagers,
  fetchAdminOrganizationUsers,
  fetchAdminStatsTrendsOrganization,
  fetchAdminStatsTrendsUser,
  fetchAdminTokenStats,
  useAddAdminOrganizationManager,
  useDeleteAdminOrganization,
  useRemoveAdminOrganizationManager,
  useUpdateAdminOrganization,
} from '@/composables/queries'
import {
  SCHOOL_TIER_LIMITS,
  type SchoolTier,
  effectiveMemberLimit,
  isUnlimitedMemberLimit,
  normalizeSchoolTier,
} from '@/constants/schoolTier'
import { intlLocaleForUiCode } from '@/i18n/locales'
import { useAuthStore } from '@/stores/auth'
import { useFeatureFlagsStore } from '@/stores/featureFlags'
import { useUIStore } from '@/stores/ui'
import { releaseChartInstance } from '@/utils/lazyChartJs'

import AdminOrgActivityTab from './AdminOrgActivityTab.vue'
import AdminSchoolDifySettings from './AdminSchoolDifySettings.vue'
import AdminSchoolMindBotTab from './AdminSchoolMindBotTab.vue'
import AdminSchoolOrgGeneralTab from './AdminSchoolOrgGeneralTab.vue'
import AdminSchoolSsoSettings from './AdminSchoolSsoSettings.vue'
import AdminSchoolTeachersTab from './AdminSchoolTeachersTab.vue'
import AdminSchoolTokenUsageTab from './AdminSchoolTokenUsageTab.vue'
import AdminUserActivityTab from './AdminUserActivityTab.vue'
import AdminUserTokenUsageTab from './AdminUserTokenUsageTab.vue'
import SchoolInviteCopyButton from './SchoolInviteCopyButton.vue'

type SchoolDialogTab =
  | 'usage'
  | 'teachers'
  | 'activity'
  | 'dify'
  | 'mindbot_dingtalk'
  | 'mindbot_log'
  | 'mindbot_monitor'
  | 'sso'
  | 'general'

type UserDialogTab = 'usage' | 'activity'

const MIND_BOT_SCHOOL_TABS = new Set<SchoolDialogTab>([
  'mindbot_dingtalk',
  'mindbot_log',
  'mindbot_monitor',
])

const INSIGHTS_SCHOOL_TABS = new Set<SchoolDialogTab>(['usage', 'teachers', 'activity'])

const props = defineProps<{
  visible: boolean
  type: 'org' | 'user'
  initialSchoolTab?: SchoolDialogTab
  orgName?: string
  orgId?: number
  orgInvitationCode?: string
  orgDisplayName?: string
  orgPublicSubdomain?: string | null
  orgIsActive?: boolean
  orgUserCount?: number
  orgExpiresAt?: string | null
  orgSchoolTier?: string | null
  orgCity?: string | null
  orgCityInferred?: boolean
  orgInstitutionType?: string | null
  orgInstitutionTypeInferred?: boolean
  orgExtraMemberSeats?: number
  orgCustomLlmApiType?: string | null
  orgCustomLlmBaseUrl?: string | null
  orgCustomLlmApiKeyMasked?: string | null
  orgCustomLlmModel?: string | null
  orgDifyApiBaseUrl?: string | null
  orgDifyApiKeyMasked?: string | null
  orgDifyApiBaseUrl2?: string | null
  orgDifyApiKey2Masked?: string | null
  orgDifyActiveServer?: number
  orgDifyFailoverEnabled?: boolean
  orgDifyTimeoutSeconds?: number
  orgDingtalkAiCardStreamingMaxChars?: number
  orgShowChainOfThought?: boolean
  orgMindmateAgentName?: string | null
  orgMindmateAgentAlias?: string | null
  orgMindmateAgentAvatarUrl?: string | null
  userName?: string
  userId?: number
  readOnly?: boolean
  initialTrendPeriod?: 'today' | 'week' | 'month' | 'total'
  orgService?: 'mindgraph' | 'mindmate' | null
  /** Data center rankings: usage / teachers / activity only (no settings tabs). */
  schoolDialogMode?: 'manage' | 'insights'
}>()

const emit = defineEmits<{
  (e: 'update:visible', v: boolean): void
  (e: 'refresh'): void
}>()

const { t } = useLanguage()
const notify = useNotifications()
const authStore = useAuthStore()
const uiStore = useUIStore()
const { can } = useAdminAccess()
const { featureMindbot } = useFeatureFlags()
const { emit: emitAdminEvent } = useAdminEventBus('AdminTrendChartModal')
const { beginRequest: beginChartRequest, abort: abortChartRequests } = useScopedAbort()

const updateOrganizationMutation = useUpdateAdminOrganization()
const deleteOrganizationMutation = useDeleteAdminOrganization()
const addManagerMutation = useAddAdminOrganizationManager()
const removeManagerMutation = useRemoveAdminOrganizationManager()

const panelReadOnly = computed(() => props.readOnly === true)

const isInsightsMode = computed(() => props.schoolDialogMode === 'insights')

const showSchoolSettingsTabs = computed(() => !isInsightsMode.value)

const schoolModalHeaderTitle = computed(() =>
  isInsightsMode.value ? t('admin.trendOrgTokens') : t('admin.editSchool')
)

const canEditOrgGeneral = computed(() => can('tab.organizations.edit'))
const canEditExpertBindings = computed(
  () => can('scope.global') && (can('tab.organizations.edit') || can('tab.users.view'))
)

const orgGeneralReadOnly = computed(() => !canEditOrgGeneral.value)

const showMindbotSchoolTabs = computed(
  () =>
    showSchoolSettingsTabs.value &&
    !panelReadOnly.value &&
    can('tab.settings.mindbot') &&
    featureMindbot.value
)

const orgGeneralTabRef = ref<InstanceType<typeof AdminSchoolOrgGeneralTab> | null>(null)
const orgSsoTabRef = ref<InstanceType<typeof AdminSchoolSsoSettings> | null>(null)

function resolveInitialSchoolTab(): SchoolDialogTab {
  const requested = props.initialSchoolTab ?? 'usage'
  if (isInsightsMode.value) {
    return INSIGHTS_SCHOOL_TABS.has(requested) ? requested : 'usage'
  }
  return requested
}

function isMindbotSchoolTab(tab: SchoolDialogTab): boolean {
  return MIND_BOT_SCHOOL_TABS.has(tab)
}

function mindbotEmbeddedPane(tab: SchoolDialogTab): 'dingtalk' | 'log' | 'monitor' | null {
  if (tab === 'mindbot_dingtalk') {
    return 'dingtalk'
  }
  if (tab === 'mindbot_log') {
    return 'log'
  }
  if (tab === 'mindbot_monitor') {
    return 'monitor'
  }
  return null
}

const schoolDialogTab = ref<SchoolDialogTab>('usage')
const userDialogTab = ref<UserDialogTab>('usage')

const userDialogTabOptions = computed(() => [
  {
    label: t('admin.userActivityTab.tabUsage'),
    labelKey: 'admin.userActivityTab.tabUsage',
    value: 'usage' as const,
  },
  {
    label: t('admin.userActivityTab.tabLabel'),
    labelKey: 'admin.userActivityTab.tabLabel',
    value: 'activity' as const,
  },
])

const activeMindbotPane = computed(() => mindbotEmbeddedPane(schoolDialogTab.value))

const mindbotSaving = computed(() => {
  const orgId = props.orgId
  if (orgId == null || activeMindbotPane.value == null) {
    return false
  }
  return getAdminMindBotOrgSession(orgId).saving.value
})

const mindbotSaveEnabled = computed(() => {
  const orgId = props.orgId
  if (orgId == null) {
    return false
  }
  return !getAdminMindBotOrgSession(orgId).featureDisabled.value
})

const showMindbotFooterEnable = computed(
  () => isMindbotSchoolTab(schoolDialogTab.value) && props.orgId != null && mindbotSaveEnabled.value
)

const mindbotEnabled = computed({
  get: () => {
    const orgId = props.orgId
    if (orgId == null) {
      return false
    }
    return getAdminMindBotOrgSession(orgId).form.value.is_enabled
  },
  set: (enabled: boolean) => {
    const orgId = props.orgId
    if (orgId == null) {
      return
    }
    getAdminMindBotOrgSession(orgId).form.value.is_enabled = enabled
  },
})

async function saveMindbotSettings(): Promise<void> {
  const orgId = props.orgId
  if (orgId == null) {
    return
  }
  const saved = await getAdminMindBotOrgSession(orgId).saveConfig()
  if (saved) {
    emit('refresh')
  }
}

function clearMindbotSessionIfNeeded(): void {
  if (props.orgId != null) {
    clearAdminMindBotOrgSession(props.orgId)
  }
}

function onSchoolModalVisibleChange(visible: boolean): void {
  if (!visible) {
    clearMindbotSessionIfNeeded()
  }
  emit('update:visible', visible)
}

const chartTitle = ref('')
const chartLoading = ref(false)
const chartHasData = ref(true)
const tokenUsageTabRef = ref<InstanceType<typeof AdminSchoolTokenUsageTab> | null>(null)
const userTokenTabRef = ref<InstanceType<typeof AdminUserTokenUsageTab> | null>(null)
const mindmateDifyRef = ref<InstanceType<typeof AdminSchoolDifySettings> | null>(null)
let chartInstance: ChartInstance<'line'> | null = null

const schoolHeaderNote = computed(() => {
  if (props.type !== 'org') {
    return props.orgName || '—'
  }
  const nick = (displayNameEdit.value || props.orgDisplayName || '').trim()
  const legal = (props.orgName ?? '').trim()
  if (nick && legal && nick !== legal) {
    return `${nick} · ${legal}`
  }
  return nick || legal || '—'
})

function chartCanvasElement(): HTMLCanvasElement | null {
  if (props.type === 'org') {
    return tokenUsageTabRef.value?.chartRef ?? null
  }
  if (props.type === 'user') {
    return userTokenTabRef.value?.chartRef ?? null
  }
  return null
}

const periodCards = ref({ today: '-', week: '-', month: '-', total: '-' })
const period = ref<'today' | 'week' | 'month' | 'total'>('week')

const managers = ref<{ id: number; phone: string; name: string }[]>([])
const orgUsers = ref<{ id: number; phone: string; name: string }[]>([])
const managersLoading = ref(false)
const pendingManagerIds = ref<number[]>([])
const addManagersLoading = ref(false)
const displayNameEdit = ref('')
const publicSubdomainEdit = ref('')
const featureFlagsStore = useFeatureFlagsStore()
const publicHostnamePreview = computed(() => {
  const slug = publicSubdomainEdit.value.trim().toLowerCase()
  if (!slug) {
    return ''
  }
  const domain = featureFlagsStore.flags?.school_public_domain?.trim() || 'mindspringedu.com'
  return `${slug}.${domain}`
})
const generalTabSaving = ref(false)
const orgActiveState = ref(true)
const lockLoading = ref(false)
const deleteLoading = ref(false)
const expiresAtEdit = ref<string | null>(null)
const schoolTierEdit = ref<SchoolTier>('trial')
const extraMemberSeatsEdit = ref(0)
const cityEdit = ref('')
const institutionTypeEdit = ref('')

const selectedTierLimits = computed(() => SCHOOL_TIER_LIMITS[schoolTierEdit.value])

const effectiveMemberLimitValue = computed(() =>
  effectiveMemberLimit(schoolTierEdit.value, extraMemberSeatsEdit.value)
)

const tierDowngradeBlocked = computed(() => {
  if (props.type !== 'org') {
    return false
  }
  const limits = selectedTierLimits.value
  const memberCount = props.orgUserCount ?? 0
  const managerCount = managers.value.length
  const memberCap = effectiveMemberLimitValue.value
  const memberOverLimit = !isUnlimitedMemberLimit(memberCap) && memberCount > memberCap
  return memberOverLimit || managerCount > limits.managerLimit
})

function parseExpiresAtToDate(iso: string | null | undefined): string | null {
  if (!iso) return null
  const m = iso.match(/^(\d{4}-\d{2}-\d{2})/)
  return m ? m[1] : null
}

function close() {
  abortChartRequests()
  releaseChartInstance(chartInstance)
  chartInstance = null
  clearMindbotSessionIfNeeded()
  emit('update:visible', false)
}

function handleClose() {
  abortChartRequests()
  releaseChartInstance(chartInstance)
  chartInstance = null
}

async function loadOrgChart(signal: AbortSignal) {
  if (props.orgName == null) return
  const days = ADMIN_TREND_DAYS_MAP[period.value]
  const hourly = period.value === 'today'
  return fetchAdminStatsTrendsOrganization(
    {
      organization_id: props.orgId,
      organization_name: props.orgId == null ? props.orgName : undefined,
      days,
      hourly,
      service: props.orgService ?? undefined,
    },
    signal
  )
}

async function loadUserChart(signal: AbortSignal) {
  if (props.userId == null) return
  const days = ADMIN_TREND_DAYS_MAP[period.value]
  return fetchAdminStatsTrendsUser(
    {
      user_id: props.userId,
      days,
      hourly: period.value === 'today',
    },
    signal
  )
}

async function loadOrgTokenCards(signal: AbortSignal, orgId: number) {
  const data = await fetchAdminTokenStats(orgId, signal)
  const fmt = (p: { input_tokens?: number; output_tokens?: number }) => {
    const i = p?.input_tokens ?? 0
    const o = p?.output_tokens ?? 0
    return `${formatAdminTrendNumber(i)}+${formatAdminTrendNumber(o)}`
  }
  const service = props.orgService
  if (service === 'mindgraph' && data.by_service?.mindgraph) {
    const stats = data.by_service.mindgraph
    periodCards.value = {
      today: fmt(stats.today),
      week: fmt(stats.week),
      month: fmt(stats.month),
      total: fmt(stats.total),
    }
    return
  }
  if (service === 'mindmate' && data.by_service?.mindmate) {
    const stats = data.by_service.mindmate
    periodCards.value = {
      today: fmt(stats.today),
      week: fmt(stats.week),
      month: fmt(stats.month),
      total: fmt(stats.total),
    }
    return
  }
  periodCards.value = {
    today: fmt(data.today),
    week: fmt(data.past_week),
    month: fmt(data.past_month),
    total: fmt(data.total),
  }
}

async function loadUserTokenCards(signal: AbortSignal) {
  if (props.userId == null) return
  const data = await fetchAdminStatsTrendsUser({ user_id: props.userId, days: 0 }, signal)
  const arr = (data as { data?: Array<{ value?: number }> }).data ?? []
  periodCards.value = {
    today: formatAdminTrendNumber(sumRecentTrendPoints(arr, ADMIN_TREND_CARD_POINTS.today)),
    week: formatAdminTrendNumber(sumRecentTrendPoints(arr, ADMIN_TREND_CARD_POINTS.week)),
    month: formatAdminTrendNumber(sumRecentTrendPoints(arr, ADMIN_TREND_CARD_POINTS.month)),
    total: formatAdminTrendNumber(arr.reduce((sum, point) => sum + (point.value ?? 0), 0)),
  }
}

async function renderChart(data: {
  data: Array<{ date: string; value: number; input?: number; output?: number }>
}) {
  const canvas = chartCanvasElement()
  if (!canvas) return
  const rawData = data?.data ?? []
  const intlLocale = intlLocaleForUiCode(uiStore.language)
  const result = await renderAdminTrendLineChart({
    canvas,
    title: chartTitle.value,
    rawData,
    intlLocale,
    inputLabel: t('admin.inputTokens'),
    outputLabel: t('admin.outputTokens'),
    existingInstance: chartInstance,
    colorScheme: 'dark',
  })
  chartInstance = result.instance
  chartHasData.value = result.hasData
}

async function load() {
  if (!props.visible) return
  if (props.type === 'org' && !props.orgName) return
  if (props.type === 'user' && props.userId == null) return
  if (props.type === 'user' && userDialogTab.value !== 'usage') return
  releaseChartInstance(chartInstance)
  chartInstance = null
  chartLoading.value = true
  periodCards.value = { today: '-', week: '-', month: '-', total: '-' }
  const signal = beginChartRequest()
  try {
    if (props.type === 'org') {
      chartTitle.value = `${t('admin.trendOrgTokens')}: ${props.orgName ?? ''}`
      const data = await loadOrgChart(signal)
      const resolvedOrgId = props.orgId ?? data?.organization_id
      const trendPoints = data?.data ?? []
      chartHasData.value = trendPoints.length > 0
      chartLoading.value = false
      await nextTick()
      await new Promise((r) => setTimeout(r, ADMIN_TREND_CHART_MOUNT_DELAY_MS))
      if (trendPoints.length > 0) await renderChart({ data: trendPoints })
      if (resolvedOrgId != null) {
        await loadOrgTokenCards(signal, resolvedOrgId)
      }
    } else {
      chartTitle.value = t('admin.trendUserTokens')
      const data = await loadUserChart(signal)
      const trendPoints = data?.data ?? []
      chartHasData.value = trendPoints.length > 0
      chartLoading.value = false
      await nextTick()
      await new Promise((r) => setTimeout(r, ADMIN_TREND_CHART_MOUNT_DELAY_MS))
      if (trendPoints.length > 0) await renderChart({ data: trendPoints })
      await loadUserTokenCards(signal)
    }
  } catch (err) {
    const message = queryErrorMessage(err, t('admin.dashboardLoadError'))
    if (message) {
      notify.error(message)
    }
    chartLoading.value = false
  }
}

async function switchPeriod(p: 'today' | 'week' | 'month' | 'total') {
  period.value = p
  await load()
}

async function loadManagersAndUsers() {
  if (props.type !== 'org' || props.orgId == null) return
  managersLoading.value = true
  try {
    const [managerRows, userRows] = await Promise.all([
      fetchAdminOrganizationManagers(props.orgId),
      fetchAdminOrganizationUsers(props.orgId),
    ])
    managers.value = managerRows.map((user) => ({
      id: user.id,
      phone: user.phone ?? '',
      name: user.name ?? user.phone ?? '',
    }))
    const managerIds = new Set(managers.value.map((x) => x.id))
    orgUsers.value = userRows
      .filter((user) => {
        const row = user as { id: number; is_manager?: boolean }
        return !managerIds.has(row.id) && !row.is_manager
      })
      .map((user) => ({
        id: user.id,
        phone: user.phone ?? '',
        name: user.name ?? user.phone ?? '',
      }))
  } catch {
    managers.value = []
    orgUsers.value = []
  } finally {
    managersLoading.value = false
  }
}

async function addManagers() {
  if (props.orgId == null || pendingManagerIds.value.length === 0) {
    return
  }
  const managerLimit = SCHOOL_TIER_LIMITS[schoolTierEdit.value].managerLimit
  const remaining = Math.max(0, managerLimit - managers.value.length)
  if (remaining === 0) {
    notify.warningKey('admin.schoolManagerLimitReached', { limit: managerLimit })
    return
  }
  if (pendingManagerIds.value.length > remaining) {
    notify.warningKey('admin.schoolManagerLimitReached', { limit: managerLimit })
    pendingManagerIds.value = pendingManagerIds.value.slice(0, remaining)
    return
  }
  const userIds = [...pendingManagerIds.value]
  addManagersLoading.value = true
  try {
    await Promise.all(
      userIds.map((userId) =>
        addManagerMutation.mutateAsync({ orgId: props.orgId as number, userId })
      )
    )
    notify.successKey('notification.saved')
    pendingManagerIds.value = []
    await loadManagersAndUsers()
    emit('refresh')
  } catch (err) {
    const detail = err instanceof Error ? err.message : ''
    notify.error(detail || t('admin.trendChartErrors.setManagerFailed'))
    await loadManagersAndUsers()
  } finally {
    addManagersLoading.value = false
  }
}

async function removeManager(userId: number) {
  if (props.orgId == null) return
  try {
    await removeManagerMutation.mutateAsync({ orgId: props.orgId, userId })
    notify.successKey('notification.saved')
    await loadManagersAndUsers()
    emit('refresh')
  } catch (err) {
    const detail = err instanceof Error ? err.message : ''
    notify.error(detail || t('admin.trendChartErrors.removeManagerFailed'))
  }
}

async function saveGeneralSettings() {
  if (props.orgId == null) {
    return
  }
  if (tierDowngradeBlocked.value) {
    const limits = selectedTierLimits.value
    const memberCap = effectiveMemberLimitValue.value
    notify.warningKey('admin.schoolTierDowngradeBlocked', {
      members: props.orgUserCount ?? 0,
      memberLimit: isUnlimitedMemberLimit(memberCap) ? t('admin.unlimited') : memberCap,
      managers: managers.value.length,
      managerLimit:
        limits.managerLimit <= 0 ? t('admin.noSchoolManagersShort') : limits.managerLimit,
    })
    return
  }
  generalTabSaving.value = true
  try {
    if (canEditOrgGeneral.value) {
      const dateVal = expiresAtEdit.value?.trim() || null
      const expiresAtPayload = dateVal ? `${dateVal}T23:59:59+08:00` : null
      const updated = await updateOrganizationMutation.mutateAsync({
        orgId: props.orgId,
        body: {
          display_name: displayNameEdit.value.trim() || null,
          public_subdomain: publicSubdomainEdit.value.trim().toLowerCase() || null,
          expires_at: expiresAtPayload,
          school_tier: schoolTierEdit.value,
          extra_member_seats: schoolTierEdit.value === 'trial' ? 0 : extraMemberSeatsEdit.value,
          city: schoolTierEdit.value === 'trial' ? null : cityEdit.value.trim() || null,
          institution_type:
            schoolTierEdit.value === 'trial' ? null : institutionTypeEdit.value.trim() || null,
          ...(orgGeneralTabRef.value?.getCustomLlmPayload() ?? {}),
        },
      })
      const savedTier = updated.school_tier
      if (typeof savedTier === 'string' && savedTier.trim()) {
        schoolTierEdit.value = normalizeSchoolTier(savedTier)
      }
      const savedExtra = updated.extra_member_seats
      if (typeof savedExtra === 'number' && Number.isFinite(savedExtra)) {
        extraMemberSeatsEdit.value = Math.max(0, Math.trunc(savedExtra))
      }
      const savedSubdomain = updated.public_subdomain
      publicSubdomainEdit.value =
        typeof savedSubdomain === 'string' && savedSubdomain.trim() ? savedSubdomain.trim() : ''
    }
    if (orgGeneralTabRef.value) {
      const bindingOk = await orgGeneralTabRef.value.saveExpertBindings()
      if (!bindingOk) {
        return
      }
      if (canEditOrgGeneral.value) {
        const oauthOk = await orgGeneralTabRef.value.saveOauthSettings()
        if (!oauthOk) {
          return
        }
      }
    }
    notify.successKey('notification.saved')
    emit('refresh')
    emitAdminEvent('admin:mutation_completed', {
      domain: 'organizations',
      entityId: props.orgId,
    })
    const savedLabel = displayNameEdit.value.trim()
    if (authStore.user?.schoolId === String(props.orgId)) {
      authStore.patchSchoolDisplayName(savedLabel || null, props.orgName)
      void authStore.refreshUserProfile({ bypassThrottle: true })
    }
  } catch (err) {
    const detail = err instanceof Error ? err.message : ''
    notify.error(detail || t('admin.trendChartErrors.saveFailed'))
  } finally {
    generalTabSaving.value = false
  }
}

async function toggleLock() {
  if (props.orgId == null) return
  lockLoading.value = true
  try {
    const newActive = !orgActiveState.value
    await updateOrganizationMutation.mutateAsync({
      orgId: props.orgId,
      body: { is_active: newActive },
    })
    orgActiveState.value = newActive
    notify.successKey('notification.saved')
    emit('refresh')
  } catch (err) {
    const detail = err instanceof Error ? err.message : ''
    notify.error(detail || t('admin.trendChartErrors.updateFailed'))
  } finally {
    lockLoading.value = false
  }
}

async function deleteOrganization() {
  if (props.orgId == null) return
  const userCount = props.orgUserCount ?? 0
  const name = props.orgName ?? ''
  const confirmMsg =
    userCount > 0
      ? t('admin.deleteOrgConfirmWithUsers')
          .replace('{name}', name)
          .replace('{count}', String(userCount))
      : t('admin.deleteOrgConfirm').replace('{name}', name)
  try {
    await swissGlassConfirm(confirmMsg, t('admin.deleteOrganization'), {
      type: 'warning',
      confirmButtonText: t('common.delete'),
      cancelButtonText: t('common.cancel'),
    })
  } catch {
    return
  }
  deleteLoading.value = true
  try {
    await deleteOrganizationMutation.mutateAsync({
      orgId: props.orgId,
      deleteUsers: userCount > 0,
    })
    notify.successKey('notification.saved')
    emit('update:visible', false)
    emit('refresh')
  } catch (err) {
    const detail = err instanceof Error ? err.message : ''
    notify.error(detail || t('admin.trendChartErrors.deleteOrgFailed'))
  } finally {
    deleteLoading.value = false
  }
}

function loadGeneralTabData() {
  if (props.type !== 'org' || props.orgId == null) {
    return
  }
  void loadManagersAndUsers()
}

watch(
  () => props.visible,
  (v) => {
    if (v) {
      period.value = props.initialTrendPeriod ?? 'week'
      if (props.type === 'org') {
        schoolDialogTab.value = resolveInitialSchoolTab()
      } else {
        userDialogTab.value = 'usage'
      }
      if (
        (props.type === 'org' && schoolDialogTab.value === 'usage') ||
        (props.type === 'user' && userDialogTab.value === 'usage')
      ) {
        void load()
      }
      if (props.type === 'org' && props.orgId && showSchoolSettingsTabs.value) {
        displayNameEdit.value = props.orgDisplayName ?? ''
        publicSubdomainEdit.value = props.orgPublicSubdomain?.trim() ?? ''
        orgActiveState.value = props.orgIsActive ?? true
        expiresAtEdit.value = parseExpiresAtToDate(props.orgExpiresAt)
        schoolTierEdit.value = normalizeSchoolTier(props.orgSchoolTier)
        extraMemberSeatsEdit.value = Math.max(0, Math.trunc(props.orgExtraMemberSeats ?? 0))
        cityEdit.value = props.orgCity?.trim() ?? ''
        institutionTypeEdit.value = props.orgInstitutionType?.trim() ?? ''
        loadGeneralTabData()
      }
    } else {
      abortChartRequests()
      releaseChartInstance(chartInstance)
      chartInstance = null
      pendingManagerIds.value = []
    }
  }
)

watch(
  () => props.orgDisplayName,
  (name) => {
    if (props.visible && props.type === 'org') {
      displayNameEdit.value = name ?? ''
    }
  }
)

watch(schoolDialogTab, (tab) => {
  if (props.type !== 'org' || !props.visible) {
    return
  }
  if (tab === 'usage') {
    void load()
  }
  if (tab === 'general' && props.orgId) {
    loadGeneralTabData()
  }
})

watch(userDialogTab, (tab) => {
  if (props.type !== 'user' || !props.visible) {
    return
  }
  if (tab === 'usage') {
    void load()
  }
})

watch(
  () =>
    [
      props.orgId,
      props.orgName,
      props.orgDisplayName,
      props.orgIsActive,
      props.orgExpiresAt,
      props.orgSchoolTier,
      props.orgCity,
      props.orgInstitutionType,
      props.orgExtraMemberSeats,
      props.userId,
      props.userName,
    ] as const,
  () => {
    if (!props.visible) {
      return
    }
    if (
      (props.type === 'org' && schoolDialogTab.value === 'usage') ||
      (props.type === 'user' && userDialogTab.value === 'usage')
    ) {
      void load()
    }
    if (props.type === 'org' && props.orgId) {
      displayNameEdit.value = props.orgDisplayName ?? ''
      orgActiveState.value = props.orgIsActive ?? true
      expiresAtEdit.value = parseExpiresAtToDate(props.orgExpiresAt)
      schoolTierEdit.value = normalizeSchoolTier(props.orgSchoolTier)
      extraMemberSeatsEdit.value = Math.max(0, Math.trunc(props.orgExtraMemberSeats ?? 0))
      cityEdit.value = props.orgCity?.trim() ?? ''
      institutionTypeEdit.value = props.orgInstitutionType?.trim() ?? ''
      if (schoolDialogTab.value === 'general') {
        loadGeneralTabData()
      }
    }
  }
)

onBeforeUnmount(() => {
  releaseChartInstance(chartInstance)
  chartInstance = null
})
</script>

<template>
  <el-dialog
    v-if="type === 'org'"
    :model-value="visible"
    class="school-settings-dialog mindbot-settings-dialog mindbot-swiss-dialog"
    width="min(760px, 94vw)"
    destroy-on-close
    append-to-body
    align-center
    modal-class="mindbot-swiss-backdrop"
    :show-close="true"
    @update:model-value="onSchoolModalVisibleChange"
    @close="handleClose"
  >
    <template #header>
      <div class="mindbot-swiss-header mindbot-config-header">
        <span class="mindbot-swiss-header__glyph">◇</span>
        <span class="mindbot-swiss-header__title">{{ schoolModalHeaderTitle }}</span>
        <span
          class="mindbot-swiss-header__divider"
          aria-hidden="true"
          >·</span
        >
        <span class="mindbot-swiss-header__note">{{ schoolHeaderNote }}</span>
      </div>
    </template>
    <div class="mindbot-config-body">
      <div
        class="mindbot-config-scanlines"
        aria-hidden="true"
      />
      <div class="mindbot-swiss-form-wrap">
        <SchoolInviteCopyButton
          v-if="orgInvitationCode"
          :organization-name="orgName || ''"
          :invitation-code="orgInvitationCode"
          :public-hostname="publicHostnamePreview"
        />
        <el-tabs
          v-model="schoolDialogTab"
          class="mindbot-dialog-tabs school-dialog-tabs"
        >
          <el-tab-pane name="usage">
            <template #label>
              <I18nText k="admin.schoolModal.tabUsage" />
            </template>
            <AdminSchoolTokenUsageTab
              ref="tokenUsageTabRef"
              :chart-loading="chartLoading"
              :period="period"
              :period-cards="periodCards"
              @switchPeriod="switchPeriod"
            />
          </el-tab-pane>
          <el-tab-pane
            name="teachers"
            lazy
          >
            <template #label>
              <I18nText k="admin.schoolModal.tabTeachers" />
            </template>
            <AdminSchoolTeachersTab
              v-if="orgId"
              :org-id="orgId"
              :can-load="visible && schoolDialogTab === 'teachers'"
            />
          </el-tab-pane>
          <el-tab-pane
            name="activity"
            lazy
          >
            <template #label>
              <I18nText k="admin.schoolModal.tabActivity" />
            </template>
            <AdminOrgActivityTab
              v-if="orgId"
              :org-id="orgId"
              :can-load="visible && schoolDialogTab === 'activity'"
            />
          </el-tab-pane>
          <el-tab-pane
            v-if="showSchoolSettingsTabs"
            name="dify"
            lazy
          >
            <template #label>
              <I18nText k="admin.schoolModal.tabMindmate" />
            </template>
            <AdminSchoolDifySettings
              v-if="orgId"
              ref="mindmateDifyRef"
              v-model:school-display-name="displayNameEdit"
              :org-id="orgId"
              :dify-api-base-url="orgDifyApiBaseUrl"
              :dify-api-key-masked="orgDifyApiKeyMasked"
              :dify-api-base-url2="orgDifyApiBaseUrl2"
              :dify-api-key2-masked="orgDifyApiKey2Masked"
              :dify-active-server="orgDifyActiveServer"
              :dify-failover-enabled="orgDifyFailoverEnabled"
              :dify-timeout-seconds="orgDifyTimeoutSeconds"
              :dingtalk-ai-card-streaming-max-chars="orgDingtalkAiCardStreamingMaxChars"
              :show-chain-of-thought="orgShowChainOfThought"
              :org-name="orgName"
              :mindmate-agent-name="orgMindmateAgentName"
              :mindmate-agent-alias="orgMindmateAgentAlias"
              :mindmate-agent-avatar-url="orgMindmateAgentAvatarUrl"
              @saved="emit('refresh')"
            />
          </el-tab-pane>
          <el-tab-pane
            v-if="showMindbotSchoolTabs"
            name="mindbot_dingtalk"
            lazy
          >
            <template #label>
              <I18nText k="admin.mindbot.tabDingtalk" />
            </template>
            <AdminSchoolMindBotTab
              v-if="orgId && schoolDialogTab === 'mindbot_dingtalk'"
              :org-id="orgId"
              embedded-pane="dingtalk"
              :active="true"
              @refresh="emit('refresh')"
            />
          </el-tab-pane>
          <el-tab-pane
            v-if="showMindbotSchoolTabs"
            name="mindbot_log"
            lazy
          >
            <template #label>
              <I18nText k="admin.mindbot.tabLog" />
            </template>
            <AdminSchoolMindBotTab
              v-if="orgId && schoolDialogTab === 'mindbot_log'"
              :org-id="orgId"
              embedded-pane="log"
              :active="true"
            />
          </el-tab-pane>
          <el-tab-pane
            v-if="showMindbotSchoolTabs"
            name="mindbot_monitor"
            lazy
          >
            <template #label>
              <I18nText k="admin.mindbot.tabMonitor" />
            </template>
            <AdminSchoolMindBotTab
              v-if="orgId && schoolDialogTab === 'mindbot_monitor'"
              :org-id="orgId"
              embedded-pane="monitor"
              :active="true"
            />
          </el-tab-pane>
          <el-tab-pane
            v-if="showSchoolSettingsTabs"
            name="sso"
            lazy
          >
            <template #label>
              <I18nText k="admin.schoolModal.tabSso" />
            </template>
            <AdminSchoolSsoSettings
              v-if="orgId"
              ref="orgSsoTabRef"
              :org-id="orgId"
              :read-only="orgGeneralReadOnly"
              :active="schoolDialogTab === 'sso'"
              @saved="emit('refresh')"
            />
          </el-tab-pane>
          <el-tab-pane
            v-if="showSchoolSettingsTabs"
            name="general"
            lazy
          >
            <template #label>
              <I18nText k="admin.schoolModal.tabGeneral" />
            </template>
            <AdminSchoolOrgGeneralTab
              v-if="orgId"
              ref="orgGeneralTabRef"
              v-model:display-name-edit="displayNameEdit"
              v-model:public-subdomain-edit="publicSubdomainEdit"
              v-model:expires-at-edit="expiresAtEdit"
              v-model:school-tier-edit="schoolTierEdit"
              v-model:extra-member-seats-edit="extraMemberSeatsEdit"
              v-model:city-edit="cityEdit"
              v-model:institution-type-edit="institutionTypeEdit"
              v-model:pending-manager-ids="pendingManagerIds"
              :org-id="orgId"
              :org-name="orgName"
              :org-active-state="orgActiveState"
              :org-user-count="orgUserCount"
              :managers="managers"
              :org-users="orgUsers"
              :managers-loading="managersLoading"
              :add-managers-loading="addManagersLoading"
              :lock-loading="lockLoading"
              :read-only="orgGeneralReadOnly"
              :general-tab-active="schoolDialogTab === 'general'"
              :custom-llm-api-type="orgCustomLlmApiType"
              :custom-llm-base-url="orgCustomLlmBaseUrl"
              :custom-llm-api-key-masked="orgCustomLlmApiKeyMasked"
              :custom-llm-model="orgCustomLlmModel"
              :city-inferred="props.orgCityInferred === true"
              :institution-type-inferred="props.orgInstitutionTypeInferred === true"
              @toggleLock="toggleLock"
              @addManagers="addManagers"
              @removeManager="removeManager"
            />
          </el-tab-pane>
        </el-tabs>
      </div>
    </div>
    <template #footer>
      <div
        v-if="isInsightsMode"
        class="mindbot-dialog-footer flex justify-end"
      >
        <el-button
          class="mindbot-pill mindbot-pill--footer-cancel"
          @click="close"
        >
          <I18nText k="common.close" />
        </el-button>
      </div>
      <div
        v-else
        class="mindbot-dialog-footer flex w-full flex-col gap-3 sm:flex-row sm:items-center sm:justify-between"
      >
        <div
          v-if="showMindbotFooterEnable && !panelReadOnly"
          class="mindbot-footer-enable flex min-w-0 items-center gap-2 sm:gap-2.5 order-last sm:order-first"
        >
          <span class="mindbot-footer-enable__label"><I18nText k="admin.mindbot.enabled" /></span>
          <el-switch
            v-model="mindbotEnabled"
            class="mindbot-footer-enabled-switch shrink-0"
          />
        </div>
        <div
          v-if="
            !panelReadOnly ||
            (schoolDialogTab === 'general' && (canEditOrgGeneral || canEditExpertBindings))
          "
          class="flex shrink-0 flex-col-reverse gap-2 sm:flex-row sm:items-center sm:justify-end sm:flex-wrap sm:ml-auto"
        >
          <el-button
            v-if="schoolDialogTab === 'sso' && orgId && canEditOrgGeneral"
            type="primary"
            class="mindbot-pill mindbot-pill--footer-save w-full sm:w-auto"
            :loading="orgSsoTabRef?.saving"
            @click="orgSsoTabRef?.saveConfig()"
          >
            <I18nText k="admin.save" />
          </el-button>
          <el-button
            v-else-if="
              schoolDialogTab === 'general' && orgId && (canEditOrgGeneral || canEditExpertBindings)
            "
            type="primary"
            class="mindbot-pill mindbot-pill--footer-save w-full sm:w-auto"
            :loading="generalTabSaving"
            :disabled="tierDowngradeBlocked"
            @click="saveGeneralSettings"
          >
            <I18nText k="admin.save" />
          </el-button>
          <I18nTooltip
            v-else-if="schoolDialogTab === 'dify' && orgId"
            :disabled="Boolean(mindmateDifyRef?.canSave)"
            k="admin.schoolDifyAuthRequiredBeforeSave"
            placement="top"
          >
            <el-button
              type="primary"
              class="mindbot-pill mindbot-pill--footer-save w-full sm:w-auto"
              :loading="mindmateDifyRef?.saving"
              :disabled="!mindmateDifyRef?.canSave"
              @click="mindmateDifyRef?.saveSettings()"
            >
              <I18nText k="admin.save" />
            </el-button>
          </I18nTooltip>
          <el-button
            v-else-if="isMindbotSchoolTab(schoolDialogTab) && orgId && mindbotSaveEnabled"
            type="primary"
            class="mindbot-pill mindbot-pill--footer-save w-full sm:w-auto"
            :loading="mindbotSaving"
            @click="saveMindbotSettings()"
          >
            <I18nText k="admin.mindbot.save" />
          </el-button>
          <el-button
            class="mindbot-pill mindbot-pill--footer-cancel w-full sm:w-auto"
            @click="close"
          >
            <I18nText k="common.close" />
          </el-button>
          <el-button
            v-if="orgId"
            type="danger"
            plain
            class="mindbot-pill mindbot-pill--footer-danger w-full sm:w-auto"
            :loading="deleteLoading"
            @click="deleteOrganization"
          >
            <el-icon class="mr-1"><Delete /></el-icon>
            <I18nText k="admin.deleteOrganization" />
          </el-button>
        </div>
      </div>
    </template>
  </el-dialog>

  <el-dialog
    v-else
    :model-value="visible"
    class="school-settings-dialog mindbot-settings-dialog mindbot-swiss-dialog admin-geek-trend-dialog admin-user-trend-dialog"
    width="min(760px, 94vw)"
    destroy-on-close
    append-to-body
    align-center
    modal-class="mindbot-swiss-backdrop"
    :show-close="true"
    @update:model-value="(v: boolean) => emit('update:visible', v)"
    @close="handleClose"
  >
    <template #header>
      <div class="mindbot-swiss-header mindbot-config-header">
        <span class="mindbot-swiss-header__glyph">◇</span>
        <span class="mindbot-swiss-header__title"><I18nText k="admin.trendUserTokens" /></span>
        <span
          v-if="userName"
          class="mindbot-swiss-header__divider"
          aria-hidden="true"
          >·</span
        >
        <span
          v-if="userName"
          class="mindbot-swiss-header__note"
          >{{ userName }}</span
        >
      </div>
    </template>
    <div class="mindbot-config-body">
      <div
        class="mindbot-config-scanlines"
        aria-hidden="true"
      />
      <div class="mindbot-swiss-form-wrap admin-user-trend-stack">
        <div
          class="admin-swiss-segmented admin-swiss-segmented--block"
          role="radiogroup"
          :aria-label="t('admin.trendUserTokens')"
        >
          <button
            v-for="opt in userDialogTabOptions"
            :key="opt.value"
            type="button"
            role="radio"
            class="admin-swiss-segment"
            :class="{ 'is-active': userDialogTab === opt.value }"
            :aria-checked="userDialogTab === opt.value"
            @click="userDialogTab = opt.value"
          >
            <I18nText :k="opt.labelKey" />
          </button>
        </div>
        <AdminUserTokenUsageTab
          v-show="userDialogTab === 'usage'"
          ref="userTokenTabRef"
          class="user-trend-dialog-pane"
          :chart-loading="chartLoading"
          :chart-has-data="chartHasData"
          :period="period"
          :period-cards="periodCards"
          @switchPeriod="switchPeriod"
        />
        <AdminUserActivityTab
          v-if="userDialogTab === 'activity'"
          class="user-trend-dialog-pane"
          :user-id="userId"
          :can-load="visible && userDialogTab === 'activity'"
        />
      </div>
    </div>
    <template #footer>
      <div class="mindbot-swiss-footer">
        <button
          type="button"
          class="mindbot-swiss-footer__close"
          @click="close"
        >
          <I18nText k="common.close" />
        </button>
      </div>
    </template>
  </el-dialog>
</template>

<style>
@import '@/styles/admin-mindbot-swiss-dialog-chrome.css';
@import '@/styles/admin-school-modal-content.css';
@import '@/styles/admin-swiss-segmented.css';
@import '@/styles/admin-geek-trend-dialog.css';

@media (max-width: 640px) {
  .el-dialog.school-settings-dialog.mindbot-swiss-dialog {
    width: calc(100vw - 16px) !important;
    max-height: calc(100dvh - env(safe-area-inset-top) - env(safe-area-inset-bottom) - 16px);
    margin-top: calc(env(safe-area-inset-top) + 8px) !important;
    margin-bottom: 8px !important;
    display: flex;
    flex-direction: column;
  }

  .el-dialog.school-settings-dialog.mindbot-swiss-dialog .el-dialog__body {
    min-height: 0;
    flex: 1 1 auto;
    overflow: auto;
  }

  .el-dialog.school-settings-dialog .mindbot-dialog-tabs .el-tabs__nav-wrap {
    overflow-x: auto;
  }

  .el-dialog.school-settings-dialog .mindbot-dialog-tabs .el-tabs__nav {
    width: max-content;
    min-width: 100%;
  }

  .el-dialog.school-settings-dialog .mindbot-dialog-tabs .el-tabs__item {
    flex: 0 0 auto;
    letter-spacing: 0;
    text-transform: none;
  }
}
</style>

<style scoped>
.school-settings-dialog.mindbot-swiss-dialog {
  width: min(92vw, 800px) !important;
  max-width: 100%;
  border-radius: 2px;
  overflow: hidden;
}

.school-dialog-tabs :deep(.el-tabs__content) {
  padding-top: 12px;
}

.user-trend-dialog-pane {
  min-width: 0;
}

.admin-org-dialog {
  width: min(92vw, 720px) !important;
  max-width: 100%;
}

.admin-org-pill-btn.el-button--primary {
  border-radius: 9999px;
  padding-left: 1rem;
  padding-right: 1rem;
  font-weight: 500;
}

.admin-org-pill-btn-ghost.el-button {
  border-radius: 9999px;
  padding-left: 1rem;
  padding-right: 1rem;
  font-weight: 500;
}

.mindbot-footer-enable__label {
  font-family: var(--geek-ulog-font);
  font-weight: 600;
  font-size: 0.6875rem;
  letter-spacing: 0.07em;
  text-transform: uppercase;
  color: #e2e8f0;
  line-height: 1.35;
}

.mindbot-footer-enabled-switch.el-switch {
  --el-switch-on-color: #22d3ee;
}
</style>
