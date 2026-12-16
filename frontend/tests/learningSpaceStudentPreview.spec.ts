import { createPinia, setActivePinia } from 'pinia'
import { createApp, nextTick } from 'vue'
import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('vue-router', async (importOriginal) => {
  const actual = await importOriginal<typeof import('vue-router')>()
  return {
    ...actual,
    useRouter: () => ({
      push: vi.fn(),
      currentRoute: { value: { path: '/learning-space' } },
    }),
    useRoute: () => ({ path: '/learning-space', query: {} }),
  }
})

vi.mock('@/utils/learningSpaceApi', async () => {
  const actual = await vi.importActual<typeof import('@/utils/learningSpaceApi')>(
    '@/utils/learningSpaceApi'
  )
  return {
    ...actual,
    listTeacherAssignments: vi.fn(async () => ({
      items: [
        {
          id: 1,
          class_id: 10,
          title: '水循环概念图',
          instructions: '说明',
          template_diagram_id: 't1',
          due_at: '2099-01-01T00:00:00',
          ai_permissions: {},
          status: 'active',
          created_by: 2,
          created_at: null,
        },
      ],
    })),
    openStudentAssignment: vi.fn(),
  }
})

vi.mock('@/composables/core/notifications', () => ({
  notify: {
    warningKey: vi.fn(),
    errorKey: vi.fn(),
    successKey: vi.fn(),
  },
}))

import LearningSpaceStudentPreviewChrome from '@/components/learningSpace/LearningSpaceStudentPreviewChrome.vue'
import LearningSpaceTeacherBody from '@/components/learningSpace/LearningSpaceTeacherBody.vue'
import { useLearningSpaceStore } from '@/stores/learningSpace'

function stubMatchMedia(): void {
  window.matchMedia = (query: string) =>
    ({
      matches: false,
      media: query,
      onchange: null,
      addListener() {},
      removeListener() {},
      addEventListener() {},
      removeEventListener() {},
      dispatchEvent() {
        return false
      },
    }) as MediaQueryList
}

describe('learning space student preview UI', () => {
  beforeEach(() => {
    stubMatchMedia()
    setActivePinia(createPinia())
  })

  it('shows preview entry on classes tab and enters preview on click', async () => {
    const pinia = createPinia()
    setActivePinia(pinia)
    const store = useLearningSpaceStore()
    store.teacherTab = 'classes'
    store.selectedClassId = 10
    store.classes = [
      {
        id: 10,
        name: '三年级 1 班',
        class_code: 'AB12',
        status: 'active',
        student_count: 2,
        can_publish: true,
      },
    ]
    store.context = {
      role: 'pilot_teacher',
      can_learn: false,
      can_review: true,
      can_publish: true,
      can_manage_classes: false,
    }

    const host = document.createElement('div')
    document.body.appendChild(host)
    const app = createApp(LearningSpaceTeacherBody)
    app.use(pinia)
    app.mount(host)
    await nextTick()

    const entry = host.querySelector<HTMLButtonElement>(
      '[data-testid="learning-preview-student-shell"]'
    )
    expect(entry).not.toBeNull()
    expect(entry?.disabled).toBe(false)
    entry?.click()
    await vi.waitFor(() => {
      expect(store.previewMode).toBe(true)
    })
    expect(store.previewClassId).toBe(10)

    app.unmount()
    host.remove()
  })

  it('renders banner without desktop/mobile layout toggle', async () => {
    const pinia = createPinia()
    setActivePinia(pinia)
    const store = useLearningSpaceStore()
    store.previewMode = true
    store.previewClassId = 10
    store.classes = [
      {
        id: 10,
        name: '三年级 1 班',
        class_code: 'AB12',
        status: 'active',
        student_count: 2,
        can_publish: true,
      },
    ]

    const host = document.createElement('div')
    document.body.appendChild(host)
    const app = createApp({
      components: { LearningSpaceStudentPreviewChrome },
      template:
        '<LearningSpaceStudentPreviewChrome><div class="child">body</div></LearningSpaceStudentPreviewChrome>',
    })
    app.use(pinia)
    app.mount(host)
    await nextTick()

    expect(host.querySelector('[data-testid="learning-student-preview"]')).not.toBeNull()
    expect(host.querySelector('[data-testid="learning-preview-frame"]')).not.toBeNull()
    expect(host.querySelector('[data-testid="learning-preview-layout-desktop"]')).toBeNull()
    expect(host.querySelector('[data-testid="learning-preview-layout-mobile"]')).toBeNull()
    expect(host.textContent).toContain('三年级 1 班')

    app.unmount()
    host.remove()
  })
})
