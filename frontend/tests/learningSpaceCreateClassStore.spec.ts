import { createPinia, setActivePinia } from 'pinia'

import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useAuthStore } from '@/stores/auth'
import { useLearningSpaceStore } from '@/stores/learningSpace'
import type { LearningSpaceContext } from '@/utils/learningSpaceApi'

vi.mock('@/composables/core/notifications', () => ({
  notify: {
    warningKey: vi.fn(),
    errorKey: vi.fn(),
    successKey: vi.fn(),
  },
}))

const routerPush = vi.fn()
const listTeacherClasses = vi.fn()
const listTeacherAssignments = vi.fn()
const listTeacherStudents = vi.fn()

vi.mock('vue-router', async (importOriginal) => {
  const actual = await importOriginal<typeof import('vue-router')>()
  return {
    ...actual,
    useRouter: () => ({
      push: routerPush,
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
    listTeacherClasses: (...args: unknown[]) => listTeacherClasses(...args),
    listTeacherAssignments: (...args: unknown[]) => listTeacherAssignments(...args),
    listTeacherStudents: (...args: unknown[]) => listTeacherStudents(...args),
  }
})

function managerContext(): LearningSpaceContext {
  return {
    role: 'pilot_teacher',
    can_manage_classes: true,
    can_review: true,
  }
}

describe('learningSpace create class modal store', () => {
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
    routerPush.mockReset()
    listTeacherClasses.mockReset()
    listTeacherAssignments.mockReset()
    listTeacherStudents.mockReset()
    listTeacherClasses.mockResolvedValue({ items: [] })
    listTeacherAssignments.mockResolvedValue({ items: [] })
    listTeacherStudents.mockResolvedValue({ items: [] })
  })

  it('goCreateClass opens modal when can_manage_classes is true without admin navigation', () => {
    const store = useLearningSpaceStore()
    store.context = managerContext()
    expect(store.showCreateClassModal).toBe(false)

    store.goCreateClass()

    expect(store.showCreateClassModal).toBe(true)
    expect(routerPush).not.toHaveBeenCalled()
  })

  it('goCreateClass stays closed for an expert account', () => {
    const store = useLearningSpaceStore()
    const auth = useAuthStore()
    auth.user = { ...(auth.user ?? {}), role: 'expert' } as typeof auth.user
    store.context = {
      role: 'pilot_teacher',
      can_manage_classes: true,
      can_review: true,
    }

    store.goCreateClass()

    expect(store.showCreateClassModal).toBe(false)
    expect(routerPush).not.toHaveBeenCalled()
  })

  it('goCreateClass does not open modal when can_manage_classes is false', () => {
    const store = useLearningSpaceStore()
    store.context = {
      role: 'pilot_teacher',
      can_manage_classes: false,
      can_review: true,
    }

    store.goCreateClass()

    expect(store.showCreateClassModal).toBe(false)
    expect(routerPush).not.toHaveBeenCalled()
  })

  it('closeCreateClassModal clears the flag', () => {
    const store = useLearningSpaceStore()
    store.context = managerContext()
    store.goCreateClass()
    expect(store.showCreateClassModal).toBe(true)

    store.closeCreateClassModal()

    expect(store.showCreateClassModal).toBe(false)
  })

  it('onClassCreated refreshes classes, switches tab, and selects the new class', async () => {
    const store = useLearningSpaceStore()
    store.context = managerContext()
    store.goCreateClass()
    store.teacherTab = 'dashboard'
    const created = {
      id: 42,
      name: '高一 1 班',
      class_code: 'ABC123',
      teacher_user_id: 7,
    }
    listTeacherClasses.mockResolvedValue({
      items: [
        {
          id: 42,
          name: '高一 1 班',
          class_code: 'ABC123',
          student_count: 0,
          status: 'active',
          can_publish: true,
          is_owner: true,
        },
      ],
    })

    await store.onClassCreated(created)

    expect(store.showCreateClassModal).toBe(false)
    expect(listTeacherClasses).toHaveBeenCalledTimes(1)
    expect(store.teacherTab).toBe('classes')
    expect(store.selectedClassId).toBe(42)
    expect(listTeacherAssignments).toHaveBeenCalledWith(42)
    expect(listTeacherStudents).toHaveBeenCalledWith(42)
  })

  it('onClassCreated does not select when the class is missing from the refreshed list', async () => {
    const store = useLearningSpaceStore()
    store.context = managerContext()
    store.classes = [
      {
        id: 1,
        name: 'Existing',
        class_code: 'OLD',
        student_count: 3,
        status: 'active',
        can_publish: true,
        is_owner: true,
      },
    ]
    store.selectedClassId = 1

    await store.onClassCreated({
      id: 99,
      name: 'Missing',
      class_code: 'NEW',
      teacher_user_id: 1,
    })

    expect(store.teacherTab).toBe('classes')
    expect(store.selectedClassId).toBe(1)
    expect(listTeacherClasses).toHaveBeenCalledTimes(1)
  })

  it('onClassCreated keeps the current class list when refresh fails', async () => {
    const store = useLearningSpaceStore()
    store.context = managerContext()
    store.classes = [
      {
        id: 1,
        name: 'Existing',
        class_code: 'OLD',
        student_count: 3,
        status: 'active',
        can_publish: true,
        is_owner: true,
      },
    ]
    store.selectedClassId = 1
    listTeacherClasses.mockRejectedValue(new Error('offline'))

    await store.onClassCreated({
      id: 99,
      name: 'Missing',
      class_code: 'NEW',
      teacher_user_id: 1,
    })

    expect(store.classes).toHaveLength(1)
    expect(store.classes[0]?.id).toBe(1)
    expect(store.selectedClassId).toBe(1)
  })
})
