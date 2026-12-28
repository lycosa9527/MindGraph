import { type App, createApp, nextTick } from 'vue'

import { afterEach, describe, expect, it, vi } from 'vitest'

import StudioReports from '@/components/trainingCenter/StudioReports.vue'

const request = vi.hoisted(() => vi.fn())
vi.mock('@/utils/apiClient', () => ({ apiRequestJson: request }))
vi.mock('@/composables/core/useLanguage', () => ({
  useLanguage: () => ({ currentLanguage: { value: 'en' } }),
}))
vi.mock('@/components/common/I18nText.vue', () => ({
  default: { props: ['k'], template: '<span>{{ k }}</span>' },
}))

let app: App
let root: HTMLElement

function mount() {
  root = document.createElement('div')
  app = createApp(StudioReports)
  app.mount(root)
}

afterEach(() => {
  app.unmount()
  request.mockReset()
})

describe('StudioReports', () => {
  it('announces loading and allows a failed request to be retried into an empty catalog', async () => {
    request.mockRejectedValueOnce(new Error('offline')).mockResolvedValueOnce({ courses: [] })
    mount()
    expect(root.querySelector('[role="status"]')?.textContent).toContain('certification.loading')
    expect(request).toHaveBeenCalledWith('/api/certification/courses/studio/reports', {
      signal: expect.any(AbortSignal),
    })
    await vi.waitFor(() => expect(root.querySelector('[role="alert"]')).not.toBeNull())
    const retry = root.querySelector('button')
    expect(retry?.textContent).toContain('trainingCenter.retry')
    retry?.click()
    await vi.waitFor(() => expect(root.textContent).toContain('trainingCenter.desk.reportEmpty'))
    expect(request).toHaveBeenCalledTimes(2)
    expect(root.querySelector('[role="alert"]')).toBeNull()
    expect(root.querySelector('details')).toBeNull()
  })

  it('shows course-specific rates, distinct no-data states and expandable lesson counts', async () => {
    request.mockResolvedValueOnce({
      courses: [
        {
          id: 'course',
          title: 'Course',
          participants: 3,
          completed: 1,
          lessons: [
            { id: 'a', title: 'Lesson A', completed: 3 },
            { id: 'b', title: 'Lesson B', completed: 1 },
          ],
        },
        {
          id: 'started',
          title: 'Started',
          participants: 1,
          completed: 0,
          lessons: [{ id: 'c', title: 'Lesson C', completed: 0 }],
        },
        { id: 'empty', title: 'Empty', participants: 0, completed: 0, lessons: [] },
      ],
    })
    mount()
    await vi.waitFor(() => expect(root.querySelectorAll('summary')).toHaveLength(3))
    const [course, started, empty] = root.querySelectorAll('details')
    expect(course?.querySelector('summary')?.textContent).toContain('33.3%')
    expect(started?.querySelector('summary')?.textContent).toContain('0%')
    expect(empty?.querySelector('summary')?.textContent).toContain('—')
    expect(empty?.textContent).toContain('trainingCenter.lessonsEmpty')
    expect(course?.open).toBe(false)
    course?.querySelector('summary')?.click()
    await nextTick()
    expect(course?.open).toBe(true)
    expect(started?.open).toBe(false)
    expect(course?.querySelector('thead')?.textContent).toContain(
      'trainingCenter.desk.lessonCompleted'
    )
    expect(
      Array.from(root.querySelectorAll('details[open] tbody tr'), (row) => row.textContent)
    ).toEqual(['Lesson A3', 'Lesson B1'])
    expect(request).toHaveBeenCalledTimes(1)
  })
})
