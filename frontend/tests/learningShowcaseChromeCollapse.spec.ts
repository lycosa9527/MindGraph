import { createPinia, setActivePinia } from 'pinia'
import { createApp, nextTick } from 'vue'
import { describe, expect, it, vi } from 'vitest'

import LearningSpaceTeacherBody from '@/components/learningSpace/LearningSpaceTeacherBody.vue'
import { useLearningSpaceStore } from '@/stores/learningSpace'
import type { LearningAssignment, LearningSubmission } from '@/utils/learningSpaceApi'

vi.mock('@/components/showcase/ShowcaseInlineDiagramPreview.vue', () => ({
  default: { name: 'ShowcaseInlineDiagramPreview', template: '<div />' },
}))

vi.mock('vue-router', async () => {
  const actual = await vi.importActual<typeof import('vue-router')>('vue-router')
  return {
    ...actual,
    useRoute: () => ({ path: '/learning-space' }),
    useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  }
})

vi.mock('@/utils/learningSpaceApi', async () => {
  const actual = await vi.importActual<typeof import('@/utils/learningSpaceApi')>(
    '@/utils/learningSpaceApi',
  )
  return { ...actual, fetchSubmissionPreview: vi.fn(async () => ({ preview_spec: null })) }
})

const assignment = {
  id: 7,
  class_id: 3,
  title: '比较植物细胞和动物细胞',
  due_at: '2026-11-12T08:36:00Z',
  created_by_name: '刘久清',
  reviewer_names: ['刘久清'],
  has_unnamed_review: false,
  status: 'active',
} as LearningAssignment

function submission(id: number): LearningSubmission {
  return {
    id,
    assignment_id: 7,
    student_user_id: id,
    student_name: `学生${id}`,
    diagram_id: `d${id}`,
    status: 'submitted',
    submitted_at: '2026-11-12T05:46:00Z',
    due_at_override: null,
  }
}

describe('showcase chrome collapse', () => {
  it('collapses chrome via store and shows expand control', async () => {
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

    const pinia = createPinia()
    setActivePinia(pinia)
    const store = useLearningSpaceStore()
    store.teacherTab = 'assignments'
    store.teacherAssignments = [assignment]
    store.selectedAssignmentId = 7
    store.submissions = [submission(1), submission(2)]

    const host = document.createElement('div')
    document.body.appendChild(host)
    const app = createApp(LearningSpaceTeacherBody)
    app.use(pinia)
    app.mount(host)
    await nextTick()

    host.querySelector<HTMLButtonElement>('[data-testid="learning-showcase-open"]')?.click()
    await nextTick()
    expect(store.showcaseStageOpen).toBe(true)
    expect(store.showcaseChromeCollapsed).toBe(false)
    expect(host.querySelector('.ls-showcase--chrome-collapsed')).toBeNull()

    store.setShowcaseChromeCollapsed(true)
    await nextTick()
    expect(store.showcaseChromeCollapsed).toBe(true)
    expect(host.querySelector('.ls-showcase--chrome-collapsed')).not.toBeNull()
    expect(
      host.querySelector('[data-testid="learning-showcase-chrome-expand"]'),
    ).not.toBeNull()

    host.querySelector<HTMLButtonElement>('[data-testid="learning-showcase-chrome-expand"]')?.click()
    await nextTick()
    expect(store.showcaseChromeCollapsed).toBe(false)
    expect(host.querySelector('[data-testid="learning-showcase-back"]')).not.toBeNull()

    store.closeShowcaseStage()
    await nextTick()
    expect(store.showcaseStageOpen).toBe(false)
    expect(store.showcaseChromeCollapsed).toBe(false)
  })
})
