import { createApp, h, nextTick } from 'vue'
import { RouterView, createMemoryHistory, createRouter } from 'vue-router'

import { afterEach, describe, expect, it, vi } from 'vitest'

import { trainingCenterRoutes } from '@/router/trainingCenter'
import type { BeatResult, CenterLesson } from '@/utils/trainingCenterApi'
import { lessonLocation } from '@/utils/trainingCenterNavigation'

const mocks = vi.hoisted(() => ({
  program: vi.fn(),
  lesson: vi.fn(),
  beat: vi.fn<(...args: unknown[]) => Promise<BeatResult>>(),
  advance: vi.fn(),
  study: vi.fn(),
  attach: vi.fn(),
}))
vi.mock('@/utils/trainingCenterApi', () => ({
  fetchTrainingProgram: mocks.program,
  fetchTrainingLesson: mocks.lesson,
  trainingLessonMediaPath: () => '/media',
  beatTrainingLesson: mocks.beat,
  advanceLessonQuiz: mocks.advance,
}))
vi.mock('@/utils/trainingCenterStudy', () => ({
  fetchLessonStudy: mocks.study,
  activeCue: () => undefined,
}))
vi.mock('@/composables/core/useLanguage', () => ({
  useLanguage: () => ({ isZh: { value: true }, t: (key: string) => key }),
}))
vi.mock('@/composables/core/useNotifications', () => ({
  useNotifications: () => ({ errorKey: vi.fn() }),
}))
vi.mock('@/components/common/I18nText.vue', () => ({
  default: { props: ['k'], template: '<span>{{ k }}</span>' },
}))
vi.mock('@/components/trainingCenter/CourseVideoControls.vue', () => ({
  default: { template: '<div />' },
}))
vi.mock('hls.js', () => ({
  default: class {
    static isSupported = () => true
    static Events = { ERROR: 'error', MANIFEST_PARSED: 'parsed' }
    on = vi.fn()
    loadSource = vi.fn()
    attachMedia = mocks.attach
    destroy = vi.fn()
  },
}))

const progress: BeatResult = {
  accepted: true,
  snap_to_ms: null,
  resume_ms: 99_000,
  max_position_ms: 99_000,
  watched_ranges: [
    [0, 45_000],
    [50_000, 99_000],
  ],
  first_gap_ms: 45_000,
  credited_ms: 94_000,
  required_ms: 95_000,
  last_activity_at: null,
  video_complete: false,
  quiz_required: true,
  quiz_score: null,
  quiz_answered: 0,
  complete: false,
}
const watched: BeatResult = {
  ...progress,
  watched_ranges: [
    [0, 45_000],
    [50_000, 100_000],
  ],
  credited_ms: 95_000,
  resume_ms: 100_000,
  max_position_ms: 100_000,
  video_complete: true,
}

let app: ReturnType<typeof createApp>

