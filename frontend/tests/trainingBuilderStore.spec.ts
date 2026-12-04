import { createPinia, setActivePinia } from 'pinia'

import { beforeEach, describe, expect, it } from 'vitest'

import { blankPageStep } from '@/composables/training/trainingBuilderSteps'
import { useTrainingBuilderStore } from '@/stores/trainingBuilder'
import type { TrainingCourse } from '@/types/training'

function course(overrides: Partial<TrainingCourse> = {}): TrainingCourse {
  return {
    id: 'course-1',
    title: '双气泡',
    description: '对比',
    status: 'ready',
    is_system: false,
    steps: [blankPageStep(0), blankPageStep(1)],
    ...overrides,
  }
}

describe('trainingBuilder store', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('loads the course document and seeds a blank slide when empty', () => {
    const store = useTrainingBuilderStore()
    store.applyCourse(course())
    expect(store.title).toBe('双气泡')
    expect(store.steps).toHaveLength(2)
    expect(store.current?.page_key).toBeNull()
    store.applyCourse(course({ steps: [] }))
    expect(store.steps).toHaveLength(1)
    expect(store.steps[0]?.layout).toBe('title')
    expect(store.steps[0]?.page_key).toBeNull()
    expect(store.selected).toBe(0)
  })

  it('keeps selection in range when a slide is removed', () => {
    const store = useTrainingBuilderStore()
    store.applyCourse(course())
    store.setSelected(1)
    store.removeStepAt(1)
    expect(store.steps).toHaveLength(1)
    expect(store.selected).toBe(0)
  })

  it('turns the current page into a slide when an image is attached', () => {
    const store = useTrainingBuilderStore()
    store.applyCourse(course())
    store.setCurrentAsset('slide-1', '/api/training/assets/slide.png')
    expect(store.current?.type).toBe('slide')
    expect(store.current?.page_key).toBeNull()
    expect(store.current?.asset_id).toBe('slide-1')
    expect(store.thumbs[0]).toBe('/api/training/assets/slide.png')
  })

  it('inserts image slides at the current index', () => {
    const store = useTrainingBuilderStore()
    store.applyCourse(course())
    store.setSelected(1)
    store.insertCreatedSteps(1, [
      {
        ...blankPageStep(0),
        type: 'slide',
        asset_id: 'a1',
        asset_url: '/api/training/assets/a.png',
      },
    ])
    expect(store.steps).toHaveLength(3)
    expect(store.selected).toBe(1)
    expect(store.steps[1].asset_id).toBe('a1')
    expect(store.steps[1].type).toBe('slide')
    expect(store.steps[2].type).toBe('page')
    expect(store.thumbs[1]).toBe('/api/training/assets/a.png')
  })

  it('adds a new slide right after the current one', () => {
    const store = useTrainingBuilderStore()
    store.applyCourse(course())
    store.setSelected(0)
    expect(store.insertBlankAfterCurrent()).toBe(1)
    expect(store.steps).toHaveLength(3)
    expect(store.steps[1]?.layout).toBe('title')
    expect(store.steps[1]?.page_key).toBeNull()
    expect(store.selected).toBe(1)
    expect(store.steps.map((step) => step.position)).toEqual([0, 1, 2])
  })

  it('duplicates a slide after itself without its server id', () => {
    const store = useTrainingBuilderStore()
    const first = { ...blankPageStep(0), id: 's1', notes: 'hello' }
    store.applyCourse(course({ steps: [first, blankPageStep(1)] }))
    store.writeThumb(0, '/thumb.png', 'key-0')
    expect(store.duplicateStepAt(0)).toBe(1)
    expect(store.steps[1]).toMatchObject({ notes: 'hello', position: 1 })
    expect(store.steps[1].id).toBeUndefined()
    expect(store.steps[1]).not.toBe(store.steps[0])
    expect(store.thumbs.slice(0, 2)).toEqual(['/thumb.png', '/thumb.png'])
    expect(store.thumbKeys[1]).toBe('key-0')
    expect(store.selected).toBe(1)
  })

  it('moves a slide with its thumbnail and keeps the selection on the same slide', () => {
    const store = useTrainingBuilderStore()
    store.applyCourse(
      course({
        steps: [
          { ...blankPageStep(0), id: 'a' },
          { ...blankPageStep(1), id: 'b' },
          { ...blankPageStep(2), id: 'c' },
        ],
      })
    )
    store.writeThumb(0, '/a.png', 'ka')
    store.setSelected(1)
    expect(store.moveStep(0, 2)).toBe(true)
    expect(store.steps.map((step) => step.id)).toEqual(['b', 'c', 'a'])
    expect(store.steps.map((step) => step.position)).toEqual([0, 1, 2])
    expect(store.thumbs[2]).toBe('/a.png')
    expect(store.selected).toBe(0)
    expect(store.moveStep(1, 1)).toBe(false)
  })

  it('lets authors edit the seeded system course', () => {
    const store = useTrainingBuilderStore()
    store.applyCourse(course({ is_system: true, title: '种子' }))
    expect(store.isSystem).toBe(true)
    store.setTitle('改掉')
    store.insertBlankAfterCurrent()
    expect(store.title).toBe('改掉')
    expect(store.steps).toHaveLength(3)
    store.removeStepAt(2)
    expect(store.steps).toHaveLength(2)
  })

  it('resets the draft when leaving the editor', () => {
    const store = useTrainingBuilderStore()
    store.applyCourse(course())
    store.setTitle('keep')
    store.setPreviewing(true)
    store.reset()
    expect(store.title).toBe('')
    expect(store.steps).toHaveLength(0)
    expect(store.previewing).toBe(false)
  })
})
