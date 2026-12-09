import { computed, ref } from 'vue'

import { createPinia, setActivePinia } from 'pinia'

import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useTrainingBuilderPublish } from '@/composables/training/useTrainingBuilderPublish'
import { useTrainingBuilderStore } from '@/stores/trainingBuilder'
import type { TrainingCourseStep } from '@/types/training'
import { TrainingApiError } from '@/utils/trainingApi'

const notify = vi.hoisted(() => ({ successKey: vi.fn(), error: vi.fn() }))
const api = vi.hoisted(() => ({ publishTrainingCourse: vi.fn() }))

vi.mock('@/composables', () => ({
  useLanguage: () => ({ t: (key: string) => key }),
  useNotifications: () => notify,
}))
vi.mock('@/utils/trainingApi', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/utils/trainingApi')>()),
  ...api,
}))

function setup(dirty = false) {
  const isDirty = ref(dirty)
  const flush = vi.fn(async () => {
    isDirty.value = false
  })
  const builder = useTrainingBuilderStore()
  builder.setCourseId('course-1')
  builder.steps = [{ id: 's1', type: 'slide' } as TrainingCourseStep]
  const publish = useTrainingBuilderPublish({ flush, isDirty: computed(() => isDirty.value) })
  return { ...publish, isDirty, flush }
}

describe('useTrainingBuilderPublish', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('stays a draft until the first publish', () => {
    const { publishState, rememberPublish } = setup()
    rememberPublish({ published_at: null, unpublished_changes: true })
    expect(publishState.value).toBe('draft')
  })

  it('reports unpublished changes from the server or the unsaved draft', () => {
    const { publishState, rememberPublish, isDirty } = setup()
    rememberPublish({ published_at: '2026-01-01T00:00:00', unpublished_changes: false })
    expect(publishState.value).toBe('published')
    isDirty.value = true
    expect(publishState.value).toBe('changed')
    isDirty.value = false
    rememberPublish({ published_at: '2026-01-01T00:00:00', unpublished_changes: true })
    expect(publishState.value).toBe('changed')
  })

  it('saves the draft before publishing it', async () => {
    const { publishState, publish, flush } = setup(true)
    api.publishTrainingCourse.mockResolvedValue({
      published_at: '2026-01-02T00:00:00',
      unpublished_changes: false,
    })
    await publish()
    expect(flush).toHaveBeenCalledBefore(api.publishTrainingCourse)
    expect(api.publishTrainingCourse).toHaveBeenCalledWith('course-1')
    expect(notify.successKey).toHaveBeenCalledWith('training.builder.publishDone')
    expect(publishState.value).toBe('published')
  })

  it('keeps the previous state when publishing fails', async () => {
    const { publishState, publish, rememberPublish } = setup()
    rememberPublish({ published_at: null, unpublished_changes: true })
    api.publishTrainingCourse.mockRejectedValue(new Error('publish'))
    await publish()
    expect(notify.error).toHaveBeenCalledWith('training.builder.publishFailed')
    expect(publishState.value).toBe('draft')
  })

  it('says another window changed the course when the draft save conflicts', async () => {
    const { publish, flush } = setup(true)
    flush.mockRejectedValueOnce(new TrainingApiError(409, 'draft_conflict', 'draft_conflict'))
    await publish()
    expect(api.publishTrainingCourse).not.toHaveBeenCalled()
    expect(notify.error).toHaveBeenCalledWith('training.builder.saveConflict')
  })
})