async function mount(initial = progress, between: Partial<CenterLesson>[] = []) {
  const lesson: CenterLesson = {
    ...initial,
    id: 'first',
    title: 'First',
    status: 'published',
    duration_ms: 100_000,
    sort_order: 1,
    has_video: true,
    playback: 'file',
    chapters: [],
  }
  const other = { ...lesson, id: 'second', title: 'Second', quiz_required: false }
  mocks.program.mockImplementation(async () => ({
    author: true,
    courses: [
      {
        id: 'course-a',
        status: 'published',
        lessons: [{ ...lesson }, ...between.map((item) => ({ ...lesson, ...item })), { ...other }],
      },
    ],
  }))
  mocks.lesson.mockImplementation(async (id: string) => ({ ...(id === 'first' ? lesson : other) }))
  mocks.beat.mockResolvedValue(initial)
  mocks.advance.mockResolvedValue({
    index: 20,
    total: 20,
    token: 'last',
    stem: 'Last question',
    choices: ['A', 'B'],
  })
  mocks.study.mockRejectedValue(new Error('offline'))
  vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(() => {})
  vi.spyOn(HTMLMediaElement.prototype, 'load').mockImplementation(() => {})
  const play = vi.spyOn(HTMLMediaElement.prototype, 'play').mockResolvedValue()
  const router = createRouter({
    history: createMemoryHistory(),
    routes: trainingCenterRoutes,
  })
  await router.push(lessonLocation('first', 'course-a'))
  const root = document.createElement('div')
  document.body.appendChild(root)
  app = createApp({
    render() {
      const route = router.currentRoute.value
      return h(RouterView, { key: route.meta.viewKey ?? route.path })
    },
  })
  app.use(router).mount(root)
  await vi.waitFor(() => expect(mocks.attach).toHaveBeenCalledOnce())
  const video = root.querySelector('video')
  if (!video) throw new Error('Missing video')
  const fire = (type: string) => video.dispatchEvent(new Event(type))
  fire('loadedmetadata')
  fire('seeked')
  root.querySelector<HTMLButtonElement>('.toggle')?.click()
  await nextTick()
  const tabs = root.querySelectorAll<HTMLButtonElement>('[role=tab]')
  const quiz = () => root.querySelector('.lesson-quiz')
  return { root, router, video, fire, tabs, play, quiz, lesson, other }
}

afterEach(() => {
  app?.unmount()
  document.body.replaceChildren()
  Reflect.deleteProperty(document, 'fullscreenElement')
  Reflect.deleteProperty(document, 'exitFullscreen')
})

