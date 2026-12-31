import { type App, createApp, h, nextTick, provide, reactive } from 'vue'

import { afterEach, assert, beforeEach, describe, expect, it, vi } from 'vitest'

import I18nText from '@/components/common/I18nText.vue'
import I18nTooltip from '@/components/common/I18nTooltip.vue'
import AppSidebarNav from '@/components/sidebar/AppSidebarNav.vue'
import { appSidebarInjectionKey, useAppSidebar } from '@/composables/sidebar/useAppSidebar'
import MobileHomePage from '@/pages/mobile/MobileHomePage.vue'
import router from '@/router'
import { teacherRouter } from '@/teacher/router'
import * as teacherRuntime from '@/teacher/runtime'
import { pathForLockedClientShell } from '@/utils/mobileRouteRedirect'

const auth = reactive({
  user: null as { role: string } | null,
  get isAuthenticated() {
    return this.user !== null
  },
  checkAuth: async (): Promise<boolean> => auth.isAuthenticated,
  loadAdminCapabilities: vi.fn(),
})
const ui = reactive({ sidebarCollapsed: false, syncGuestLocaleFromBrowser: vi.fn() })
const mobile = { value: false }
const flags = {
  flags: {
    feature_ai_course_resource: false,
    feature_student_learning_space: false,
    feature_teaching_workspace: true,
  },
  fetchFlags: vi.fn(),
  getFeatureTraining: () => false,
  getFeatureStudentLearningSpace: () => false,
  getFeatureTeachingWorkspace: () => flags.flags.feature_teaching_workspace,
}

vi.mock('@/stores/auth', () => ({ useAuthStore: () => auth }))
vi.mock('@/stores/ui', () => ({ useUIStore: () => ui }))
vi.mock('@/stores/featureFlags', () => ({ useFeatureFlagsStore: () => flags }))
vi.mock('@/stores', () => ({ useAuthStore: () => auth, useFeatureFlagsStore: () => flags }))
vi.mock('@/stores/training', () => ({ useTrainingStore: () => ({}) }))
vi.mock('@/stores/learningSpace', () => ({
  useLearningSpaceStore: () => ({ ensureContext: vi.fn() }),
}))
vi.mock('@/stores/mindmate', () => ({ useMindMateStore: () => ({}) }))
vi.mock('@/utils/mindmateSeminarLibrarySave', () => ({ focusPersonalMindmateThread: vi.fn() }))
vi.mock('@/composables/core/useMobileDetect', () => ({
  refreshOfficeEmbedLayout: vi.fn(),
  useMobileDetect: () => ({ isMobile: mobile }),
}))
vi.mock('@/composables/core/useLanguage', () => ({
  useLanguage: () => ({ t: (key: string) => key }),
}))
vi.mock('@tanstack/vue-query', () => ({ useQuery: () => ({}) }))
vi.mock('@/composables/sidebar/useSyncMindmateConversations', () => ({
  useSyncMindmateConversations: vi.fn(),
}))
vi.mock('@/composables/mindmate/useSeminarUnreadSummary', () => ({
  useSeminarUnreadSummary: () => ({ seminarUnreadTotal: { value: 0 } }),
}))
vi.mock('@/composables/training/useTrainingRemoteSync', () => ({ useTrainingRemoteSync: vi.fn() }))
vi.mock('@/components/sidebar/SidebarRecentHistory.vue', () => ({
  default: {
    props: ['showTasks'],
    template: '<div v-if="showTasks" data-task-history />',
  },
}))
vi.mock('@/components/common/I18nTooltip.vue', () => ({
  default: { template: '<div><slot /></div>' },
}))
vi.mock('@/components/common/I18nText.vue', () => ({
  default: { props: ['k'], template: '<span>{{ k }}</span>' },
}))
vi.mock('@/pages/MindGraphPage.vue', () => ({ default: {} }))
vi.mock('@/pages/LearningSpacePage.vue', () => ({ default: {} }))
vi.mock('@/pages/AuthPage.vue', () => ({ default: {} }))
vi.mock('@/interactivePages/TeachingWorkspacePage.vue', () => ({ default: {} }))

let app: App | undefined
const host = document.createElement('div')
const selector = 'button[aria-label="canvas.web.workspace"]'

function mountSidebar() {
  app = createApp({
    setup() {
      provide(appSidebarInjectionKey, useAppSidebar())
      return () => h(AppSidebarNav)
    },
  })
  app.component('ElTooltip', I18nTooltip)
  app.use(router).mount(host)
}

beforeEach(async () => {
  auth.user = { role: 'teacher' }
  mobile.value = false
  ui.sidebarCollapsed = false
  flags.flags.feature_teaching_workspace = true
  await router.push('/mindgraph')
})

afterEach(() => {
  app?.unmount()
  app = undefined
})

