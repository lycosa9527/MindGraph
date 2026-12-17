import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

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

import { useLearningSpaceStore } from '@/stores/learningSpace'
import type { LearningSpaceContext } from '@/utils/learningSpaceApi'

function managerContext(): LearningSpaceContext {
  return {
    role: 'pilot_teacher',
    can_manage_classes: true,
    can_review: true,
  }
}

describe('learningSpace import students modal store', () => {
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

  it('openImportStudents opens modal when can_manage_classes and a class is selected', () => {
    const store = useLearningSpaceStore()
    store.context = managerContext()
    store.selectedClassId = 12
    expect(store.showImportStudentsModal).toBe(false)

    store.openImportStudents()

    expect(store.showImportStudentsModal).toBe(true)
  })

  it('openImportStudents does not open modal when can_manage_classes is false', () => {
    const store = useLearningSpaceStore()
    store.context = {
      role: 'pilot_teacher',
      can_manage_classes: false,
      can_review: true,
    }
    store.selectedClassId = 12

    store.openImportStudents()

    expect(store.showImportStudentsModal).toBe(false)
  })

  it('openImportStudents does not open modal without a selected class', () => {
    const store = useLearningSpaceStore()
    store.context = managerContext()
    store.selectedClassId = null

    store.openImportStudents()

    expect(store.showImportStudentsModal).toBe(false)
  })

  it('closeImportStudentsModal clears the flag', () => {
    const store = useLearningSpaceStore()
    store.context = managerContext()
    store.selectedClassId = 12
    store.openImportStudents()
    expect(store.showImportStudentsModal).toBe(true)

    store.closeImportStudentsModal()

    expect(store.showImportStudentsModal).toBe(false)
  })

  it('onStudentsImported reloads the roster for the selected class', async () => {
    const store = useLearningSpaceStore()
    store.context = managerContext()
    store.selectedClassId = 33
    listTeacherClasses.mockResolvedValue({
      items: [{ id: 33, name: 'E2E', class_code: 'AB12', student_count: 0 }],
    })
    listTeacherStudents.mockResolvedValue({
      items: [
        {
          id: 1,
          name: 'Alice',
          member_kind: 'classroom',
          initial_password: 'abc123',
          must_change_password: true,
        },
      ],
    })

    await store.onStudentsImported()

    expect(listTeacherStudents).toHaveBeenCalledWith(33)
    expect(store.classStudents).toHaveLength(1)
    expect(store.classStudents[0]?.name).toBe('Alice')
  })

  it('onStudentsImported is a no-op when no class is selected', async () => {
    const store = useLearningSpaceStore()
    store.context = managerContext()
    store.selectedClassId = null

    await store.onStudentsImported()

    expect(listTeacherStudents).not.toHaveBeenCalled()
  })
})