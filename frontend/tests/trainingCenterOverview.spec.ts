import { createApp, h, nextTick, ref } from 'vue'
import { RouterView, createMemoryHistory, createRouter } from 'vue-router'

import { afterEach, describe, expect, it, vi } from 'vitest'

import CourseSyllabus from '@/components/trainingCenter/CourseSyllabus.vue'
import TrainingCenterCoursesPage from '@/pages/TrainingCenterCoursesPage.vue'
import type { CenterCourse } from '@/utils/trainingCenterApi'
import { consumeLessonAutoplay } from '@/utils/trainingCenterNavigation'

const mocks = vi.hoisted(() => ({ program: vi.fn(), history: vi.fn() }))
vi.mock('@/utils/trainingCenterApi', () => ({
  fetchTrainingProgram: mocks.program,
  fetchTrainingHistory: mocks.history,
}))
vi.mock('@/composables/core/useLanguage', () => ({
  useLanguage: () => ({
    currentLanguage: { value: 'en' },
    t: (key: string, params?: { n: number }) => (params ? `Lesson ${params.n}` : key),
  }),
}))
vi.mock('@/components/common/I18nText.vue', () => ({
  default: {
    props: ['k', 'params'],
    template: `<span>{{ k }}<template v-if="params?.total">{{ params.done }}/{{ params.total }}</template></span>`,
  },
}))

function course(id: string): CenterCourse {
  return {
    id,
    title: `Course ${id}`,
    summary: `Summary ${id}`,
    status: 'published',
    sort_order: 1,
    lessons: [1, 2].map((n) => ({
      id: `${id}-${n}`,
      title: `Lesson ${n}`,
      duration_ms: 90_000,
      credited_ms: 0,
      last_activity_at: null,
      resume_ms: 0,
      max_position_ms: 0,
      required_ms: 81_000,
      complete: false,
      sort_order: n,
      status: 'published',
      playback: 'file',
      has_video: true,
      chapters: [],
    })),
  }
}

let app: ReturnType<typeof createApp>
async function mount(courses: CenterCourse[], author = false, requested?: string) {
  mocks.program.mockResolvedValue({ courses, author })
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/certification/courses', component: TrainingCenterCoursesPage },
      { path: '/certification/courses/:lessonId', component: { render: () => null } },
      { path: '/certification/certificate', component: { render: () => null } },
    ],
  })
  await router.push({ path: '/certification/courses', query: { course: requested } })
  const root = document.createElement('div')
  app = createApp({ render: () => h(RouterView) })
  app.use(router).mount(root)
  await vi.waitFor(() => expect(root.querySelector('.feature')).not.toBeNull())
  return { root, router }
}

afterEach(() => app?.unmount())

