import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const listTeacherAssignments = vi.fn()
const openStudentAssignmentRequest = vi.fn()

vi.mock('vue-router', async (importOriginal) => {
  const actual = await importOriginal<typeof import('vue-router')>()
  return {
    ...actual,
    useRouter: () => ({
      push: vi.fn(),
      currentRoute: { value: { path: '/learning-space' } },
    }),
  }
})

vi.mock('@/utils/learningSpaceApi', async () => {
  const actual = await vi.importActual<typeof import('@/utils/learningSpaceApi')>(
    '@/utils/learningSpaceApi'
  )
  return {
    ...actual,
    listTeacherAssignments: (...args: unknown[]) => listTeacherAssignments(...args),
    openStudentAssignment: (...args: unknown[]) => openStudentAssignmentRequest(...args),
  }
})

vi.mock('@/composables/core/notifications', () => ({
  notify: {
    warningKey: vi.fn(),
    errorKey: vi.fn(),
    successKey: vi.fn(),
  },
}))

import { notify } from '@/composables/core/notifications'
import { useLearningSpaceStore } from '@/stores/learningSpace'
import type { LearningAssignment } from '@/utils/learningSpaceApi'

const activeHw: LearningAssignment = {
  id: 1,
  class_id: 10,
  title: '水循环',
  instructions: '说明',
  template_diagram_id: 't1',
  due_at: '2099-01-01T00:00:00',
  ai_permissions: {},
  status: 'active',
  created_by: 2,
  created_at: null,
}

describe('learningSpace student preview store', () => {
  beforeEach(() => {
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
    setActivePinia(createPinia())
    listTeacherAssignments.mockReset()
    openStudentAssignmentRequest.mockReset()
    vi.mocked(notify.warningKey).mockReset()
    listTeacherAssignments.mockResolvedValue({ items: [activeHw] })
  })

  it('enterStudentPreview no-ops without a class id', async () => {
    const store = useLearningSpaceStore()
    await store.enterStudentPreview(null)
    expect(store.previewMode).toBe(false)
    expect(listTeacherAssignments).not.toHaveBeenCalled()
  })

  it('enterStudentPreview loads class assignments into student list without submissions', async () => {
    const store = useLearningSpaceStore()
    store.teacherTab = 'classes'
    store.classes = [
      {
        id: 10,
        name: '三年级 1 班',
        class_code: 'AB12',
        status: 'active',
        student_count: 3,
        can_publish: true,
      },
    ]
    await store.enterStudentPreview(10)
    expect(store.previewMode).toBe(true)
    expect(store.previewClassId).toBe(10)
    expect(store.isStudentPreview).toBe(true)
    expect(store.isStudent).toBe(true)
    expect(store.isPilot).toBe(false)
    expect(store.studentAssignments).toHaveLength(1)
    expect(store.studentAssignments[0]?.submission).toBeNull()
    expect(listTeacherAssignments).toHaveBeenCalledWith(10)
  })

  it('exitStudentPreview clears preview and restores teacher tab', async () => {
    const store = useLearningSpaceStore()
    store.teacherTab = 'classes'
    await store.enterStudentPreview(10)
    await store.exitStudentPreview()
    expect(store.previewMode).toBe(false)
    expect(store.previewClassId).toBeNull()
    expect(store.teacherTab).toBe('classes')
  })

  it('openStudentAssignment does not call the open API while previewing', async () => {
    const store = useLearningSpaceStore()
    await store.enterStudentPreview(10)
    await store.openStudentAssignment(store.studentAssignments[0]!)
    expect(openStudentAssignmentRequest).not.toHaveBeenCalled()
    expect(notify.warningKey).toHaveBeenCalledWith('learningSpace.previewReadOnly')
  })
})
