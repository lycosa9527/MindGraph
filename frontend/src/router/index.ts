/**
 * Vue Router Configuration
 */
import { type RouteRecordRaw, createRouter, createWebHistory } from 'vue-router'

import { refreshOfficeEmbedLayout, useMobileDetect } from '@/composables/core/useMobileDetect'
import { consumeTrainingDeckNavigation } from '@/composables/training/trainingDeckNav'
import { canOpenCenterPage, trainingCenterRoutes } from '@/router/trainingCenter'
import { useAuthStore } from '@/stores/auth'
import { useFeatureFlagsStore } from '@/stores/featureFlags'
import { useUIStore } from '@/stores/ui'
import { canSeeMobileOrgManagement } from '@/utils/adminCapabilities'
import { authPageBypassPath, signedInHomePath, siteRootPath } from '@/utils/authRedirect'
import { CANVAS_ENTRY_PATH_KEY } from '@/utils/canvasBackNavigation'
import { certExamLock, isCertExamPath, setCertExamLock } from '@/utils/certificationLock'
import { clientShellLock } from '@/utils/clientShellLock'
import { isCourseShareDocumentPath } from '@/utils/libraryCourseResources'
import {
  isMobileRoutePath,
  pathForLockedClientShell,
  resolveMobileRouteRedirect,
  shouldSkipMobileRouteRedirect,
} from '@/utils/mobileRouteRedirect'
import { isOfficeEmbedDesktop } from '@/utils/officeEmbed'
import { requiredTrainingRedirect } from '@/utils/requiredTrainingGate'
import { userCanAccessWorkshopChat } from '@/utils/workshopAccess'
import {
  clearWorkshopSessionStorage,
  shouldClearWorkshopSessionOnNavigate,
} from '@/utils/workshopSessionStorage'

/** Localized `document.title` via `meta.pageTitle.*` keys. */
function pageTitle(segment: string): { titleKey: string } {
  return { titleKey: `meta.pageTitle.${segment}` }
}

/**
 * Route auth (see `beforeEach`):
 * - `requiresAuth`: guests are sent to `/auth?redirect=…`; expired sessions use the login modal.
 * - `guestOnly`: `/auth` — signed-in users are sent to the gallery, the phone hub, or learning space.
 * - Public main-layout: `/mindmate`, `/library`, …
 */

