/**
 * AppSidebar navigation state, feature gates, and handlers.
 */
import type { InjectionKey } from 'vue'
import { computed, onScopeDispose, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import type { UserSettingsTab } from '@/components/settings/userSettingsTabs'
import {
  DATA_CENTER_VIEWS,
  type DataCenterView,
  canViewDataCenterSubView,
  defaultDataCenterView,
  isDataCenterView,
  visibleDataCenterViews,
} from '@/composables/admin/adminDataCenterViews'
import { defaultFeatureDevSubtab } from '@/composables/admin/adminFeatureDevNav'
import { defaultShowcaseSubtab } from '@/composables/admin/adminShowcaseNav'
import { resolveThinkingCoinAdminSubtab } from '@/composables/admin/adminThinkingCoinNav'
import { useAdminAccess } from '@/composables/admin/useAdminAccess'
import { useAdminFeatureDevNav } from '@/composables/admin/useAdminFeatureDevNav'
import { useAdminPanelTabs } from '@/composables/admin/useAdminPanelTabs'
import { useAdminSettingsNav } from '@/composables/admin/useAdminSettingsNav'
import { useAdminThinkingCoinNav } from '@/composables/admin/useAdminThinkingCoinNav'
import {
  loadThinkingCoinsWallet,
  thinkingCoinsWalletScopeKey as resolveThinkingCoinsWalletScopeKey,
} from '@/composables/auth/fetchThinkingCoinsWallet'
import { patchEarnTasksFromMutation } from '@/composables/auth/useThinkingCoinSync'
import { formatThinkingCoinBalance } from '@/composables/auth/useThinkingCoins'
import { eventBus } from '@/composables/core/useEventBus'
import { useFeatureFlags } from '@/composables/core/useFeatureFlags'
import { useLanguage } from '@/composables/core/useLanguage'
import { useMindMateBranding } from '@/composables/mindmate/useMindMateBranding'
import { isPaidSchoolTier } from '@/constants/schoolTier'
import { useAuthStore } from '@/stores/auth'
import { useLearningSpaceStore } from '@/stores/learningSpace'
import { useMindMateStore } from '@/stores/mindmate'
import type { SavedDiagram } from '@/stores/savedDiagrams'
import { useUIStore } from '@/stores/ui'
import { useZhihuiHistoryStore } from '@/stores/zhihuiHistory'
import { isTeacherOffline } from '@/teacher/runtime'
import type { ThinkingCoinEarnTask } from '@/types/thinkingCoins'
import { getShowcasePendingCount } from '@/utils/apiClient'
import { userCanAccessMindbotAdmin } from '@/utils/mindbotAccess'
import { focusPersonalMindmateThread } from '@/utils/mindmateSeminarLibrarySave'
import { shouldExpandWorkshopOnNavClick } from '@/utils/sidebarWorkshopPanel'
import { resolveUserAvatarEmoji, userAvatarImageSrc } from '@/utils/userAvatarEmoji'
import { getRolePillStyle } from '@/utils/userRoleDisplay'
import { userCanAccessWorkshopChat } from '@/utils/workshopAccess'

/** Hide ZhiHui sidebar entry until the studio is ready to ship. `/zhihui` stays reachable. */
const HIDE_ZHIHUI_NAV = true

/** Max graphemes for org name in sidebar header (total label ≈ 10 incl. 专属版). */
const ORG_EDITION_MAX_ORG_NAME_LENGTH = 7

function truncateGraphemes(text: string, maxLength: number): string {
  const graphemes = [...text]
  if (graphemes.length <= maxLength) {
    return text
  }
  return graphemes.slice(0, maxLength).join('')
}

export function useAppSidebar() {
  const { t } = useLanguage()
  const router = useRouter()
  const uiStore = useUIStore()
  const authStore = useAuthStore()
  const mindMateStore = useMindMateStore()
  const { displayName: mindMateNavLabel, hasCustomAgentName: hasCustomMindMateName } =
    useMindMateBranding()
  const mindMateLabelKey = computed(() => (hasCustomMindMateName.value ? '' : 'sidebar.mindMate'))
  const {
    featureShowcase,
    featureZhihui,
    featureLibrary,
    featureSmartResponse,
    featureTeacherUsage,
    featureKittyAgent,
    featureMindmateExport,
    featureWorkshopChat,
    featureTraining,
    featureCertification,
    featureVod,
    featureClipTeaching,
    featureMindbot,
    featureStudentLearningSpace,
    workshopChatPreviewOrgIds,
    featureOrgAccess,
    featureThinkingCoins,
  } = useFeatureFlags()

  const isCollapsed = computed(() => uiStore.sidebarCollapsed)

  const currentMode = computed(() => {
    const path = router.currentRoute.value.path
    if (path.startsWith('/mindmate')) return 'mindmate'
    if (
      path.startsWith('/mindgraph') ||
      path.startsWith('/canvas') ||
      path.startsWith('/m/mindgraph') ||
      path.startsWith('/m/canvas')
    ) {
      return 'mindgraph'
    }
    if (path.startsWith('/learning-space') || path.startsWith('/m/learning-space')) {
      return 'learning-space'
    }
    if (path.startsWith('/showcase')) return 'showcase'
    if (path.startsWith('/zhihui')) return 'zhihui'
    if (path.startsWith('/library')) return 'library'
    if (path.startsWith('/clip-teaching')) return 'clip-teaching'
    if (
      path.startsWith('/school-dashboard') ||
      path.startsWith('/smart-response') ||
      path.startsWith('/teacher-usage') ||
      path.startsWith('/admin')
    ) {
      return 'admin'
    }
    if (path.startsWith('/workshop-chat')) return 'workshop-chat'
    if (path.startsWith('/training')) return 'training'
    if (path.startsWith('/certification')) return 'certification'
    if (path.startsWith('/thinking-coins')) return 'thinking-coins'
    return ''
  })

  const isAuthenticated = computed(() => authStore.isAuthenticated)

  const hasOrganization = computed(() => {
    return isAuthenticated.value && authStore.user?.schoolId
  })
  const isAdminOrManager = computed(() => authStore.isAdminOrManager)
  const registrationEnabled = computed(() => authStore.registrationEnabled)
  const isAdmin = computed(() => authStore.isAdmin)
  const canAccessZhihui = computed(() => authStore.canAccessZhihui)
  const showZhihuiNav = computed(
    () => featureZhihui.value && canAccessZhihui.value && !HIDE_ZHIHUI_NAV
  )
  const isManagementPanelUser = computed(() => authStore.isManagementPanelUser)
  const { tabs: adminNavTabs, loadCapabilities: loadAdminNavCapabilities } = useAdminPanelTabs({
    loadOnMount: false,
  })
  const singleAdminNavTab = computed(() => {
    const visible = adminNavTabs.value
    return visible.length === 1 ? visible[0] : null
  })
  const showManagementPanelSubnav = computed(() => adminNavTabs.value.length > 1)
  const { can, canViewSettingsSubtab, capabilities } = useAdminAccess()
  const expandedPanel = ref<string | null>(null)
  const dataCenterNavExpanded = ref(false)
  const showcasePendingCount = ref(0)
  const showcaseRejectedCount = ref(0)

  async function refreshShowcasePendingCount(): Promise<void> {
    if (!featureShowcase.value || !can('tab.showcase.edit') || !authStore.isAuthenticated) {
      showcasePendingCount.value = 0
      showcaseRejectedCount.value = 0
      return
    }
    try {
      const res = await getShowcasePendingCount()
      showcasePendingCount.value = res.pending
      showcaseRejectedCount.value = res.rejected
    } catch {
      showcasePendingCount.value = 0
      showcaseRejectedCount.value = 0
    }
  }

  const currentAdminTab = computed((): string | null => {
    const path = router.currentRoute.value.path
    if (!path.startsWith('/admin')) {
      return null
    }
    const tab = router.currentRoute.value.query.tab
    return typeof tab === 'string' && tab.trim() ? tab : 'data_center'
  })

  const managementPanelExpanded = computed(() => expandedPanel.value === 'admin')

  const dataCenterNavViews = computed(() => {
    const allowed = new Set(visibleDataCenterViews(capabilities.value))
    return DATA_CENTER_VIEWS.filter((view) => allowed.has(view.name))
  })

  const currentDataCenterView = computed((): DataCenterView | null => {
    if (currentAdminTab.value !== 'data_center') {
      return null
    }
    const raw = router.currentRoute.value.query.view
    if (typeof raw === 'string' && isDataCenterView(raw)) {
      return raw
    }
    return defaultDataCenterView(can('scope.global') && can('tab.data_center.view'))
  })

  const canAccessWorkshopChat = computed(() => {
    if (!featureWorkshopChat.value) {
      return false
    }
    const entry = featureOrgAccess.value.feature_workshop_chat
    return userCanAccessWorkshopChat(
      authStore.isAdmin,
      authStore.user?.schoolId,
      authStore.user?.id,
      workshopChatPreviewOrgIds.value,
      entry
    )
  })

  /** Same rules as server `require_mindbot_admin_access` — superadmin only. */
  const canAccessMindbot = computed(() => {
    if (!featureMindbot.value) {
      return false
    }
    return userCanAccessMindbotAdmin(
      authStore.isAdmin,
      authStore.isManager,
      authStore.user?.schoolId,
      authStore.user?.id,
      featureOrgAccess.value.feature_mindbot
    )
  })

  const thinkingCoinsEligible = computed(
    () => featureThinkingCoins.value && authStore.user?.thinkingCoins?.eligible === true
  )
  const thinkingCoinsBalance = computed(() => authStore.user?.thinkingCoins?.balance ?? 0)

  const thinkingCoinsBalanceFormatted = computed(() =>
    formatThinkingCoinBalance(thinkingCoinsBalance.value)
  )

  const userName = computed(() => authStore.user?.username || '')
  const userRolePill = computed(() => {
    if (!authStore.user?.role) {
      return null
    }
    const style = getRolePillStyle(authStore.user.role, authStore.user.schoolTier)
    if (!style) {
      return null
    }
    return {
      label: t(style.labelKey),
      labelKey: style.labelKey,
      bgClass: style.bgClass,
      textClass: style.textClass,
      borderClass: style.borderClass,
    }
  })
  type BrandSubtitleKind = 'none' | 'org_edition' | 'personal_edition'

  const brandSubtitleKind = computed((): BrandSubtitleKind => {
    if (!isAuthenticated.value) {
      return 'none'
    }
    const schoolName = authStore.user?.schoolName?.trim()
    if (schoolName && isPaidSchoolTier(authStore.user?.schoolTier)) {
      return 'org_edition'
    }
    if (!authStore.user?.schoolId) {
      return 'personal_edition'
    }
    return 'none'
  })
  const brandHeaderLayout = computed(() =>
    brandSubtitleKind.value === 'none' ? 'compact' : 'edition'
  )
  const orgEditionLabel = computed(() => {
    if (brandSubtitleKind.value === 'org_edition') {
      const schoolName = authStore.user?.schoolName?.trim()
      if (!schoolName) {
        return ''
      }
      const org = truncateGraphemes(schoolName, ORG_EDITION_MAX_ORG_NAME_LENGTH)
      return t('sidebar.orgEdition', { org })
    }
    if (brandSubtitleKind.value === 'personal_edition') {
      return t('sidebar.personalEdition')
    }
    return ''
  })
  const orgEditionParams = computed((): Record<string, unknown> | null => {
    if (brandSubtitleKind.value !== 'org_edition') {
      return null
    }
    const schoolName = authStore.user?.schoolName?.trim()
    if (!schoolName) {
      return null
    }
    return { org: truncateGraphemes(schoolName, ORG_EDITION_MAX_ORG_NAME_LENGTH) }
  })
  const orgEditionTooltip = computed(() => {
    if (brandSubtitleKind.value !== 'org_edition') {
      return ''
    }
    const schoolName = authStore.user?.schoolName?.trim()
    if (!schoolName) {
      return ''
    }
    return t('sidebar.orgEdition', { org: schoolName })
  })
  const userAvatar = computed(() => resolveUserAvatarEmoji(authStore.user?.avatar))
  const userAvatarSrc = computed(() => userAvatarImageSrc(authStore.user?.avatar))

  const showLoginModal = ref(false)
  const showUserSettingsModal = ref(false)
  const userSettingsTab = ref<UserSettingsTab>('account')
  const showThinkingCoinsModal = ref(false)
  const thinkingCoinsModalTab = ref<'wallet' | 'subscription'>('wallet')
  const showProductRoadmapModal = ref(false)
  const thinkingCoinEarnTasks = ref<ThinkingCoinEarnTask[]>([])
  let thinkingCoinWalletFetchGeneration = 0

  async function refreshThinkingCoinEarnTasks(): Promise<void> {
    if (!thinkingCoinsEligible.value) {
      thinkingCoinEarnTasks.value = []
      return
    }
    const generation = ++thinkingCoinWalletFetchGeneration
    try {
      const data = await loadThinkingCoinsWallet()
      if (generation !== thinkingCoinWalletFetchGeneration) {
        return
      }
      thinkingCoinEarnTasks.value = data.earn_tasks ?? []
    } catch {
      if (generation === thinkingCoinWalletFetchGeneration) {
        thinkingCoinEarnTasks.value = []
      }
    }
  }

  function toggleSidebar() {
    uiStore.toggleSidebar()
  }

  const routeMap: Record<string, string> = {
    mindmate: '/mindmate',
    mindgraph: '/mindgraph',
    'learning-space': '/learning-space',
    showcase: '/showcase',
    zhihui: '/zhihui',
    library: '/library',
    'clip-teaching': '/clip-teaching',
    admin: '/admin',
    'workshop-chat': '/workshop-chat',
    training: '/training',
    certification: '/certification',
  }

  const thinkingCoinNav = useAdminThinkingCoinNav({ currentAdminTab })

  const settingsNav = useAdminSettingsNav({
    canViewSettingsSubtab,
    featureLibrary,
    currentAdminTab,
  })

  const featureDevNav = useAdminFeatureDevNav({
    canViewSettingsSubtab,
    featureSmartResponse,
    featureTeacherUsage,
    featureKittyAgent,
    featureMindmateExport,
    currentAdminTab,
  })

  function openDirectAdminTab(): void {
    const tab = singleAdminNavTab.value
    if (!tab) {
      return
    }
    navigateAdminTab(tab.name)
  }

  function navigateAdminTab(tabName: string, view?: string): void {
    if (showManagementPanelSubnav.value) {
      expandedPanel.value = 'admin'
    }
    const query: Record<string, string> = { tab: tabName }
    if (tabName === 'feature_dev') {
      const first = defaultFeatureDevSubtab(featureDevNav.visibilityOptions.value)
      if (first) {
        query.subtab = featureDevNav.currentFeatureDevSubtab.value ?? first
      }
    }
    if (tabName === 'settings') {
      query.subtab = settingsNav.currentSettingsSubtab.value ?? 'roles'
    }
    if (tabName === 'thinking_coins') {
      const raw = router.currentRoute.value.query.subtab
      query.subtab = resolveThinkingCoinAdminSubtab(typeof raw === 'string' ? raw : null)
    }
    if (tabName === 'showcase') {
      query.subtab =
        typeof router.currentRoute.value.query.subtab === 'string'
          ? router.currentRoute.value.query.subtab
          : defaultShowcaseSubtab()
      if (query.subtab === 'moderation') {
        query.queue = 'pending'
      }
    }
    if (tabName === 'data_center') {
      let resolvedView =
        view && isDataCenterView(view)
          ? view
          : defaultDataCenterView(can('scope.global') && can('tab.data_center.view'))
      if (!canViewDataCenterSubView(resolvedView, capabilities.value)) {
        resolvedView = defaultDataCenterView(can('scope.global') && can('tab.data_center.view'))
      }
      query.view = resolvedView
    }
    const orgId = router.currentRoute.value.query.organization_id
    if (typeof orgId === 'string' && orgId.trim()) {
      query.organization_id = orgId
    }
    void router.push({ path: '/admin', query })
  }

  function navigateDataCenterView(view: DataCenterView): void {
    navigateAdminTab('data_center', view)
  }

  function toggleDataCenterNav(): void {
    if (currentAdminTab.value === 'data_center') {
      dataCenterNavExpanded.value = !dataCenterNavExpanded.value
      return
    }
    dataCenterNavExpanded.value = true
    navigateAdminTab('data_center')
  }

  function toggleManagementPanel(): void {
    if (isCollapsed.value) {
      const tab = currentAdminTab.value ?? adminNavTabs.value[0]?.name ?? 'data_center'
      if (tab === 'data_center') {
        navigateAdminTab(tab, currentDataCenterView.value ?? undefined)
      } else {
        navigateAdminTab(tab)
      }
      return
    }
    if (router.currentRoute.value.path.startsWith('/admin')) {
      expandedPanel.value = expandedPanel.value === 'admin' ? null : 'admin'
      return
    }
    expandedPanel.value = 'admin'
    const tab = adminNavTabs.value[0]?.name ?? 'data_center'
    navigateAdminTab(tab)
  }

  function adminSubItemClass(tabName: string) {
    return {
      'is-active': currentAdminTab.value === tabName,
    }
  }

  function dataCenterSubItemClass(view: DataCenterView) {
    return {
      'is-active': currentAdminTab.value === 'data_center' && currentDataCenterView.value === view,
    }
  }

  function isOnRouteForMode(mode: string): boolean {
    const routePath = routeMap[mode]
    if (!routePath) {
      return false
    }
    const path = router.currentRoute.value.path
    return path === routePath || path.startsWith(`${routePath}/`)
  }

  function toggleWorkshopChatPanel(): void {
    const alreadyOn = currentMode.value === 'workshop-chat' && isOnRouteForMode('workshop-chat')
    if (shouldExpandWorkshopOnNavClick(alreadyOn, isCollapsed.value)) {
      expandedPanel.value = expandedPanel.value === 'workshop-chat' ? null : 'workshop-chat'
      return
    }
    expandedPanel.value = null
    const target = routeMap['workshop-chat']
    if (target && !isOnRouteForMode('workshop-chat')) {
      void router.push(target)
    }
  }

  function setMode(index: string) {
    if (index === 'admin') {
      toggleManagementPanel()
      return
    }
    if (index === 'workshop-chat') {
      toggleWorkshopChatPanel()
      return
    }
    // 智绘: always open landing (conversation only via history select), like MindMate new chat.
    if (index === 'zhihui') {
      useZhihuiHistoryStore().startLanding()
      expandedPanel.value = 'zhihui'
      const target = routeMap.zhihui
      if (target && !isOnRouteForMode('zhihui')) {
        void router.push(target)
      }
      return
    }
    if (index === 'learning-space') {
      expandedPanel.value = null
      const path = router.currentRoute.value.path
      const onMobile = path.startsWith('/m/')
      const targetName = onMobile ? 'MobileLearningSpace' : 'LearningSpace'
      const alreadyOn =
        path === '/learning-space' ||
        path.startsWith('/learning-space/') ||
        path === '/m/learning-space' ||
        path.startsWith('/m/learning-space/')
      if (alreadyOn) {
        eventBus.emit('learningSpace:refresh', {})
        return
      }
      void router.push({ name: targetName }).catch((err: unknown) => {
        console.error('[LearningSpace] sidebar navigation failed', err)
      })
      return
    }
    const targetRoute = routeMap[index]
    if (currentMode.value === index) {
      if (!isOnRouteForMode(index) && targetRoute) {
        expandedPanel.value = index
        void router.push(targetRoute)
        return
      }
      expandedPanel.value = expandedPanel.value === index ? null : index
      return
    }

    expandedPanel.value = index
    if (targetRoute) {
      void router.push(targetRoute)
    }
  }

  function openLoginModal() {
    showLoginModal.value = true
  }

  function openThinkingCoinsUpgrade() {
    void refreshThinkingCoinEarnTasks()
    void router.push('/thinking-coins/upgrade')
  }

  function openThinkingCoinsUpgradeSchool() {
    void refreshThinkingCoinEarnTasks()
    if (router.currentRoute.value.path === '/thinking-coins/upgrade') {
      eventBus.emit('thinking_coins:focus_school', {})
      void router.replace({
        query: { ...router.currentRoute.value.query, tab: 'school' },
      })
      return
    }
    void router.push({ path: '/thinking-coins/upgrade', query: { tab: 'school' } })
  }

  function openThinkingCoinsModal(tab: 'wallet' | 'subscription' = 'wallet') {
    if (tab === 'subscription') {
      openThinkingCoinsUpgradeSchool()
      return
    }
    thinkingCoinsModalTab.value = tab
    showThinkingCoinsModal.value = true
    void refreshThinkingCoinEarnTasks()
  }

  function openUserSettings(tab: UserSettingsTab = 'account') {
    userSettingsTab.value = tab
    showUserSettingsModal.value = true
  }

  function openAccountModal() {
    openUserSettings('account')
  }

  function openProductRoadmapModal() {
    showProductRoadmapModal.value = true
  }

  function openLanguageSettingsModal() {
    openUserSettings('language')
  }

  async function handleLogout() {
    await authStore.logout()
  }

  function startNewChat() {
    focusPersonalMindmateThread()
    mindMateStore.startNewConversation()
    if (currentMode.value !== 'mindmate') {
      router.push('/mindmate')
    }
  }

  function handleLogoClick() {
    router.push('/mindgraph')
  }

  async function handleDiagramSelect(diagram: SavedDiagram) {
    router.push({
      path: '/canvas',
      query: { diagramId: diagram.id.toString() },
    })
  }

  const workshopExpanded = computed(() => expandedPanel.value === 'workshop-chat')
  const trainingExpanded = computed(() => expandedPanel.value === 'training')
  const certificationExpanded = computed(() => expandedPanel.value === 'certification')

  function trainingSubItemClass(name: 'courses' | 'builder') {
    const path = router.currentRoute.value.path
    const active = name === 'builder' ? path.startsWith('/training/builder') : path === '/training'
    return { 'is-active': active }
  }

  function navigateTrainingSub(name: 'courses' | 'builder') {
    if (name === 'builder' && !canAuthorCourses.value) return
    expandedPanel.value = 'training'
    const target = name === 'builder' ? '/training/builder' : '/training'
    if (router.currentRoute.value.path !== target) {
      void router.push(target)
    }
  }

  function certificationSubItemClass(name: 'exam' | 'courses' | 'certificate' | 'library') {
    const path = router.currentRoute.value.path
    const active =
      name === 'library'
        ? path.startsWith('/certification/library')
        : name === 'courses'
          ? path.startsWith('/certification/courses')
          : name === 'certificate'
            ? path.startsWith('/certification/certificate')
            : path === '/certification'
    return { 'is-active': active }
  }

  function navigateCertificationSub(name: 'exam' | 'courses' | 'certificate' | 'library') {
    if (name === 'library' && !canAuthorCertification.value) return
    expandedPanel.value = 'certification'
    const target =
      name === 'library'
        ? '/certification/library'
        : name === 'courses'
          ? '/certification/courses'
          : name === 'certificate'
            ? '/certification/certificate'
            : '/certification'
    if (router.currentRoute.value.path !== target) {
      void router.push(target)
    }
  }

  function navItemClass(mode: string) {
    return {
      'nav-item--collapsed': isCollapsed.value,
      'is-active': currentMode.value === mode,
    }
  }

  function showPanel(mode: string): boolean {
    return !isCollapsed.value && expandedPanel.value === mode
  }

  /**
   * Keep MindMate / MindGraph / Mate Learning / ZhiHui / 研习社 history
   * accordions in sync with the route: only one open. Signed-in MindMate /
   * MindGraph / 研习社 do not auto-open; click the nav item to expand.
   * Login closes a leftover guest panel.
   */
  watch(
    [currentMode, isAuthenticated],
    ([mode, authenticated], previous) => {
      if (isTeacherOffline() && mode === 'mindgraph') {
        expandedPanel.value = 'mindgraph'
        return
      }
      const justLoggedIn = Boolean(authenticated && previous && !previous[1])
      const autoOpenMindHistory = (mode === 'mindmate' || mode === 'mindgraph') && !authenticated
      if (autoOpenMindHistory || (mode === 'zhihui' && showZhihuiNav.value)) {
        expandedPanel.value = mode
        return
      }
      if (mode === 'mindmate' || mode === 'mindgraph' || mode === 'workshop-chat') {
        if (justLoggedIn) {
          expandedPanel.value = null
        }
        return
      }
      if (
        expandedPanel.value === 'mindmate' ||
        expandedPanel.value === 'mindgraph' ||
        expandedPanel.value === 'zhihui' ||
        expandedPanel.value === 'workshop-chat'
      ) {
        expandedPanel.value = null
      }
    },
    { immediate: true }
  )

  watch(
    () => router.currentRoute.value.path,
    (path) => {
      if (path.startsWith('/admin')) {
        if (showManagementPanelSubnav.value) {
          expandedPanel.value = 'admin'
        }
      } else if (expandedPanel.value === 'admin') {
        expandedPanel.value = null
      }
      if (path.startsWith('/training')) {
        expandedPanel.value = 'training'
      } else if (expandedPanel.value === 'training') {
        expandedPanel.value = null
      }
      if (path.startsWith('/certification')) {
        expandedPanel.value = 'certification'
      } else if (expandedPanel.value === 'certification') {
        expandedPanel.value = null
      }
      if (!path.startsWith('/workshop-chat') && expandedPanel.value === 'workshop-chat') {
        expandedPanel.value = null
      }
    },
    { immediate: true }
  )

  watch(
    currentAdminTab,
    (tab) => {
      if (tab !== 'data_center') {
        dataCenterNavExpanded.value = false
      }
      if (tab !== 'settings') {
        settingsNav.settingsNavExpanded.value = false
      }
      if (tab !== 'feature_dev') {
        featureDevNav.featureDevNavExpanded.value = false
      }
    },
    { immediate: true }
  )

  watch(
    () => [authStore.isAuthSessionVerified, isManagementPanelUser.value] as const,
    ([verified, allowed]) => {
      // Role fallback makes isManagementPanelUser true from sessionStorage before
      // cookies are verified — wait so we do not race an expired access token.
      if (verified && allowed) {
        void loadAdminNavCapabilities()
      }
    },
    { immediate: true }
  )

  const thinkingCoinsWalletScopeKey = computed(() =>
    resolveThinkingCoinsWalletScopeKey(thinkingCoinsEligible.value, authStore.user?.id)
  )

  watch(
    thinkingCoinsWalletScopeKey,
    (scopeKey) => {
      if (scopeKey) {
        void refreshThinkingCoinEarnTasks()
        return
      }
      thinkingCoinWalletFetchGeneration += 1
      thinkingCoinEarnTasks.value = []
    },
    { immediate: true }
  )

  const offThinkingCoinMutation = eventBus.on('thinking_coins:mutation', (payload) => {
    if (!thinkingCoinsEligible.value) {
      return
    }
    thinkingCoinEarnTasks.value = patchEarnTasksFromMutation(thinkingCoinEarnTasks.value, payload)
  })
  onScopeDispose(offThinkingCoinMutation)

  const offThinkingCoinConfigUpdated = eventBus.on('thinking_coins:config_updated', () => {
    void refreshThinkingCoinEarnTasks()
  })
  onScopeDispose(offThinkingCoinConfigUpdated)

  function onThinkingCoinVisibilityChange(): void {
    if (typeof document === 'undefined' || document.visibilityState !== 'visible') {
      return
    }
    void refreshThinkingCoinEarnTasks()
  }
  if (typeof document !== 'undefined') {
    document.addEventListener('visibilitychange', onThinkingCoinVisibilityChange)
    onScopeDispose(() => {
      document.removeEventListener('visibilitychange', onThinkingCoinVisibilityChange)
    })
  }

  const offShowcaseUpdated = eventBus.on('admin:showcase_updated', () => {
    void refreshShowcasePendingCount()
  })
  onScopeDispose(offShowcaseUpdated)

  watch(
    () => [authStore.isAuthenticated, featureShowcase.value, can('tab.showcase.edit')] as const,
    () => {
      void refreshShowcasePendingCount()
    },
    { immediate: true }
  )

  watch(
    () => authStore.adminCapabilitiesLoaded,
    (loaded) => {
      if (loaded) {
        void refreshShowcasePendingCount()
      }
    }
  )

  const showMindmateSeminarSessions = computed(() => isAuthenticated.value)
  const showTrainingNav = computed(
    () => featureTraining.value && authStore.isPlatformLevel && isAuthenticated.value
  )
  const canAuthorCourses = computed(
    () => featureTraining.value && authStore.canAuthorCourses && isAuthenticated.value
  )

  const learningSpaceStore = useLearningSpaceStore()
  const learningSpaceContextRole = computed(() => learningSpaceStore.navRole)
  const learningSpaceCanViewAll = computed(() => learningSpaceStore.navCanViewAll)

  const studentLearningClassId = computed(() => {
    const user = authStore.user
    if (!user) return null
    const raw = user.learningClassId
    return raw == null ? null : raw
  })

  const isLearningSpaceProductRole = computed(() => {
    if (authStore.user?.role === 'student') {
      return Boolean(studentLearningClassId.value)
    }
    if (learningSpaceCanViewAll.value) {
      return true
    }
    const role = learningSpaceContextRole.value
    return (
      role === 'pilot_teacher' ||
      role === 'learner' ||
      role === 'assistant' ||
      role === 'superadmin'
    )
  })

  const showLearningSpaceNav = computed(() => {
    if (!isAuthenticated.value) {
      return false
    }
    if (authStore.user?.role === 'student') {
      return Boolean(studentLearningClassId.value)
    }
    if (!featureStudentLearningSpace.value) {
      return false
    }
    // Product nav for assigned roles, plus superadmins who can open every class.
    // Other panel managers use 管理面板 → 学习空间.
    return isLearningSpaceProductRole.value
  })

  /** Learning Space students: homepage sidebar is MindGraph + Learning Space only. */
  const isLearningSpaceStudent = computed(
    () =>
      isAuthenticated.value &&
      authStore.user?.role === 'student' &&
      Boolean(studentLearningClassId.value)
  )

  const showCertificationNav = computed(
    () =>
      featureCertification.value &&
      isAuthenticated.value &&
      !isLearningSpaceStudent.value &&
      (authStore.isTeacher ||
        authStore.isSchoolAdmin ||
        authStore.isSuperAdmin ||
        authStore.isExpert)
  )
  const canAuthorCertification = computed(
    () => featureCertification.value && authStore.canAuthorCourses && isAuthenticated.value
  )

  async function refreshLearningSpaceNav(): Promise<void> {
    await learningSpaceStore.ensureContext(
      featureStudentLearningSpace.value && isAuthenticated.value
    )
  }

  watch(
    [isAuthenticated, featureStudentLearningSpace, () => authStore.user?.role],
    () => {
      void refreshLearningSpaceNav()
    },
    { immediate: true }
  )

  return {
    t,
    router,
    uiStore,
    authStore,
    featureShowcase,
    featureZhihui,
    showZhihuiNav,
    featureLibrary,
    featureVod,
    featureClipTeaching,
    featureSmartResponse,
    featureTeacherUsage,
    featureWorkshopChat,
    showMindmateSeminarSessions,
    featureTraining,
    showTrainingNav,
    showCertificationNav,
    canAuthorCertification,
    canAuthorCourses,
    featureStudentLearningSpace,
    showLearningSpaceNav,
    isLearningSpaceStudent,
    featureMindbot,
    isCollapsed,
    currentMode,
    hasOrganization,
    isAuthenticated,
    isAdminOrManager,
    registrationEnabled,
    isAdmin,
    canAccessZhihui,
    isManagementPanelUser,
    adminNavTabs,
    singleAdminNavTab,
    showcasePendingCount,
    showcaseRejectedCount,
    showManagementPanelSubnav,
    openDirectAdminTab,
    currentAdminTab,
    dataCenterNavViews,
    dataCenterNavExpanded,
    currentDataCenterView,
    navigateDataCenterView,
    toggleDataCenterNav,
    dataCenterSubItemClass,
    managementPanelExpanded,
    navigateAdminTab,
    toggleManagementPanel,
    adminSubItemClass,
    featureDevNavExpanded: featureDevNav.featureDevNavExpanded,
    featureDevNavItems: featureDevNav.featureDevNavItems,
    currentFeatureDevSubtab: featureDevNav.currentFeatureDevSubtab,
    navigateFeatureDevSubtab: featureDevNav.navigateFeatureDevSubtab,
    toggleFeatureDevNav: featureDevNav.toggleFeatureDevNav,
    featureDevSubItemClass: featureDevNav.featureDevSubItemClass,
    thinkingCoinNavExpanded: thinkingCoinNav.thinkingCoinNavExpanded,
    thinkingCoinNavItems: thinkingCoinNav.thinkingCoinNavItems,
    navigateThinkingCoinSubtab: thinkingCoinNav.navigateThinkingCoinSubtab,
    toggleThinkingCoinNav: thinkingCoinNav.toggleThinkingCoinNav,
    thinkingCoinSubItemClass: thinkingCoinNav.thinkingCoinSubItemClass,
    settingsNavExpanded: settingsNav.settingsNavExpanded,
    currentSettingsSubtab: settingsNav.currentSettingsSubtab,
    settingsNavItems: settingsNav.settingsNavItems,
    navigateSettingsSubtab: settingsNav.navigateSettingsSubtab,
    toggleSettingsNav: settingsNav.toggleSettingsNav,
    settingsSubItemClass: settingsNav.settingsSubItemClass,
    canAccessWorkshopChat,
    canAccessMindbot,
    mindMateNavLabel,
    mindMateLabelKey,
    userName,
    userRolePill,
    brandHeaderLayout,
    brandSubtitleKind,
    orgEditionLabel,
    orgEditionParams,
    orgEditionTooltip,
    userAvatar,
    userAvatarSrc,
    showLoginModal,
    showUserSettingsModal,
    userSettingsTab,
    showThinkingCoinsModal,
    thinkingCoinsModalTab,
    thinkingCoinsEligible,
    thinkingCoinsBalance,
    thinkingCoinsBalanceFormatted,
    thinkingCoinEarnTasks,
    refreshThinkingCoinEarnTasks,
    showProductRoadmapModal,
    toggleSidebar,
    setMode,
    openLoginModal,
    openAccountModal,
    openThinkingCoinsModal,
    openThinkingCoinsUpgrade,
    openThinkingCoinsUpgradeSchool,
    openProductRoadmapModal,
    openLanguageSettingsModal,
    handleLogout,
    startNewChat,
    handleLogoClick,
    handleDiagramSelect,
    expandedPanel,
    workshopExpanded,
    trainingExpanded,
    trainingSubItemClass,
    navigateTrainingSub,
    certificationExpanded,
    certificationSubItemClass,
    navigateCertificationSub,
    navItemClass,
    showPanel,
  }
}

export type AppSidebarContext = ReturnType<typeof useAppSidebar>

export const appSidebarInjectionKey: InjectionKey<AppSidebarContext> = Symbol('appSidebar')