describe('AI Teaching Workspace navigation', () => {
  it('hides the workspace when FEATURE_TEACHING_WORKSPACE is off', async () => {
    flags.flags.feature_teaching_workspace = false
    mountSidebar()
    expect(host.querySelector(selector)).toBeNull()
    expect(host.querySelector('[data-task-history]')).toBeNull()
    await router.push('/teaching-workspace/task-1')
    expect(router.currentRoute.value.path).toBe('/mindgraph')
  })

  it('opens from the sidebar with course resources disabled and stays active when collapsed', async () => {
    mountSidebar()
    const button = host.querySelector<HTMLButtonElement>(selector)
    assert.isNotNull(button)
    expect(host.querySelector('[data-task-history]')).not.toBeNull()
    expect(button.textContent).toContain('canvas.web.workspace')
    expect(button.classList.contains('is-active')).toBe(false)
    button.click()
    await vi.waitFor(() => expect(router.currentRoute.value.name).toBe('TeachingWorkspace'))
    expect(router.currentRoute.value).toMatchObject({
      path: '/teaching-workspace',
      meta: { requiresAuth: true, layout: 'main', titleKey: 'canvas.web.workspace' },
    })
    ui.sidebarCollapsed = true
    await nextTick()
    expect(button.classList.contains('nav-item--collapsed')).toBe(true)
    expect(button.classList.contains('is-active')).toBe(true)
    expect(button.getAttribute('aria-current')).toBe('page')
    expect(button.querySelector('svg.nav-icon')).not.toBeNull()
    expect(button.querySelector('.nav-label')).toBeNull()
    await router.push('/mindgraph')
    expect(button.classList.contains('is-active')).toBe(false)
    button.click()
    await vi.waitFor(() => expect(router.currentRoute.value.name).toBe('TeachingWorkspace'))
  })

  it('keeps the offline handout limited to its own routes and sidebar', () => {
    vi.spyOn(teacherRuntime, 'isTeacherOffline').mockReturnValue(true)
    mountSidebar()
    expect(host.querySelector(selector)).toBeNull()
    expect(host.querySelector('[data-task-history]')).toBeNull()
    expect(teacherRouter.hasRoute('TeachingWorkspace')).toBe(false)
  })

  it('hides the guest entry and preserves the requested URL for login', async () => {
    auth.user = null
    mountSidebar()
    expect(host.querySelector(selector)).toBeNull()
    await router.push('/teaching-workspace?draft=1')
    expect(router.currentRoute.value).toMatchObject({
      name: 'Auth',
      query: { redirect: '/teaching-workspace?draft=1' },
    })
  })

  it.each([false, true])(
    'blocks students even without a learning class (mobile: %s)',
    async (phone) => {
      auth.user = { role: 'student' }
      mobile.value = phone
      mountSidebar()
      expect(host.querySelector(selector)).toBeNull()
      expect(host.querySelector('[data-task-history]')).toBeNull()
      await router.push('/teaching-workspace/task-1')
      expect(router.currentRoute.value.path).toBe(phone ? '/m/learning-space' : '/learning-space')
    }
  )

  it('keeps deep links on the workspace across phone and locked desktop shells', async () => {
    mobile.value = true
    await router.push('/teaching-workspace?draft=1')
    expect(router.currentRoute.value).toMatchObject({
      fullPath: '/m/teaching-workspace?draft=1',
      name: 'MobileTeachingWorkspace',
      meta: { requiresAuth: true, layout: 'mobile', titleKey: 'canvas.web.workspace' },
    })
    expect(pathForLockedClientShell('/m/teaching-workspace', 'desktop')).toBe('/teaching-workspace')
    await router.push('/teaching-workspace/task-1?draft=1#preview')
    expect(router.currentRoute.value).toMatchObject({
      fullPath: '/m/teaching-workspace/task-1?draft=1#preview',
      name: 'MobileTeachingWorkspace',
    })
    expect(pathForLockedClientShell('/m/teaching-workspace/task-1', 'desktop')).toBe(
      '/teaching-workspace/task-1'
    )
  })

  it('offers the mobile hub card only to signed-in non-students', async () => {
    mobile.value = true
    app = createApp(MobileHomePage)
    app.component('I18nText', I18nText)
    app.use(router).mount(host)
    const card = () =>
      Array.from(host.querySelectorAll('button')).find((node) =>
        node.textContent.includes('canvas.web.workspace')
      )
    card()?.click()
    await vi.waitFor(() => expect(router.currentRoute.value.name).toBe('MobileTeachingWorkspace'))
    auth.user = { role: 'student' }
    await nextTick()
    expect(card()).toBeUndefined()
    auth.user = null
    await nextTick()
    expect(card()).toBeUndefined()
  })

  it('hides the mobile hub card when the workspace flag is off', async () => {
    mobile.value = true
    flags.flags.feature_teaching_workspace = false
    app = createApp(MobileHomePage)
    app.component('I18nText', I18nText)
    app.use(router).mount(host)
    const card = Array.from(host.querySelectorAll('button')).find((node) =>
      node.textContent.includes('canvas.web.workspace')
    )
    expect(card).toBeUndefined()
  })
})