const routes: RouteRecordRaw[] = [
  // ── Mobile routes (always require auth) ───────────────────────────
  {
    path: '/m',
    name: 'MobileHome',
    component: () => import('@/pages/mobile/MobileHomePage.vue'),
    meta: { requiresAuth: true, layout: 'mobile', ...pageTitle('mindmate') },
  },
  {
    path: '/m/mindmate',
    name: 'MobileMindMate',
    component: () => import('@/pages/mobile/MobileMindMatePage.vue'),
    meta: { requiresAuth: true, layout: 'mobile', ...pageTitle('mindmate') },
  },
  {
    path: '/m/mindgraph',
    name: 'MobileMindGraph',
    component: () => import('@/pages/mobile/MobileMindGraphPage.vue'),
    meta: { requiresAuth: true, layout: 'mobile', ...pageTitle('mindgraph') },
  },
  {
    path: '/m/kitty',
    name: 'MobileKitty',
    component: () => import('@/pages/mobile/MobileKittyPage.vue'),
    meta: { requiresAuth: true, layout: 'mobile', ...pageTitle('kitty') },
  },
  {
    path: '/m/canvas',
    name: 'MobileCanvas',
    component: () => import('@/pages/mobile/MobileCanvasPage.vue'),
    meta: { requiresAuth: true, layout: 'mobile', ...pageTitle('canvas') },
  },
  {
    path: '/m/account',
    name: 'MobileAccount',
    component: () => import('@/pages/mobile/MobileAccountPage.vue'),
    meta: { requiresAuth: true, layout: 'mobile', ...pageTitle('account') },
  },
  {
    path: '/m/orgs',
    name: 'MobileOrgs',
    component: () => import('@/pages/mobile/MobileOrgsPage.vue'),
    meta: { requiresAuth: true, layout: 'mobile', ...pageTitle('orgs') },
  },
  {
    path: '/m/voice-notes',
    name: 'MobileVoiceNotes',
    component: () => import('@/pages/mobile/MobileVoiceNotesPage.vue'),
    meta: { requiresAuth: true, layout: 'mobile', ...pageTitle('voiceNotes') },
  },
  {
    path: '/m/training',
    name: 'MobileTraining',
    component: () => import('@/pages/mobile/MobileTrainingRemotePage.vue'),
    meta: {
      requiresAuth: true,
      requiresTrainingLead: true,
      layout: 'mobile',
      ...pageTitle('training'),
    },
  },

  // ── Desktop routes ────────────────────────────────────────────────
  {
    path: '/smart-response',
    redirect: (to) => ({
      path: '/admin',
      query: { ...to.query, tab: 'feature_dev', subtab: 'smart_response' },
    }),
  },
  {
    path: '/',
    name: 'Main',
    component: () => import('@/pages/RootHome.vue'),
    meta: { layout: 'default', ...pageTitle('default') },
  },
  {
    path: '/mindmate',
    name: 'MindMate',
    component: () => import('@/pages/MindMatePage.vue'),
    meta: { layout: 'main', ...pageTitle('mindmate') },
  },
  {
    path: '/mindmate/seminar',
    name: 'MindmateSeminar',
    component: () => import('@/pages/MindmateSeminarPage.vue'),
    meta: { requiresAuth: true, layout: 'main', ...pageTitle('mindmate') },
  },
  {
    path: '/mindgraph',
    name: 'MindGraph',
    component: () => import('@/pages/MindGraphPage.vue'),
    meta: { requiresAuth: true, layout: 'main', ...pageTitle('mindgraph') },
  },
  {
    path: '/teaching-workspace/:taskId?',
    name: 'TeachingWorkspace',
    component: () => import('@/interactivePages/TeachingWorkspacePage.vue'),
    meta: { requiresAuth: true, layout: 'main', titleKey: 'canvas.web.workspace' },
  },
  {
    path: '/m/teaching-workspace/:taskId?',
    name: 'MobileTeachingWorkspace',
    component: () => import('@/interactivePages/TeachingWorkspacePage.vue'),
    meta: { requiresAuth: true, layout: 'mobile', titleKey: 'canvas.web.workspace' },
  },
  {
    path: '/canvas',
    name: 'Canvas',
    component: () => import('@/pages/CanvasPage.vue'),
    meta: { requiresAuth: true, layout: 'canvas', ...pageTitle('canvas') },
  },
  {
    path: '/l/:token',
    name: 'DiagramShareOpen',
    component: () => import('@/pages/DiagramShareOpenPage.vue'),
    meta: { requiresAuth: true, layout: 'default', ...pageTitle('diagramShare') },
  },
  {
    path: '/training/required',
    name: 'TrainingRequired',
    component: () => import('@/pages/TrainingRequiredPage.vue'),
    meta: {
      requiresAuth: true,
      layout: 'main',
      ...pageTitle('training'),
    },
  },
  {
    path: '/training',
    name: 'Training',
    component: () => import('@/pages/TrainingPage.vue'),
    meta: {
      requiresAuth: true,
      requiresTrainingLead: true,
      layout: 'main',
      ...pageTitle('training'),
    },
  },
  {
    path: '/training/builder',
    name: 'TrainingBuilder',
    component: () => import('@/pages/TrainingBuilderPage.vue'),
    meta: {
      requiresAuth: true,
      requiresCourseAuthor: true,
      layout: 'main',
      ...pageTitle('training'),
    },
  },
  {
    path: '/training/builder/:courseId',
    name: 'TrainingBuilderEditor',
    component: () => import('@/pages/TrainingBuilderEditorPage.vue'),
    meta: {
      requiresAuth: true,
      requiresCourseAuthor: true,
      layout: 'main',
      ...pageTitle('training'),
    },
  },
  {
    path: '/admin/mindbot',
    redirect: (to) => ({
      path: '/admin',
      query: { ...to.query, tab: 'organizations' },
    }),
  },
  {
    path: '/admin',
    name: 'Admin',
    component: () => import('@/pages/AdminPage.vue'),
    meta: {
      requiresAuth: true,
      requiresManagementPanel: true,
      layout: 'main',
      ...pageTitle('admin'),
    },
  },
  {
    path: '/login',
    redirect: (to) => ({ path: '/auth', query: to.query, hash: to.hash }),
  },
  {
    path: '/auth',
    name: 'Auth',
    component: () => import('@/pages/AuthPage.vue'),
    meta: {
      layout: 'auth',
      guestOnly: true,
      authLayoutMinimal: true,
      ...pageTitle('auth'),
    },
  },
  {
    path: '/privacy',
    name: 'Privacy',
    component: () => import('@/pages/PrivacyPage.vue'),
    meta: { layout: 'canvas', ...pageTitle('privacy') },
  },
  {
    path: '/browser-plugin',
    name: 'BrowserPlugin',
    component: () => import('@/pages/BrowserPluginPage.vue'),
    meta: { layout: 'canvas', ...pageTitle('browserPlugin') },
  },
  {
    path: '/privacy/extension',
    redirect: { path: '/privacy', hash: '#browser-extension' },
  },
  {
    path: '/showcase',
    name: 'Showcase',
    component: () => import('@/pages/ShowcasePage.vue'),
    meta: { requiresAuth: true, layout: 'main', ...pageTitle('showcase') },
  },
  {
    path: '/voice-notes',
    name: 'VoiceNotes',
    component: () => import('@/pages/VoiceNotesPage.vue'),
    meta: { requiresAuth: true, layout: 'main', ...pageTitle('voiceNotes') },
  },
  {
    path: '/zhihui',
    name: 'ZhiHui',
    component: () => import('@/pages/ZhiHuiPage.vue'),
    meta: {
      requiresAuth: true,
      requiresAdmin: true,
      layout: 'main',
      ...pageTitle('zhihui'),
    },
  },
  {
    path: '/school-dashboard',
    redirect: (to) => ({
      path: '/admin',
      query: { ...to.query, tab: 'data_center', view: 'school_dashboard' },
    }),
  },
  {
    path: '/learning-space',
    name: 'LearningSpace',
    component: () => import('@/pages/LearningSpacePage.vue'),
    meta: { requiresAuth: true, layout: 'main', ...pageTitle('learningSpace') },
  },
  {
    path: '/m/learning-space',
    name: 'MobileLearningSpace',
    component: () => import('@/pages/LearningSpacePage.vue'),
    meta: { requiresAuth: true, layout: 'mobile', ...pageTitle('learningSpace') },
  },
  ...trainingCenterRoutes,
  {
    path: '/certificate/:number',
    name: 'CertificateVerify',
    component: () => import('@/pages/CertificateVerifyPage.vue'),
    meta: { layout: 'main', ...pageTitle('certificateVerify') },
  },
  {
    path: '/clip-teaching',
    name: 'ClipTeaching',
    component: () => import('@/pages/ClipTeachingListPage.vue'),
    meta: { requiresAuth: true, layout: 'main', ...pageTitle('clipTeaching') },
  },
  {
    path: '/clip-teaching/:id',
    name: 'ClipTeachingLesson',
    component: () => import('@/pages/ClipTeachingPage.vue'),
    meta: { requiresAuth: true, layout: 'main', ...pageTitle('clipTeaching') },
  },
  {
    path: '/clip-teaching/:id/edit',
    name: 'ClipTeachingEditor',
    component: () => import('@/pages/ClipTeachingEditorPage.vue'),
    meta: { requiresAuth: true, layout: 'main', ...pageTitle('clipTeaching') },
  },
  {
    path: '/my-library',
    name: 'MyLibrary',
    component: () => import('@/pages/MyResourceLibraryPage.vue'),
    meta: { requiresAuth: true, layout: 'main', ...pageTitle('myLibrary') },
  },
  {
    path: '/library',
    name: 'Library',
    component: () => import('@/pages/LibraryPage.vue'),
    meta: { layout: 'main', ...pageTitle('library') },
  },
  {
    path: '/library/:id',
    name: 'LibraryViewer',
    component: () => import('@/pages/LibraryViewerPage.vue'),
    meta: { layout: 'main', ...pageTitle('libraryViewer') },
  },
  {
    path: '/library/bookmark/:uuid',
    name: 'LibraryBookmark',
    component: () => import('@/pages/LibraryBookmarkPage.vue'),
    meta: { layout: 'main', requiresAuth: true, ...pageTitle('libraryBookmark') },
  },
  {
    path: '/thinking-coins/upgrade',
    name: 'ThinkingCoinsUpgrade',
    component: () => import('@/pages/ThinkingCoinsUpgradePage.vue'),
    meta: { requiresAuth: true, layout: 'main', ...pageTitle('thinkingCoinsUpgrade') },
  },
  {
    path: '/teacher-usage',
    redirect: (to) => ({
      path: '/admin',
      query: { ...to.query, tab: 'feature_dev', subtab: 'teacher_usage' },
    }),
  },
  {
    path: '/workshop-chat',
    name: 'WorkshopChat',
    component: () => import('@/pages/WorkshopChatPage.vue'),
    meta: {
      requiresAuth: true,
      requiresWorkshopChatAccess: true,
      layout: 'main',
      ...pageTitle('workshopChat'),
    },
  },
  {
    path: '/dashboard',
    redirect: { path: '/admin', query: { tab: 'settings', subtab: 'public_dashboard' } },
  },
  {
    path: '/dashboard/login',
    redirect: { path: '/admin', query: { tab: 'settings', subtab: 'public_dashboard' } },
  },
  {
    path: '/pub-dash',
    redirect: { path: '/admin', query: { tab: 'settings', subtab: 'public_dashboard' } },
  },
  {
    path: '/export-render',
    name: 'ExportRender',
    component: () => import('@/pages/ExportRenderPage.vue'),
    meta: { layout: 'export' },
  },
  {
    path: '/:pathMatch(.*)*',
    name: 'NotFound',
    component: () => import('@/pages/NotFoundPage.vue'),
    meta: { layout: 'default', ...pageTitle('notFound') },
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

// Navigation guards
router.beforeEach(async (to, from) => {
  if (isCourseShareDocumentPath(to.path)) {
    window.location.assign(to.fullPath)
    return false
  }
  if (certExamLock.value && !isCertExamPath(to.path)) {
    return { path: '/certification' }
  }
  if (consumeTrainingDeckNavigation(to.path, to.query.type)) return false
  const authStore = useAuthStore()
  const featureFlagsStore = useFeatureFlagsStore()
  refreshOfficeEmbedLayout(to.query as Record<string, unknown>)
  const { isMobile } = useMobileDetect()

  const fromPath = from.path
  const toPath = to.path
  const fromCanvas = fromPath === '/canvas' || fromPath === '/m/canvas'
  const toCanvas = toPath === '/canvas' || toPath === '/m/canvas'
  if (fromCanvas && !toCanvas) {
    sessionStorage.removeItem(CANVAS_ENTRY_PATH_KEY)
  } else if (toCanvas && !fromCanvas) {
    sessionStorage.setItem(CANVAS_ENTRY_PATH_KEY, fromPath)
  }
  if (
    shouldClearWorkshopSessionOnNavigate(
      fromPath,
      toPath,
      to.query as Record<string, unknown>,
      from.matched.length > 0
    )
  ) {
    clearWorkshopSessionStorage()
  }

  // Landing `/`: guests → auth; signed-in → hub on a phone, gallery (or learning space) on desktop.
  if (to.name === 'Main') {
    const isAuthenticated = await authStore.checkAuth()
    if (!isAuthenticated) {
      return { path: '/auth', query: to.query as Record<string, string> }
    }
    return {
      path: siteRootPath(authStore.user?.role, isMobile.value),
      query: to.query as Record<string, string>,
    }
  }

  if (to.name === 'Admin' && to.query.tab === 'mindbot') {
    return {
      path: '/admin',
      query: { ...to.query, tab: 'organizations' },
    }
  }

  if (to.name === 'Admin' && to.query.tab === 'dashboard') {
    return {
      path: '/admin',
      query: { ...to.query, tab: 'data_center', view: 'operations' },
    }
  }

  // A desktop lock stays off /m. Word add-in stays on the desktop shell too.
  if (
    isMobileRoutePath(to.path) &&
    (clientShellLock.value === 'desktop' || isOfficeEmbedDesktop())
  ) {
    const desktopPath = pathForLockedClientShell(to.path, 'desktop')
    if (desktopPath && desktopPath !== to.path) {
      return { path: desktopPath, query: to.query, hash: to.hash }
    }
  }

  // Auto-redirect mobile users to /m/* routes (skip for auth, export, dashboard pages)
  const skipMobileRedirect = shouldSkipMobileRouteRedirect(to.path)

  if (isMobile.value && !skipMobileRedirect) {
    if (to.path === '/training') {
      await featureFlagsStore.fetchFlags()
      if (!authStore.user) {
        await authStore.checkAuth()
      }
      const isTrainingLead = featureFlagsStore.getFeatureTraining() && authStore.isPlatformLevel
      return {
        path: resolveMobileRouteRedirect(to.path, { isTrainingLead }),
        query: to.query as Record<string, string>,
      }
    }
    const mobilePath = resolveMobileRouteRedirect(to.path)
    return { path: mobilePath, query: to.query, hash: to.hash }
  }

  // Fetch feature flags if needed (for router guard - doesn't use vue-query)
  // Any `main` layout route needs flags for the sidebar. Canvas needs flags for
  // gated chrome. `/export-render` uses the export layout and always paints v2.
  const needsFeatureFlags =
    Boolean(to.meta.requiresFeatureFlag) ||
    to.meta.layout === 'main' ||
    to.meta.layout === 'canvas' ||
    to.name === 'MobileCanvas' ||
    to.name === 'MobileLearningSpace' ||
    to.name === 'LearningSpace'
  if (needsFeatureFlags) {
    await featureFlagsStore.fetchFlags()
  }

  // Check authentication status - only for protected routes
  // checkAuth() is smart: it uses cached user if available, only makes API call if needed
  if (to.meta.requiresAuth) {
    const hadUserBeforeCheck = !!authStore.user || !!sessionStorage.getItem('auth_user')

    const isAuthenticated = await authStore.checkAuth()
    if (!isAuthenticated) {
      // A persisted lock must not redirect sign-in back to the protected exam.
      // After sign-in the exam page restores the lock from the server's open sitting.
      if (certExamLock.value) setCertExamLock(false)
      if (hadUserBeforeCheck && to.name !== 'Auth') {
        authStore.handleTokenExpired(undefined, to.fullPath)
        return false
      }
      return { path: '/auth', query: { redirect: to.fullPath } }
    }
    await featureFlagsStore.fetchFlags()
    if (featureFlagsStore.getFeatureTraining() && !certExamLock.value) {
      const required = await requiredTrainingRedirect(to.path, authStore.user?.id)
      if (required) return required
    }
  }

  if (
    (to.name === 'TeachingWorkspace' || to.name === 'MobileTeachingWorkspace') &&
    authStore.user?.role === 'student'
  ) {
    return { path: signedInHomePath(authStore.user.role, isMobile.value) }
  }

  if (to.name === 'MobileOrgs') {
    await authStore.loadAdminCapabilities()
    if (
      !canSeeMobileOrgManagement(
        authStore.adminCapabilitiesPayload,
        authStore.adminCapabilitiesLoaded
      )
    ) {
      return { path: '/m' }
    }
  }

  const needsAdminCapabilities =
    Boolean(to.meta.requiresManagementPanel) ||
    Boolean(to.meta.requiresAdmin) ||
    Boolean(to.meta.requiresAdminOrManager)

  if (needsAdminCapabilities && authStore.isAuthenticated) {
    await authStore.loadAdminCapabilities({ force: true })
  }

  // Check management panel access
  if (to.meta.requiresManagementPanel && !authStore.isManagementPanelUser) {
    return { name: 'MindMate' }
  }

  if (to.meta.requiresTrainingLead) {
    await featureFlagsStore.fetchFlags()
    if (!featureFlagsStore.getFeatureTraining() || !authStore.isPlatformLevel) {
      if (to.path.startsWith('/m/')) {
        return { path: '/m' }
      }
      return { name: 'MindMate' }
    }
  }

  if (to.meta.requiresCourseAuthor) {
    await featureFlagsStore.fetchFlags()
    if (!featureFlagsStore.getFeatureTraining() || !authStore.canAuthorCourses) {
      return { name: 'MindMate' }
    }
  }

  if (to.meta.requiresCertification) {
    await featureFlagsStore.fetchFlags()
    if (
      !featureFlagsStore.getFeatureCertification() ||
      !canOpenCenterPage(authStore, to.meta.centerAccess)
    ) {
      setCertExamLock(false)
      return { name: 'MindMate' }
    }
  }

  // Check admin access (admin-only, not managers)
  if (to.meta.requiresAdmin && !authStore.isAdmin) {
    return { name: 'MindMate' }
  }

  // Check admin or manager access (school dashboard)
  if (to.meta.requiresAdminOrManager && !authStore.isAdminOrManager) {
    return { name: 'MindMate' }
  }

  if (to.name === 'MindmateSeminar') {
    const collabCode = to.query.code
    if (typeof collabCode !== 'string' || !collabCode.trim()) {
      return { name: 'MindMate' }
    }
  }
  if (to.meta.requiresWorkshopChatAccess) {
    if (!featureFlagsStore.getFeatureWorkshopChat()) {
      return { name: 'MindMate' }
    }
    const previewIds = featureFlagsStore.getWorkshopChatPreviewOrgIds()
    const accessMap = featureFlagsStore.flags?.feature_org_access ?? {}
    const workshopEntry = accessMap.feature_workshop_chat
    if (
      !userCanAccessWorkshopChat(
        authStore.isAdmin,
        authStore.user?.schoolId,
        authStore.user?.id,
        previewIds,
        workshopEntry
      )
    ) {
      return { name: 'MindMate' }
    }
  }

  // Check organization membership for school zone
  if (to.meta.requiresOrganization && !authStore.user?.schoolId) {
    return { name: 'MindMate' }
  }

  // Check feature flags
  if (to.path.startsWith('/clip-teaching')) {
    if (
      !featureFlagsStore.getFeatureClipTeaching() ||
      !authStore.user?.schoolId ||
      authStore.user.role === 'student'
    ) {
      return { name: 'MindMate' }
    }
    if (to.name === 'ClipTeachingEditor' && !authStore.isSchoolAdmin) {
      return { name: 'ClipTeachingLesson', params: { id: to.params.id } }
    }
  }
  if (to.name === 'Showcase' && !featureFlagsStore.getFeatureShowcase()) {
    return { name: 'MindMate' }
  }
  if (to.name === 'ZhiHui' && !featureFlagsStore.getFeatureZhihui()) {
    return { name: 'MindMate' }
  }
  if (
    (to.name === 'LearningSpace' || to.name === 'MobileLearningSpace') &&
    !featureFlagsStore.getFeatureStudentLearningSpace()
  ) {
    // Students are Learning Space accounts; do not bounce them to MindMate when the
    // flag cache is still empty/stale. Teachers/others still need the feature on —
    // but only after flags actually loaded (failed fetch defaults to all-off).
    if (authStore.user?.role !== 'student' && featureFlagsStore.hasLiveFeatureFlags()) {
      return isMobile.value ? { path: '/m' } : { name: 'MindMate' }
    }
  }
  if (to.name === 'Library' && !featureFlagsStore.getFeatureLibrary()) {
    return { name: 'MindMate' }
  }
  if (to.name === 'ThinkingCoinsUpgrade') {
    if (!featureFlagsStore.flags?.feature_thinking_coins) {
      return { name: 'MindMate' }
    }
    if (authStore.user?.thinkingCoins?.eligible !== true) {
      return { name: 'MindMate' }
    }
  }
  // Guest-only routes (/auth; /login redirects to /auth): confirm session, then app home
  if (to.meta.guestOnly) {
    const isAuthenticated = await authStore.checkAuth()
    if (isAuthenticated) {
      const trainingAuth = to.name === 'Auth' && String(to.query.training || '') === '1'
      if (!trainingAuth) {
        return {
          path: authPageBypassPath(authStore.user?.role, isMobile.value),
        }
      }
    }
    if (to.name === 'Auth') {
      useUIStore().syncGuestLocaleFromBrowser()
    }
  }
})

export default router
