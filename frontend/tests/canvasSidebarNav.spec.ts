import { type App, createApp, h, nextTick, provide } from 'vue'

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import AppSidebarNav from '@/components/sidebar/AppSidebarNav.vue'
import { appSidebarInjectionKey, useAppSidebar } from '@/composables/sidebar/useAppSidebar'
import router from '@/router'

const auth = {
  user: { role: 'teacher' } as { role: string } | null,
  get isAuthenticated() {
    return this.user !== null
  },
  checkAuth: async (): Promise<boolean> => auth.isAuthenticated,
  loadAdminCapabilities: vi.fn(),
}
const ui = { sidebarCollapsed: false, syncGuestLocaleFromBrowser: vi.fn() }
const flags = {
  flags: { feature_ai_course_resource: false, feature_student_learning_space: false },
  fetchFlags: vi.fn(),
  getFeatureTraining: () => false,
  getFeatureStudentLearningSpace: () => false,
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
  useMobileDetect: () => ({ isMobile: { value: false } }),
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
  default: { template: '<section data-recent-history />' },
}))
vi.mock('@/components/sidebar/CanvasSidebarHistoryFlyout.vue', () => ({
  default: { template: '<div data-canvas-history-flyout />' },
}))
vi.mock('@/components/sidebar/CanvasSidebarNewDiagramDialog.vue', () => ({
  default: {
    props: ['modelValue'],
    template: '<div v-if="modelValue" data-new-diagram-dialog />',
  },
}))
vi.mock('element-plus', async (importOriginal) => {
  const actual = await importOriginal<typeof import('element-plus')>()
  return {
    ...actual,
    ElPopover: {
      template: '<div><slot name="reference" /><slot /></div>',
    },
  }
})
vi.mock('@/components/common/I18nTooltip.vue', () => ({
  default: { template: '<div><slot /></div>' },
}))
vi.mock('@/components/common/I18nText.vue', () => ({
  default: { props: ['k'], template: '<span>{{ k }}</span>' },
}))
vi.mock('@/pages/MindGraphPage.vue', () => ({ default: {} }))
vi.mock('@/pages/MindMatePage.vue', () => ({ default: {} }))
vi.mock('@/pages/CanvasPage.vue', () => ({ default: {} }))
vi.mock('@/pages/LearningSpacePage.vue', () => ({ default: {} }))
vi.mock('@/pages/AuthPage.vue', () => ({ default: {} }))
vi.mock('@/interactivePages/TeachingWorkspacePage.vue', () => ({ default: {} }))

let app: App | undefined
const host = document.createElement('div')

function mountSidebar() {
  app = createApp({
    setup() {
      provide(appSidebarInjectionKey, useAppSidebar())
      return () => h(AppSidebarNav)
    },
  })
  app.use(router).mount(host)
}

beforeEach(async () => {
  auth.user = { role: 'teacher' }
  ui.sidebarCollapsed = false
  await router.push('/mindgraph')
})

afterEach(() => {
  app?.unmount()
  app = undefined
  host.replaceChildren()
})

describe('canvas sidebar navigation', () => {
  it('keeps new-diagram and recent history, and hides the other modules', async () => {
    mountSidebar()
    expect(host.textContent).toContain('sidebar.mindGraph')
    expect(host.textContent).toContain('sidebar.mindMate')

    await router.push('/canvas')
    await nextTick()

    expect(host.textContent).toContain('sidebar.newDiagram')
    expect(host.textContent).not.toContain('sidebar.historyDiagrams')
    expect(host.textContent).not.toContain('sidebar.mindGraph')
    expect(host.textContent).not.toContain('sidebar.mindMate')
    expect(host.querySelector('button[aria-label="canvas.web.workspace"]')).toBeNull()
    expect(host.querySelector('[data-recent-history]')).not.toBeNull()
    expect(host.querySelector('[data-canvas-history-nav]')).toBeNull()
  })

  it('opens the type picker from new diagram instead of the MindGraph landing', async () => {
    mountSidebar()
    await router.push('/canvas')
    await nextTick()

    const item = Array.from(host.querySelectorAll('.nav-item')).find((node) =>
      node.textContent?.includes('sidebar.newDiagram')
    )
    expect(item).toBeTruthy()
    item?.dispatchEvent(new MouseEvent('click', { bubbles: true }))
    await nextTick()

    expect(router.currentRoute.value.path).toBe('/canvas')
    expect(host.querySelector('[data-new-diagram-dialog]')).not.toBeNull()
  })

  it('keeps the history icon on the collapsed canvas rail', async () => {
    ui.sidebarCollapsed = true
    mountSidebar()
    await router.push('/canvas')
    await nextTick()

    expect(host.querySelector('[data-canvas-history-nav]')).not.toBeNull()
    expect(host.querySelector('[data-recent-history]')).toBeNull()
    expect(host.querySelector('[data-canvas-history-flyout]')).not.toBeNull()
  })
})