describe('lesson quiz player integration', () => {
  it('skips drafts and planned sections in classroom navigation for authors', async () => {
    const { root, router } = await mount(progress, [
      { id: 'draft', title: 'Draft', status: 'draft' },
      { id: 'planned', title: 'Planned', status: 'planned', has_video: false, playback: '' },
    ])
    expect(root.querySelectorAll('.lesson')).toHaveLength(3)
    expect(root.querySelector<HTMLButtonElement>('.lesson.planned')?.disabled).toBe(true)
    root.querySelector<HTMLButtonElement>('.actions .course-action')?.click()
    await vi.waitFor(() => expect(router.currentRoute.value.params.lessonId).toBe('second'))
    expect(router.options.history.state.courseId).toBe('course-a')
    await vi.waitFor(() => expect(mocks.attach).toHaveBeenCalledTimes(2))
    root.querySelector<HTMLButtonElement>('.actions .back')?.click()
    await vi.waitFor(() => expect(router.currentRoute.value.params.lessonId).toBe('first'))
    expect(mocks.program).toHaveBeenCalledOnce()
  })

  it('returns to the originating course if only the lesson detail loaded', async () => {
    mocks.program.mockRejectedValueOnce(new Error('offline'))
    const { root, router } = await mount()
    mocks.program.mockResolvedValueOnce({ courses: [] })
    root.querySelector<HTMLButtonElement>('.classroom-head .back')?.click()
    await vi.waitFor(() => expect(router.currentRoute.value.name).toBe('TrainingCenterCourses'))
    expect(router.currentRoute.value.query.course).toBe('course-a')
  })

  it('restores a released player with fresh progress but no second autoplay', async () => {
    const { root, video, fire, play, lesson, other } = await mount()
    window.dispatchEvent(new PageTransitionEvent('pageshow'))
    expect(mocks.lesson).toHaveBeenCalledOnce()
    fire('playing')
    window.dispatchEvent(new PageTransitionEvent('pagehide', { persisted: true }))
    await vi.waitFor(() => expect(mocks.beat.mock.calls.at(-1)?.[3]).toBe('release'))
    lesson.resume_ms = 12_000
    other.complete = true
    window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true }))
    await vi.waitFor(() => expect(mocks.attach).toHaveBeenCalledTimes(2))
    expect(play).toHaveBeenCalledOnce()
    expect(root.querySelector('.finished .title')?.textContent).toContain('Second')
    const restored = root.querySelector('video')
    if (!restored || restored === video) throw new Error('Expected a new player')
    restored.dispatchEvent(new Event('loadedmetadata'))
    restored.dispatchEvent(new Event('seeked'))
    expect(restored.currentTime).toBe(12)
    restored.dispatchEvent(new Event('playing'))
    await vi.waitFor(() => expect(mocks.beat.mock.calls.at(-1)?.[3]).toBe('watch'))
    expect(mocks.beat.mock.calls.at(-1)?.[1]).not.toBe(mocks.beat.mock.calls[0][1])
  })

  it('retains fresh detail over a late syllabus when leaving without playing', async () => {
    const pending = Promise.withResolvers<unknown>()
    mocks.program.mockReturnValueOnce(pending.promise)
    const { root, router, lesson, other } = await mount({
      ...watched,
      complete: true,
      quiz_score: 0,
    })
    pending.resolve({ courses: [{ lessons: [{ ...lesson, ...progress }, other] }] })
    await vi.waitFor(() => expect(root.querySelectorAll('.lesson')).toHaveLength(2))
    await router.push(lessonLocation('second'))
    await vi.waitFor(() => expect(mocks.attach).toHaveBeenCalledTimes(2))
    root.querySelector<HTMLButtonElement>('.toggle')?.click()
    await nextTick()
    expect(root.querySelector('.finished .title')?.textContent).toContain('First')
    expect(mocks.program).toHaveBeenCalledOnce()
    expect(mocks.beat).not.toHaveBeenCalled()
  })

  it('opens only on ended, then unlocks on the final heartbeat without completing the lesson', async () => {
    const { root, video, fire, tabs, quiz } = await mount()
    expect(tabs).toHaveLength(4)
    expect(tabs[2].textContent).toContain('trainingCenter.study.map')
    expect(tabs[3].textContent).toContain('trainingCenter.study.quiz')
    expect(root.textContent).toContain('trainingCenter.study.unavailable')
    const scroll = vi.fn()
    tabs[3].scrollIntoView = scroll
    const exit = vi.fn().mockResolvedValue(undefined)
    Object.defineProperty(document, 'fullscreenElement', {
      configurable: true,
      value: root.querySelector('.stage'),
    })
    Object.defineProperty(document, 'exitFullscreen', { configurable: true, value: exit })
    const final = Promise.withResolvers<BeatResult>()
    mocks.beat.mockResolvedValueOnce(progress).mockReturnValueOnce(final.promise)
    fire('playing')
    video.currentTime = 100
    fire('pause')
    await vi.waitFor(() => expect(mocks.beat).toHaveBeenCalledTimes(2))
    expect(tabs[0].tabIndex).toBe(0)
    expect(quiz()).toBeNull()
    fire('ended')
    await vi.waitFor(() => expect(quiz()?.textContent).toContain('trainingCenter.quiz.locked'))
    expect(mocks.advance).not.toHaveBeenCalled()
    expect(exit).toHaveBeenCalledOnce()
    expect(scroll).toHaveBeenCalledOnce()
    expect(document.activeElement).toBe(tabs[3])
    expect(root.textContent).not.toContain('trainingCenter.study.unavailable')
    expect(mocks.beat).toHaveBeenCalledTimes(2)
    final.resolve(watched)
    await vi.waitFor(() => expect(quiz()?.textContent).toContain('Last question'))
    expect(mocks.advance).toHaveBeenCalledOnce()
    expect(root.querySelector('.gap')).toBeNull()
    expect(root.querySelector('.context')?.textContent).toContain('trainingCenter.quiz.pending')
    expect(root.querySelector('.active .state')?.textContent).toContain(
      'trainingCenter.quiz.pending'
    )
    expect(root.querySelector('.active .credit')?.getAttribute('stroke-dashoffset')).toBe('1')
    expect(root.querySelector('.finished')).toBeNull()
  })

  it('keeps the quiz locked with gaps and offers a replay at the first missing section', async () => {
    const { root, video, fire, quiz } = await mount()
    fire('playing')
    video.currentTime = 100
    fire('ended')
    await vi.waitFor(() => expect(quiz()?.textContent).toContain('trainingCenter.quiz.locked'))
    expect(mocks.advance).not.toHaveBeenCalled()
    expect(root.querySelector('.gap')?.textContent).toContain('00:45')
    root.querySelector<HTMLButtonElement>('.gap')?.click()
    expect(video.currentTime).toBe(45)
    expect(root.querySelector('.pending')).toBeNull()
  })

  it('keeps the current tab on a qualifying pause even without range data', async () => {
    const { root, fire, tabs, video, quiz } = await mount({
      ...progress,
      watched_ranges: undefined,
    })
    mocks.beat.mockResolvedValueOnce(progress).mockResolvedValueOnce(watched)
    tabs[1].click()
    fire('playing')
    video.currentTime = 99.5
    fire('pause')
    await vi.waitFor(() => expect(root.querySelector('.context .pending')).toBeTruthy())
    expect(tabs[1].tabIndex).toBe(0)
    expect(quiz()).toBeNull()
    expect(mocks.advance).not.toHaveBeenCalled()
    root.querySelector<HTMLButtonElement>('.context .pending')?.click()
    await vi.waitFor(() => expect(quiz()?.textContent).toContain('Last question'))
  })

  it('preserves the quiz on keyboard switches and keeps a zero score across a late beat and navigation', async () => {
    const { root, router, video, fire, tabs, play, quiz } = await mount(watched)
    expect(play).not.toHaveBeenCalled()
    expect(video.currentTime).toBe(0)
    expect(quiz()).toBeNull()
    const key = (tab: number, value: string) =>
      tabs[tab].dispatchEvent(new KeyboardEvent('keydown', { key: value, bubbles: true }))
    key(0, 'End')
    await vi.waitFor(() => expect(quiz()?.textContent).toContain('Last question'))
    const first = quiz()
    first?.querySelector<HTMLInputElement>('input[type=radio]')?.click()
    key(3, 'ArrowRight')
    await nextTick()
    expect(tabs[0].tabIndex).toBe(0)
    key(0, 'ArrowLeft')
    await nextTick()
    expect(quiz()).toBe(first)
    expect(tabs[3].tabIndex).toBe(0)
    expect(quiz()?.querySelector<HTMLInputElement>('input[type=radio]')?.checked).toBe(true)
    expect(mocks.advance).toHaveBeenCalledOnce()
    const stale = Promise.withResolvers<BeatResult>()
    mocks.beat.mockReturnValueOnce(stale.promise)
    fire('playing')
    await vi.waitFor(() => expect(mocks.beat).toHaveBeenCalledOnce())
    mocks.advance.mockResolvedValueOnce({ total: 20, correct: 0 })
    quiz()?.querySelector<HTMLButtonElement>('button[type=submit]')?.click()
    await vi.waitFor(() => expect(quiz()?.textContent).toContain('trainingCenter.quiz.finished'))
    expect(root.querySelector('.context .complete')).toBeTruthy()
    expect(root.querySelector('.finished .credit')?.getAttribute('stroke-dashoffset')).toBe('0')
    stale.resolve(watched)
    await router.push(lessonLocation('second'))
    await vi.waitFor(() => expect(mocks.attach).toHaveBeenCalledTimes(2))
    root.querySelector<HTMLButtonElement>('.toggle')?.click()
    await nextTick()
    expect(root.querySelector('.finished .title')?.textContent).toContain('First')
    expect(root.querySelectorAll('[role=tab]')).toHaveLength(3)
    root.querySelector('video')?.dispatchEvent(new Event('ended'))
    await nextTick()
    expect(quiz()).toBeNull()
    expect(mocks.program).toHaveBeenCalledOnce()
  })
})