describe('course overview', () => {
  it('keeps draft courses, lessons and history out of the default author learning view', async () => {
    const draft = { ...course('preview'), status: 'draft' }
    const published = course('zgq')
    Object.assign(published.lessons[0], {
      status: 'draft',
      last_activity_at: '2026-12-02T08:00:00Z',
    })
    mocks.history.mockResolvedValue({
      items: [
        { course_id: draft.id, lesson_id: 'preview-1' },
        { course_id: published.id, lesson_id: 'zgq-1' },
      ],
    })
    const { root, router } = await mount([draft, published], true)
    expect(root.querySelector('select')).toBeNull()
    expect(root.querySelector('.feature h2')?.textContent).toBe('Course zgq')
    expect(root.querySelectorAll('.lesson')).toHaveLength(1)
    expect(root.querySelector('.lesson.active')?.textContent).toContain('Lesson 2')
    expect(root.textContent).toContain('trainingCenter.historyEmpty')
    expect(root.textContent).not.toContain('trainingCenter.draftMark')
    await router.replace({ query: { course: draft.id } })
    expect(root.querySelector('.feature h2')?.textContent).toBe('Course preview')
    expect(root.querySelector('.facts')?.textContent).toContain('trainingCenter.draftMark')
    expect(root.querySelectorAll('.lesson')).toHaveLength(2)
    await router.replace({ query: { course: published.id } })
    expect(root.querySelector('select')).toBeNull()
  })

  it('allows draft-only author preview and shows an empty syllabus without a start action', async () => {
    const draft = { ...course('preview'), lessons: [], status: 'draft' }
    mocks.history.mockResolvedValue({ items: [] })
    const { root } = await mount([draft], true)
    expect(root.textContent).toContain('trainingCenter.lessonsEmpty')
    expect(root.querySelector('.count')).toBeNull()
    expect(root.querySelector('.course-action')).toBeNull()
  })

  it('scrolls to a late syllabus position without resetting manual scroll on progress', async () => {
    const { lessons } = course('long')
    const highlight = lessons[1].id
    const rows = ref([lessons[1]])
    const root = document.createElement('div')
    app = createApp(() => h(CourseSyllabus, { classroom: true, highlight, lessons: rows.value }))
    app.mount(root)
    await nextTick()
    const list = root.querySelector('ol')
    const active = list?.querySelector('[aria-current="step"]')
    if (!list || !active) throw new Error('Missing current lesson')
    Object.defineProperty(active, 'offsetTop', { value: 500 })
    rows.value = lessons
    await nextTick()
    expect(list.scrollTop).toBe(444)
    list.scrollTop = 20
    rows.value = lessons.map((item) => ({ ...item, credited_ms: 5000 }))
    await nextTick()
    expect(list.scrollTop).toBe(20)
  })

  it('keeps the full syllabus in a focusable scroll area inside the clipped layout slot', async () => {
    const row = course('long')
    row.lessons = Array.from({ length: 30 }, (_, n) => ({
      ...row.lessons[0],
      id: `part-${n}`,
      sort_order: n,
      title: `Part ${n + 1}`,
    }))
    mocks.history.mockResolvedValue({ items: [] })
    const { root } = await mount([row, course('other')])
    const scroll = root.firstElementChild?.querySelector<HTMLElement>('.course-space')
    expect(scroll?.tabIndex).toBe(0)
    expect(scroll?.querySelectorAll('.lesson')).toHaveLength(30)
    expect(scroll?.textContent).toContain('Part 30')
  })

  it('keeps the numbers and fills each ring from credited time, not the playhead', async () => {
    const row = course('rings')
    Object.assign(row.lessons[0], {
      required_ms: 85_500,
      credited_ms: 42_750,
      max_position_ms: 90_000,
    })
    Object.assign(row.lessons[1], { required_ms: 85_500, credited_ms: 85_500, complete: true })
    mocks.history.mockResolvedValue({ items: [] })
    const { root } = await mount([row, course('other')])
    const active = root.querySelector('.lesson.active .marker')
    const finished = root.querySelector('.lesson.finished .marker')
    expect(active?.textContent?.trim()).toBe('01')
    expect(active?.getAttribute('aria-label')).toBe('Lesson 1 · 50%')
    expect(active?.querySelector('.credit')?.getAttribute('stroke-dashoffset')).toBe('50')
    expect(finished?.textContent?.trim()).toBe('02')
    expect(finished?.querySelector('.credit')?.getAttribute('stroke-dashoffset')).toBe('0')
  })

  it('offers a pending quiz without reporting a completed lesson in the outline or history', async () => {
    const row = course('quiz')
    Object.assign(row.lessons[1], {
      video_complete: true,
      quiz_required: true,
      quiz_score: null,
      credited_ms: 85_000,
      max_position_ms: 90_000,
      resume_ms: 90_000,
      first_gap_ms: 30_000,
    })
    mocks.history.mockResolvedValue({
      items: [
        {
          lesson_id: 'quiz-2',
          lesson_title: 'Lesson 2',
          course_id: 'quiz',
          course_title: 'Course quiz',
          kind: 'completed',
          occurred_at: '2026-12-02T08:00:00Z',
        },
      ],
    })
    const { root } = await mount([row, course('other')])
    const pending = 'trainingCenter.quiz.pending'
    expect(root.querySelector('.destination')?.textContent).toBe(`Lesson 2 · ${pending}`)
    expect(root.querySelector('.lesson.active .state')?.textContent).toContain(pending)
    expect(root.querySelector('.lesson.active .credit')?.getAttribute('stroke-dashoffset')).toBe(
      '1'
    )
    expect(root.querySelector('.lesson.finished')).toBeNull()
    expect(root.querySelector('.event')?.textContent).toContain(pending)
    expect(root.textContent).not.toContain('trainingCenter.activity.completed')
  })

  it('groups the outline, totals durations and keeps upcoming sections disabled', async () => {
    const row = course('outline')
    row.lessons[0].lecture_title = 'First lecture'
    Object.assign(row.lessons[1], {
      lecture_title: 'Second lecture',
      duration_ms: 3_620_000,
      status: 'planned',
      playback: '',
      has_video: false,
    })
    mocks.history.mockResolvedValue({ items: [] })
    const { root } = await mount([row, course('other')])
    expect(root.querySelector('.facts')?.textContent).toContain('01:01:50')
    const headings = root.querySelectorAll('h3')
    expect(headings).toHaveLength(2)
    expect(headings[0].textContent).toContain('01:30')
    expect(headings[1].textContent).toContain('01:00:20')
    expect(root.querySelector('.count')?.textContent).toContain('0/1')
    expect(root.querySelector<HTMLButtonElement>('.lesson.planned')?.disabled).toBe(true)
    expect(root.querySelector('.planned .credit')?.getAttribute('stroke-dashoffset')).toBe('100')
    expect(root.querySelector('.lesson.active')?.textContent).toContain('Lesson 1')
  })

  it('shows the real bookmark, navigates to it and preserves the selected course on Back', async () => {
    const recent = course('recent')
    Object.assign(recent.lessons[1], {
      last_activity_at: '2026-12-01T12:00:00Z',
      resume_ms: 12_000,
      max_position_ms: 33_000,
      credited_ms: 33_000,
    })
    mocks.history.mockResolvedValue({ items: [] })
    const { root, router } = await mount([course('first'), recent])
    const button = root.querySelector<HTMLButtonElement>('.course-action')
    expect(button?.textContent).toContain('trainingCenter.continue')
    expect(button?.textContent).toContain('Lesson 2 · 00:12')
    button?.click()
    await vi.waitFor(() => expect(router.currentRoute.value.params.lessonId).toBe('recent-2'))
    expect(consumeLessonAutoplay(router.options.history, 'recent-2')).toBe(true)
    expect(consumeLessonAutoplay(router.options.history, 'recent-2')).toBe(false)
    router.back()
    await vi.waitFor(() => expect(root.querySelector('select')?.value).toBe('recent'))
    expect(router.currentRoute.value.query.course).toBe('recent')
  })

  it('lets a learner review a finished course and follow history into another course', async () => {
    const completed = course('done')
    for (const lesson of completed.lessons) lesson.complete = true
    mocks.history.mockResolvedValue({
      items: [
        {
          lesson_id: 'other-1',
          lesson_title: 'Introduction',
          course_id: 'other',
          course_title: 'Course other',
          kind: 'started',
          occurred_at: '2026-12-02T08:00:00Z',
        },
      ],
    })
    const { root, router } = await mount([completed, course('other')])
    const select = root.querySelector('select')
    if (!select) throw new Error('Missing course selector')
    expect(root.textContent).toContain('trainingCenter.startLesson')
    select.value = 'done'
    select.dispatchEvent(new Event('change'))
    await vi.waitFor(() => expect(root.textContent).toContain('trainingCenter.review'))
    root.querySelector<HTMLButtonElement>('.activity button')?.click()
    await vi.waitFor(() => expect(router.currentRoute.value.params.lessonId).toBe('other-1'))
    expect(router.options.history.state.courseId).toBe('other')
    router.back()
    await vi.waitFor(() => expect(root.querySelector('select')?.value).toBe('other'))
  })
})
