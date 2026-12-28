import { createApp, h, nextTick, reactive } from 'vue'

import { afterEach, describe, expect, it, vi } from 'vitest'

import LessonQuiz from '@/components/trainingCenter/LessonQuiz.vue'
import type { CenterLesson } from '@/utils/trainingCenterApi'

const request = vi.hoisted(() => vi.fn())
vi.mock('@/utils/apiClient', () => ({ apiRequestJson: request }))
vi.mock('@/components/common/I18nText.vue', () => ({
  default: { props: ['k', 'params'], template: '<span>{{ k }} {{ params }}</span>' },
}))
vi.mock('@/composables/core/useLanguage', () => ({
  useLanguage: () => ({
    t: (key: string, vars?: Record<string, unknown>) => `${key} ${JSON.stringify(vars ?? {})}`,
  }),
}))

const prompt = {
  index: 19,
  total: 20,
  token: 'a'.repeat(32),
  stem: 'What does the example show?',
  choices: ['First', 'Second', 'Third', 'Fourth'],
}

function mount() {
  const state = reactive<{ active: boolean; lesson: CenterLesson }>({
    active: false,
    lesson: {
      id: 'first',
      title: 'Introduction',
      status: 'published',
      sort_order: 0,
      playback: 'file',
      has_video: true,
      duration_ms: 10000,
      credited_ms: 9499,
      required_ms: 9500,
      max_position_ms: 10000,
      resume_ms: 0,
      last_activity_at: null,
      quiz_required: true,
      video_complete: false,
      chapters: [],
      complete: false,
    },
  })
  const completed = vi.fn()
  const answered = vi.fn()
  const root = document.createElement('div')
  document.body.appendChild(root)
  const app = createApp(() =>
    h(LessonQuiz, { ...state, onCompleted: completed, onAnswered: answered })
  )
  app.mount(root)
  return { state, root, completed, answered, app }
}

afterEach(() => {
  request.mockReset()
  document.body.replaceChildren()
})

describe('Lesson quiz', () => {
  it('waits for the final heartbeat, preserves selections across tabs and accepts a zero score', async () => {
    request.mockResolvedValueOnce(prompt).mockResolvedValueOnce({ total: 20, correct: 0 })
    const { state, root, completed, answered, app } = mount()
    state.active = true
    await nextTick()
    expect(root.textContent).toContain('trainingCenter.quiz.locked')
    expect(request).not.toHaveBeenCalled()
    state.lesson.video_complete = true
    await vi.waitFor(() => expect(root.textContent).toContain(prompt.stem))
    expect(request.mock.calls[0][0]).toBe('/api/certification/courses/lessons/first/quiz')
    expect(answered).toHaveBeenCalledWith(18)
    expect(root.querySelector('button')?.disabled).toBe(true)
    const first = root.querySelector('input')
    first?.click()
    state.active = false
    await nextTick()
    state.active = true
    await nextTick()
    expect(first?.checked).toBe(true)
    expect(request).toHaveBeenCalledTimes(1)
    root.querySelector('button')?.click()
    await vi.waitFor(() => expect(completed).toHaveBeenCalledWith(0))
    expect(JSON.parse(request.mock.calls[1][1].body)).toEqual({ token: prompt.token, choice: 0 })
    expect(root.textContent).toContain('trainingCenter.quiz.finished')
    expect(root.querySelector('input')).toBeNull()
    app.unmount()
  })

  it('recovers a lost response by fetching the saved question instead of resending an answer', async () => {
    request
      .mockResolvedValueOnce(prompt)
      .mockRejectedValueOnce(new Error('network'))
      .mockResolvedValueOnce({ ...prompt, index: 20, token: 'b'.repeat(32), stem: 'Last question' })
    const { state, root, app } = mount()
    state.lesson.video_complete = true
    await nextTick()
    expect(request).not.toHaveBeenCalled()
    state.active = true
    await vi.waitFor(() => expect(root.textContent).toContain(prompt.stem))
    root.querySelector('input')?.click()
    await nextTick()
    root.querySelector('button')?.click()
    await vi.waitFor(() => expect(root.querySelector('[role="alert"]')).not.toBeNull())
    root.querySelector('button')?.click()
    await vi.waitFor(() => expect(root.textContent).toContain('Last question'))
    expect(request.mock.calls[2][1].body).toBeUndefined()
    expect(root.querySelector('button')?.disabled).toBe(true)
    app.unmount()
  })
})
