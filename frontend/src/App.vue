<script setup lang="ts">
/**
 * MindGraph App Component
 * Handles dynamic layout switching based on route meta
 */
import { computed, defineAsyncComponent, onMounted, onUnmounted, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { storeToRefs } from 'pinia'

import { ElConfigProvider } from 'element-plus/es/components/config-provider/index.mjs'
import 'element-plus/es/components/config-provider/style/css'
import type { Language } from 'element-plus/es/locale'

import ThinkingCoinInsufficientHost from '@/components/auth/ThinkingCoinInsufficientHost.vue'
import { useAdminAccess } from '@/composables/admin/useAdminAccess'
import { useAdminEventBus } from '@/composables/admin/useAdminEventBus'
import { useOAuthRouteFeedback } from '@/composables/auth/useOAuthRouteFeedback'
import { eventBus } from '@/composables/core/useEventBus'
import { useLanguage } from '@/composables/core/useLanguage'
import { useLockedClientShellRoute } from '@/composables/core/useLockedClientShellRoute'
import { useMobileDetect } from '@/composables/core/useMobileDetect'
import { useNotifications } from '@/composables/core/useNotifications'
import { useKittyDesktopActionPoll } from '@/composables/kitty/useKittyDesktopActionPoll'
import { useSlideRemoteDesktopPoll } from '@/composables/mindMap/useSlideRemoteDesktopPoll'
import { installMindmateSeminarLiveSession } from '@/composables/mindmate/mindmateSeminarLiveSession'
import {
  quickAccessRemoteHidden,
  useQuickAccessRemoteAccount,
} from '@/composables/sidebar/useQuickAccessRemote'
import { useGlassesCourseSync } from '@/composables/training/useGlassesSlidePlay'
import { useTrainingFollow } from '@/composables/training/useTrainingFollow'
import { useTrainingSessionEngine } from '@/composables/training/useTrainingSessionEngine'
import { privacyPageUiCode } from '@/composables/usePrivacyPageLocale'
import { isMobileAppPath } from '@/composables/voiceNotes/mobileVoiceNotesFinish'
import { ensureFontsForLanguageCode } from '@/fonts/promptLanguageFonts'
import { syncI18nLocale } from '@/i18n'
import { loadElementPlusLocale } from '@/i18n/elementPlusLocale'
import { isRtlUiLocale } from '@/i18n/locales'
import { useAuthStore } from '@/stores/auth'
import { useFeatureFlagsStore } from '@/stores/featureFlags'
import { useLiveTranslationStore } from '@/stores/liveTranslation'
import { useUIStore } from '@/stores/ui'
import { isGuestAuthPath, resolvePostAuthPath, signedInHomePath } from '@/utils/authRedirect'
import { certExamLock } from '@/utils/certificationLock'
import { isMindgraphHeadlessExportSurface } from '@/utils/headlessExportSession'
import { privacyPageDocumentTitle, privacyPageHtmlLang } from '@/utils/privacyPageLocale'
import { isAdminPublicDashboardRoute } from '@/utils/publicDashboardRoute'
import type { SchoolExpiredInfo } from '@/utils/schoolExpiredLockout'
import { schoolSsoLockForced } from '@/utils/schoolSsoLockout'
import { PLATFORM_USER_ROLES } from '@/utils/userRoleDisplay'
import {
  shouldShowTestServerBannerOnVisit,
  shouldShowTestServerWatermark,
} from '@/utils/testServerBanner'

const notify = useNotifications()
const { isMobile } = useMobileDetect()

useLockedClientShellRoute()
useKittyDesktopActionPoll()
useSlideRemoteDesktopPoll()
useQuickAccessRemoteAccount()
useTrainingFollow()
useTrainingSessionEngine()
useGlassesCourseSync()

const UserSettingsModal = defineAsyncComponent(
  () => import('@/components/settings/UserSettingsModal.vue')
)
const SessionExpiredAuthCard = defineAsyncComponent(
  () => import('@/components/auth/SessionExpiredAuthCard.vue')
)
const CanvasLiveSubtitleOverlay = defineAsyncComponent(
  () => import('@/components/canvas/CanvasLiveSubtitleOverlay.vue')
)
const VoiceNotesFab = defineAsyncComponent(
  () => import('@/components/voiceNotes/VoiceNotesFab.vue')
)
const QuickAccessRemote = defineAsyncComponent(
  () => import('@/components/sidebar/QuickAccessRemote.vue')
)
const FloatingAccountMenu = defineAsyncComponent(
  () => import('@/components/sidebar/FloatingAccountMenu.vue')
)
const VoiceNotesModal = defineAsyncComponent(
  () => import('@/components/voiceNotes/VoiceNotesModal.vue')
)
const TrainingBanner = defineAsyncComponent(
  () => import('@/components/training/TrainingBanner.vue')
)
const TrainingCourseDownload = defineAsyncComponent(
  () => import('@/components/training/TrainingCourseDownload.vue')
)
const TrainingFriendsRail = defineAsyncComponent(
  () => import('@/components/training/TrainingFriendsRail.vue')
)
const TrainingLessonOverlay = defineAsyncComponent(
  () => import('@/components/training/TrainingLessonOverlay.vue')
)
const TrainingClassStage = defineAsyncComponent(
  () => import('@/components/training/TrainingClassStage.vue')
)
const TrainingRoomOverlay = defineAsyncComponent(
  () => import('@/components/training/TrainingRoomOverlay.vue')
)
const TrainingInteractCanvasBar = defineAsyncComponent(
  () => import('@/components/training/TrainingInteractCanvasBar.vue')
)
const TrainingFocusRing = defineAsyncComponent(
  () => import('@/components/training/TrainingFocusRing.vue')
)
const TrainingNotesBar = defineAsyncComponent(
  () => import('@/components/training/TrainingNotesBar.vue')
)
const TrainingInstructorPad = defineAsyncComponent(
  () => import('@/components/training/TrainingInstructorPad.vue')
)
const ChatMessageToast = defineAsyncComponent(
  () => import('@/components/common/ChatMessageToast.vue')
)
const WorkshopChatWsHost = defineAsyncComponent(
  () => import('@/components/workshop-chat/WorkshopChatWsHost.vue')
)
const GeoLiteNotification = defineAsyncComponent(
  () => import('@/components/common/GeoLiteNotification.vue')
)
const VersionNotification = defineAsyncComponent(
  () => import('@/components/common/VersionNotification.vue')
)
const SchoolSsoLockOverlay = defineAsyncComponent(
  () => import('@/components/auth/SchoolSsoLockOverlay.vue')
)
const BrowserLocaleHintDialog = defineAsyncComponent(
  () => import('@/components/settings/BrowserLocaleHintDialog.vue')
)
const SwissWarningModal = defineAsyncComponent(
  () => import('@/components/common/SwissWarningModal.vue')
)
const SwissGlassConfirmHost = defineAsyncComponent(
  () => import('@/components/common/SwissGlassConfirmHost.vue')
)
const SwissGlassPromptHost = defineAsyncComponent(
  () => import('@/components/common/SwissGlassPromptHost.vue')
)
const TestServerWatermark = defineAsyncComponent(
  () => import('@/components/common/TestServerWatermark.vue')
)

const route = useRoute()
const router = useRouter()
const uiStore = useUIStore()
const authStore = useAuthStore()
const { canViewSettingsSubtab } = useAdminAccess()
const { on: onAdminEvent } = useAdminEventBus('App')
const { t } = useLanguage()

onAdminEvent('admin:mutation_completed', ({ domain, entityId }) => {
  if (domain !== 'organizations' || entityId == null || !authStore.user?.schoolId) {
    return
  }
  if (authStore.user.schoolId === String(entityId)) {
    void authStore.refreshUserProfile({ bypassThrottle: true })
  }
})
const liveTranslationStore = useLiveTranslationStore()
const {
  enabled: translationEnabled,
  connecting: translationConnecting,
  committedLines: translationCommittedLines,
  interimText: translationInterimText,
} = storeToRefs(liveTranslationStore)
/**
 * Build a stable-ID window of the last 2 committed lines.
 * The ID equals the item's global index in committedLines, so Vue's
 * TransitionGroup can track each sentence across renders without
 * re-entering elements that are still visible.
 */
const MAX_VISIBLE_COMMITTED = 2
const translationDisplayLines = computed(() => {
  const all = translationCommittedLines.value
  const start = Math.max(0, all.length - MAX_VISIBLE_COMMITTED)
  return all.slice(start).map((text, i) => ({ id: start + i, text }))
})
const translationLive = translationInterimText

const elLocale = shallowRef<Language | undefined>(undefined)

const showBrowserLocaleHint = ref(false)
const showAccountInfo = ref(false)
const bayiNameToastSent = ref(false)

const showSchoolSsoLock = computed(() => {
  const user = authStore.user
  if (!user) {
    return false
  }
  if ((PLATFORM_USER_ROLES as readonly string[]).includes(user.role)) {
    return false
  }
  return user.ssoLocked === true || schoolSsoLockForced.value
})

// Open only after /me. A cached profile must not show this once a name exists.
// Closing does not clear the flag, so the next 小致 jump opens it again.
watch(
  () =>
    authStore.isAuthSessionVerified &&
    authStore.user?.needsDisplayName === true &&
    !isMindgraphHeadlessExportSurface(route.path) &&
    !showSchoolSsoLock.value,
  (needsName) => {
    if (!needsName) {
      showAccountInfo.value = false
      return
    }
    showAccountInfo.value = true
    if (!bayiNameToastSent.value) {
      bayiNameToastSent.value = true
      notify.infoKey('auth.bayiNamePrompt.toast', 8000)
    }
  },
  { immediate: true }
)
/** Visibility for SwissWarningModal (@/components/common/SwissWarningModal.vue). */
const showSwissWarning = ref(false)
const showSchoolExpired = ref(false)
const schoolExpiredSchool = ref('')
const schoolExpiredDate = ref('')
const showTestServerWatermark = ref(false)
const showTestServerWatermarkOnPage = computed(() =>
  shouldShowTestServerWatermark(
    showTestServerWatermark.value,
    window.location.hostname,
    import.meta.env.DEV
  )
)
/** Login succeeded before feature flags finished loading. */
const pendingLoginBanner = ref(false)
const testServerFlagsReady = ref(false)

const schoolExpiredHost = computed(() => {
  const school = schoolExpiredSchool.value.trim()
  const ended = schoolExpiredDate.value.trim()
  if (school && ended) {
    return t('app.schoolExpired.host', { school, date: ended })
  }
  return school || ended
})

function openSwissWarningModal(): void {
  if (showSchoolExpired.value) {
    return
  }
  showSwissWarning.value = true
}

function onSchoolExpired(info: SchoolExpiredInfo): void {
  schoolExpiredSchool.value = info.schoolName
  schoolExpiredDate.value = info.expiresAt
  showSwissWarning.value = false
  showSchoolExpired.value = true
}

function onSchoolExpiredConfirm(): void {
  if (authStore.user) {
    void authStore.logout()
  }
}

function onAuthLoginSuccess(): void {
  if (!testServerFlagsReady.value) {
    pendingLoginBanner.value = true
    return
  }
  if (showTestServerWatermark.value) {
    openSwissWarningModal()
  }
}

eventBus.on('auth:login_success', onAuthLoginSuccess)
eventBus.on('auth:school_expired', onSchoolExpired)
useOAuthRouteFeedback()

watch(
  () => route.path,
  (path) => {
    if (!showTestServerWatermark.value || !isGuestAuthPath(path)) {
      return
    }
    openSwissWarningModal()
  }
)

async function syncElementPlusLocale(): Promise<void> {
  elLocale.value = await loadElementPlusLocale(uiStore.language)
}

watch(
  () => uiStore.language,
  () => {
    void syncElementPlusLocale()
  },
  { immediate: true }
)

watch(
  () => [uiStore.bilingualUiEnabled, uiStore.presenterUiLocale] as const,
  ([enabled, presenter]) => {
    if (enabled) {
      void ensureFontsForLanguageCode(presenter)
    }
  },
  { immediate: true }
)

watch(
  () => route.meta.layout,
  (layout) => {
    if (layout === 'mobile' && showBrowserLocaleHint.value) {
      showBrowserLocaleHint.value = false
    }
  }
)

watch(
  () => uiStore.promptLanguage,
  async (code) => {
    await ensureFontsForLanguageCode(code)
  },
  { immediate: true }
)

const layouts = {
  default: defineAsyncComponent(() => import('@/layouts/DefaultLayout.vue')),
  editor: defineAsyncComponent(() => import('@/layouts/EditorLayout.vue')),
  auth: defineAsyncComponent(() => import('@/layouts/AuthLayout.vue')),
  main: defineAsyncComponent(() => import('@/layouts/MainLayout.vue')),
  canvas: defineAsyncComponent(() => import('@/layouts/CanvasLayout.vue')),
  export: defineAsyncComponent(() => import('@/layouts/ExportLayout.vue')),
  mobile: defineAsyncComponent(() => import('@/layouts/MobileLayout.vue')),
}

const currentLayout = computed(() => {
  const layoutName = (route.meta.layout as keyof typeof layouts) || 'default'
  return layouts[layoutName] || layouts.default
})

const headlessExportSurface = computed(() => isMindgraphHeadlessExportSurface(route.path))

const showQuickAccessRemote = computed(
  () =>
    authStore.isAuthenticated &&
    !quickAccessRemoteHidden.value &&
    route.meta.layout !== 'mobile' &&
    !isMobileAppPath(route.path) &&
    route.path !== '/export-render' &&
    route.path !== '/browser-plugin' &&
    route.name !== 'ClipTeachingLesson' &&
    route.name !== 'ClipTeachingEditor' &&
    !isMindgraphHeadlessExportSurface(route.path)
)

/** Main sidebar is mounted. Collapse hides that whole group, including the account chip. */
const sidebarGroupMounted = computed(
  () =>
    route.meta.layout === 'main' &&
    !(isAdminPublicDashboardRoute(route) && canViewSettingsSubtab('public_dashboard'))
)

/** Account chip only where the sidebar is not mounted. Canvas has none. */
const showFloatingAccountMenu = computed(
  () =>
    authStore.isAuthenticated &&
    !isMindgraphHeadlessExportSurface(route.path) &&
    route.path !== '/export-render' &&
    route.path !== '/privacy' &&
    route.meta.layout !== 'canvas' &&
    route.meta.layout !== 'mobile' &&
    route.meta.layout !== 'auth' &&
    route.meta.layout !== 'default' &&
    !isMobileAppPath(route.path) &&
    !sidebarGroupMounted.value
)

watch(
  () => uiStore.isDark,
  (isDark) => {
    document.documentElement.classList.toggle('dark', isDark)
  },
  { immediate: true }
)

watch(
  () =>
    [
      route.meta.titleKey,
      uiStore.language,
      route.name,
      route.query.tab,
      route.query.subtab,
      privacyPageUiCode.value,
    ] as const,
  () => {
    if (route.name === 'Privacy') {
      document.title = privacyPageDocumentTitle(privacyPageUiCode.value)
      document.documentElement.lang = privacyPageHtmlLang(privacyPageUiCode.value)
      document.documentElement.dir = 'ltr'
      return
    }
    const raw = isAdminPublicDashboardRoute(route)
      ? 'meta.pageTitle.publicDashboard'
      : route.meta.titleKey
    const key = typeof raw === 'string' && raw.length > 0 ? raw : 'meta.pageTitle.default'
    const page = t(key)
    const brand = t('app.brandName')
    if (route.name === 'Auth') {
      document.title = `MindGraph · ${brand}`
    } else {
      document.title = page === key ? brand : `${page} · ${brand}`
    }
    document.documentElement.dir = isRtlUiLocale(uiStore.language) ? 'rtl' : 'ltr'
  },
  { immediate: true }
)

function handleSessionExpiredLoginSuccess() {
  document.body.style.overflow = ''

  authStore.closeSessionExpiredModal()

  const rawRedirect = authStore.getAndClearPendingRedirect()

  if (rawRedirect) {
    const target = resolvePostAuthPath(authStore.user?.role, rawRedirect, isMobile.value)
    router.push(target).catch(() => {
      router.replace(target).catch(() => {
        window.location.href = target
      })
    })
  } else if (authStore.user?.role === 'student') {
    const studentHome = signedInHomePath('student', isMobile.value)
    router.push(studentHome).catch(() => {
      window.location.href = studentHome
    })
  } else {
    const currentPath = router.currentRoute.value.fullPath
    router.replace(currentPath).catch(() => {
      window.location.reload()
    })
  }
}

onMounted(async () => {
  if (headlessExportSurface.value) {
    testServerFlagsReady.value = true
    return
  }

  if (!isGuestAuthPath(route.path)) {
    await Promise.all([
      authStore.checkAuth().catch(() => false),
      authStore.loadPublicAuthConfig().catch(() => undefined),
    ])
  }
  installMindmateSeminarLiveSession()

  // Re-align vue-i18n with Pinia after auth (profile may no-op setLanguage when
  // the code is unchanged, leaving a prior HMR desync unrepaired).
  await syncI18nLocale(uiStore.language).catch(() => undefined)

  const featureFlagsStore = useFeatureFlagsStore()
  try {
    await featureFlagsStore.fetchFlags()
    if (featureFlagsStore.getFeatureTestServerBanner()) {
      showTestServerWatermark.value = true
      if (pendingLoginBanner.value || shouldShowTestServerBannerOnVisit(route.path)) {
        openSwissWarningModal()
      }
    }
  } catch {
    // Banner is best-effort; do not block app boot if flags fail.
  } finally {
    testServerFlagsReady.value = true
    pendingLoginBanner.value = false
  }

  const onGuestAuthPage = isGuestAuthPath(route.path)

  if (!onGuestAuthPage) {
    setTimeout(() => {
      notify.infoKey('app.aiDisclaimer')
    }, 500)
  }

  setTimeout(() => {
    if (
      uiStore.browserLocaleHintDismissed ||
      uiStore.uiLanguageExplicit ||
      uiStore.language !== 'zh'
    ) {
      return
    }
    const current = router.currentRoute.value
    if (onGuestAuthPage || isGuestAuthPath(current.path)) {
      return
    }
    if (current.meta.layout === 'mobile' || current.path.startsWith('/m')) {
      return
    }
    const nav = typeof navigator !== 'undefined' ? navigator.language.toLowerCase() : ''
    if (nav.startsWith('en') || nav.startsWith('az') || nav.startsWith('th')) {
      showBrowserLocaleHint.value = true
    }
  }, 800)
})

onUnmounted(() => {
  eventBus.off('auth:login_success', onAuthLoginSuccess)
})
</script>

<template>
  <ElConfigProvider :locale="elLocale">
    <component :is="currentLayout">
      <router-view v-slot="{ Component }">
        <transition
          :name="headlessExportSurface ? undefined : 'fade'"
          mode="out-in"
        >
          <component
            :is="Component"
            :key="route.meta.viewKey ?? route.path"
          />
        </transition>
      </router-view>
    </component>

    <template v-if="!headlessExportSurface">
      <VersionNotification />

      <GeoLiteNotification />

      <ChatMessageToast v-if="!showSchoolSsoLock" />
      <ThinkingCoinInsufficientHost v-if="!showSchoolSsoLock" />
      <WorkshopChatWsHost v-if="!showSchoolSsoLock" />

      <SessionExpiredAuthCard
        :visible="authStore.showSessionExpiredModal"
        @success="handleSessionExpiredLoginSuccess"
      />

      <UserSettingsModal
        v-if="showAccountInfo && !showSchoolSsoLock"
        v-model:visible="showAccountInfo"
        initial-tab="account"
      />

      <BrowserLocaleHintDialog v-model="showBrowserLocaleHint" />

      <!-- SwissWarningModal: reusable Swiss Design warning chrome; see component file header. -->
      <SchoolSsoLockOverlay v-if="showSchoolSsoLock" />
      <SwissWarningModal v-model="showSwissWarning" />
      <SwissWarningModal
        v-model="showSchoolExpired"
        :badge="t('app.schoolExpired.badge')"
        :env-label="t('app.schoolExpired.env')"
        :title="t('app.schoolExpired.title')"
        :body="t('app.schoolExpired.body')"
        :host="schoolExpiredHost"
        :confirm-label="
          authStore.user ? t('app.schoolExpired.signOut') : t('app.schoolExpired.acknowledge')
        "
        :show-jump="false"
        :count-test-server-day="false"
        @confirm="onSchoolExpiredConfirm"
      />

      <TestServerWatermark v-if="showTestServerWatermarkOnPage" />

      <CanvasLiveSubtitleOverlay
        :visible="translationEnabled || translationConnecting"
        :lines="translationDisplayLines"
        :live="translationLive"
      />
    </template>

    <template v-if="!certExamLock && !headlessExportSurface && !showSchoolSsoLock">
      <VoiceNotesFab />
      <QuickAccessRemote v-if="showQuickAccessRemote" />
      <FloatingAccountMenu v-if="showFloatingAccountMenu" />
      <VoiceNotesModal />
      <SwissGlassConfirmHost />
      <SwissGlassPromptHost />
      <TrainingBanner />
      <TrainingCourseDownload />
      <TrainingFriendsRail />
      <TrainingLessonOverlay />
      <TrainingClassStage />
      <TrainingRoomOverlay />
      <TrainingInteractCanvasBar />
      <TrainingNotesBar />
      <TrainingInstructorPad />
      <TrainingFocusRing />
    </template>
  </ElConfigProvider>
</template>

<style>
/* Global styles */
html,
body {
  margin: 0;
  padding: 0;
  height: 100%;
  font-family:
    'Inter',
    system-ui,
    -apple-system,
    sans-serif;
}

#app {
  height: 100%;
}

/* Page transition */
.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.2s ease;
}

.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}

/* Dark mode support */
.dark {
  color-scheme: dark;
}
</style>
