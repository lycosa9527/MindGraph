import { type App, createApp, nextTick } from 'vue'

import { afterEach, describe, expect, it, vi } from 'vitest'

import TrainingCenterManagePage from '@/pages/TrainingCenterManagePage.vue'
import { studioTasks, taskGroup } from '@/utils/studioDesk'
import type { CenterCourse } from '@/utils/trainingCenterApi'
import {
  PART_SIZE,
  type StudioJob,
  type StudioReview,
  parseStudioCues,
  studioError,
  supportsStudio,
  validateStudioQuiz,
} from '@/utils/trainingCenterStudio'

const mocks = vi.hoisted(() => ({
  request: vi.fn(),
  leave: vi.fn(),
  notify: vi.fn(),
}))
vi.mock('@/utils/apiClient', () => ({ apiRequestJson: mocks.request }))
vi.mock('vue-router', async () => {
  const { reactive } = await import('vue')
  const route = reactive({ query: {} as Record<string, string> })
  const push = ({ query }: { query: Record<string, string> }) => {
    route.query = query
  }
  return {
    useRouter: () => ({ replace: push, push }),
    useRoute: () => {
      route.query = { course: 'course', tab: 'media' }
      return route
    },
    onBeforeRouteUpdate: vi.fn(),
    onBeforeRouteLeave: mocks.leave,
  }
})
vi.mock('@/composables/core/useLanguage', () => ({
  useLanguage: () => ({ t: (key: string) => key }),
}))
vi.mock('@/composables/core/useNotifications', () => ({
  useNotifications: () => ({ successKey: mocks.notify, errorKey: mocks.notify }),
}))
vi.mock('@/components/common/I18nText.vue', () => ({
  default: { props: ['k'], template: '<span>{{ k }}</span>' },
}))

const center = '/api/certification/center'
const studio = `${center}/studio`
const endpoint = `${studio}/jobs/lesson`

function course(id = 'course'): CenterCourse {
  return { id, title: id, summary: '', status: 'draft', sort_order: 0, lessons: [] }
}

function job(overrides: Partial<StudioJob> = {}): StudioJob {
  return {
    id: 'lesson',
    title: 'Example',
    sort_order: 1,
    course_id: 'course',
    size: 20,
    uploaded: 20,
    version: 4,
    state: 'ready',
    error: '',
    duration_ms: 90000,
    thumbnail_url: '/thumbnail',
    has_captions: true,
    has_quiz: true,
    ...overrides,
  }
}

function review(): StudioReview {
  return {
    version: 4,
    cues: Array.from({ length: 20 }, (_, i) => ({ start_ms: i * 1000, text: `Caption ${i}` })),
    questions: Array.from({ length: 20 }, (_, i) => ({
      cue: i,
      stem: `Question ${i}`,
      choices: ['A', 'B', 'C', 'D'],
      correct: 0,
    })),
  }
}

let app: App
let root: HTMLElement

async function mount(
  courses: CenterCourse[],
  items: StudioJob[],
  handler: (url: string, init: RequestInit) => unknown
) {
  mocks.request.mockImplementation(async (url: string, init: RequestInit = {}) => {
    if (url === `${center}/program`)
      return structuredClone({ author: true, watch_percent: 90, courses })
    if (url === `${studio}/jobs`) return structuredClone({ items })
    return handler(url, init)
  })
  root = document.createElement('div')
  document.body.appendChild(root)
  app = createApp(TrainingCenterManagePage)
  app.mount(root)
  await vi.waitFor(() => expect(root.querySelector('.studio')).not.toBeNull())
}

function field<T extends HTMLElement = HTMLInputElement>(selector: string): T {
  const el = root.querySelector<T>(selector)
  if (!el) throw new Error(`Missing ${selector}`)
  return el
}

async function change(selector: string, value: string) {
  const el = field(selector)
  el.value = value
  el.dispatchEvent(new Event(el instanceof HTMLSelectElement ? 'change' : 'input'))
  await nextTick()
}

async function click(selector: string) {
  field<HTMLButtonElement>(selector).click()
  await nextTick()
}

async function pick(...files: File[]) {
  const input = field('.studio input[multiple]')
  Object.defineProperty(input, 'files', { value: files, configurable: true })
  input.dispatchEvent(new Event('change'))
  await nextTick()
}

function mp4(name: string, size = 20): File {
  return new File([new Uint8Array(size)], name, { type: 'video/mp4' })
}

afterEach(() => {
  app?.unmount()
  root?.remove()
  vi.restoreAllMocks()
  vi.clearAllMocks()
  vi.useRealTimers()
})

describe('team studio', () => {
  it('counts a paused local transfer and its server upload only once', () => {
    const active = job({ state: 'uploading', uploaded: 5 })
    const rows = studioTasks({
      jobs: [active, job({ id: 'other-job', course_id: 'other', state: 'ready' })],
      transfers: [
        {
          key: 'local-upload',
          courseId: 'course',
          file: mp4('lesson.mp4'),
          title: 'Lesson',
          order: 1,
          job: active,
          state: 'paused',
          error: '',
          cancel: false,
        },
      ],
    })
    expect(rows.map(taskGroup)).toEqual(['attention', 'review'])
    expect(rows[0].percent).toBe(25)
    expect(rows[1].courseId).toBe('other')
  })

  it('keeps the batch bounded and course-owned through creation and switching', async () => {
    const courses = [course()]
    const items: StudioJob[] = []
    let unblock: () => void = () => undefined
    const gate = new Promise<void>((resolve) => {
      unblock = resolve
    })
    const allocations: string[] = []
    await mount(courses, items, async (url, init) => {
      if (url === `${center}/courses`) {
        courses.push(course('new'))
        return { id: 'new' }
      }
      if (url.endsWith('/jobs')) {
        const data = JSON.parse(String(init.body))
        const courseId = url.split('/').slice(-2)[0]
        allocations.push(`${courseId}:${data.title}:${data.sort_order}`)
        const row = job({
          ...data,
          id: data.title,
          course_id: courseId,
          state: 'uploading',
          uploaded: 0,
        })
        items.push(row)
        await gate
        return { ...row }
      }
      const row = items.find((item) => url.endsWith(`/${item.id}/parts/1`))
      if (!row) throw new Error(url)
      row.state = 'queued'
      row.uploaded = row.size
      return { ...row }
    })
    expect(field('.course-space').dataset.theme).toBe('Udacity')
    await click('[data-panel=publish]')
    expect(field('.publish').disabled).toBe(true)
    await click('[data-panel=media]')
    expect(root.querySelector('.add-lesson')).toBeNull()
    const huge = mp4('large.mp4')
    Object.defineProperty(huge, 'size', { value: 4 * 1024 ** 3 + 1 })
    await pick(mp4('a.mp4'), mp4('b.MP4'), mp4('c.mp4'), mp4('invalid.mov'), huge)
    expect(root.textContent).toContain('trainingCenter.studio.skipped')
    expect(allocations).toEqual(['course:a:1', 'course:b:2'])
    expect(mocks.leave.mock.calls[0][0]()).toBe(false)
    expect(window.dispatchEvent(new Event('beforeunload', { cancelable: true }))).toBe(false)
    await click('header button')
    await change('.details input', 'new')
    await click('.details .course-action')
    await vi.waitFor(() => expect(field('header select').value).toBe('new'))
    expect(root.querySelector('.studio progress')).toBeNull()
    await pick(mp4('d.mp4'))
    expect(allocations).toHaveLength(2)
    await change('header select', 'course')
    expect(root.querySelectorAll('.studio progress')).toHaveLength(3)
    unblock()
    await vi.waitFor(() => expect(mocks.leave.mock.calls[0][0]()).toBe(true))
    expect(allocations).toEqual(['course:a:1', 'course:b:2', 'new:d:1', 'course:c:3'])
    expect(root.querySelectorAll('[data-state="queued"]')).toHaveLength(3)
  })

  it('reuses the original reservation key when the initial upload response is lost', async () => {
    const requests: string[] = []
    const items: StudioJob[] = []
    await mount([course()], items, (url, init) => {
      if (url.endsWith('/jobs')) {
        requests.push(JSON.parse(String(init.body)).request_id)
        if (requests.length === 1) throw new Error('lost response')
        return job({ state: 'uploading', uploaded: 0 })
      }
      const queued = job({ state: 'queued' })
      items.push(queued)
      return queued
    })
    await pick(mp4('video.mp4'))
    await vi.waitFor(() => expect(root.querySelector('.resume')).toBeTruthy())
    await click('.resume')
    await vi.waitFor(() => expect(root.querySelector('[data-state="queued"]')).toBeTruthy())
    expect(requests[0]).toMatch(/^[a-zA-Z0-9_-]{16,64}$/)
    expect(requests).toEqual([requests[0], requests[0]])
  })

  it('reconciles acknowledged bytes before retrying sequential multipart chunks', async () => {
    const size = PART_SIZE * 2 + 17
    const row = job({ size, state: 'uploading', uploaded: 0 })
    const items: StudioJob[] = []
    const parts: Array<[string, string | undefined, number]> = []
    await mount([course()], items, (url, init) => {
      if (url === `${studio}/courses/course/jobs`) {
        items.push(row)
        return { ...row }
      }
      const file = (init.body as FormData).get('file') as File
      parts.push([url, init.method, file.size])
      row.uploaded += file.size
      row.version++
      if (parts.length === 1) throw new Error('lost response')
      if (row.uploaded === size) row.state = 'queued'
      return { ...row }
    })
    await pick(mp4('batch.mp4', size))
    await vi.waitFor(() => expect(field<HTMLProgressElement>('progress').value).toBe(PART_SIZE))
    expect(root.textContent).toContain('trainingCenter.studio.upload_failed')
    await click('.resume')
    await vi.waitFor(() => expect(root.querySelector('[data-state="queued"]')).not.toBeNull())
    expect(parts).toEqual([
      [`${endpoint}/parts/1`, 'PUT', PART_SIZE],
      [`${endpoint}/parts/2`, 'PUT', PART_SIZE],
      [`${endpoint}/parts/3`, 'PUT', 17],
    ])
  })

  it('preserves edits, saves corrected answers with the reviewed version and confirms release separately', async () => {
    const courses = [course(), course('other')]
    const row = job()
    const updates: unknown[] = []
    await mount(courses, [row], (url, init) => {
      if (url === `${endpoint}/review` && !init.method) return review()
      updates.push([url, init.method, JSON.parse(String(init.body))])
      if (init.method === 'PUT') {
        row.title = 'Changed'
        row.sort_order = 7
        row.version++
        return { ...row }
      }
      row.state = 'released'
      courses[0].curriculum_revision = 'course-outline-revision'
      courses[0].lessons.push({
        id: row.id,
        title: row.title,
        playback: 'file',
        status: 'published',
        sort_order: 7,
        chapters: [],
        duration_ms: row.duration_ms,
        has_video: true,
        credited_ms: 0,
        required_ms: 0,
        complete: false,
        resume_ms: 0,
        max_position_ms: 0,
        last_activity_at: null,
      })
      return { ok: true }
    })
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false)
    await click('.review-job')
    await vi.waitFor(() => expect(field('.release').matches(':disabled')).toBe(false))
    await change('.metadata input', 'Changed')
    await change('.metadata input[type=number]', '7')
    await change(
      '.transcript textarea',
      field('.transcript textarea').value.replace('Caption 0', 'Corrected')
    )
    await change('.quiz > label input', 'Updated question')
    await change('.choices input', 'Option A')
    await change('.quiz > label:last-child select', '2')
    expect(field('.release').disabled).toBe(true)
    expect(field('header select').disabled).toBe(true)
    expect(field('[data-panel=details]').disabled).toBe(true)
    expect(mocks.leave.mock.calls[0][0]()).toBe(false)
    await click('.save-review')
    await vi.waitFor(() => expect(field('.release').matches(':disabled')).toBe(false))
    const expected = review()
    expected.cues[0].text = 'Corrected'
    expected.questions[0] = {
      cue: 0,
      stem: 'Updated question',
      choices: ['Option A', 'B', 'C', 'D'],
      correct: 2,
    }
    expect(updates).toEqual([
      [`${endpoint}/review`, 'PUT', { ...expected, title: 'Changed', sort_order: 7 }],
    ])
    await click('.release')
    expect(confirm).toHaveBeenLastCalledWith(expect.stringContaining('trainingCenter.desk.toDraft'))
    expect(updates).toHaveLength(1)
    confirm.mockReturnValue(true)
    await click('.release')
    await vi.waitFor(() => expect(root.querySelector('[data-panel=markers]')).not.toBeNull())
    expect(updates[1]).toEqual([
      `${endpoint}/release`,
      'POST',
      { version: 5, course_status: 'draft' },
    ])
    expect(root.querySelector('.studio')).not.toBeNull()
    await click('[data-panel=markers]')
    expect(root.querySelectorAll('.chapters option')).toHaveLength(1)
    await click('[data-panel=publish]')
    expect(field('.publish').disabled).toBe(false)
    expect(root.textContent).toContain('trainingCenter.draftMark')
    await click('[data-panel=outline]')
    expect(field('.video-title').value).toBe(row.title)
    expect(field('.duration').readOnly).toBe(true)
    expect(field('.video-meta').textContent).toContain('trainingCenter.desk.inDraft')
  })

  it('keeps questions linked by timestamp when an edit removes and adds the same number of cues', async () => {
    const row = job()
    const saves: StudioReview[] = []
    await mount([course()], [row], (_url, init) => {
      if (!init.method) return review()
      saves.push(JSON.parse(String(init.body)))
      row.version++
      return { ...row }
    })
    await click('.review-job')
    await vi.waitFor(() => expect(root.querySelector('.review')).not.toBeNull())
    const transcript = field('.transcript textarea')
    const original = transcript.value
    const shifted = [...original.split('\n').slice(1), '00:20 New caption'].join('\n')
    await change('.transcript textarea', shifted)
    transcript.dispatchEvent(new Event('change'))
    await nextTick()
    const cue = '.quiz > label:first-of-type select'
    expect(field<HTMLSelectElement>(cue).selectedIndex).toBe(-1)
    expect(field('.save-review').disabled).toBe(true)
    await change('.transcript textarea', original)
    expect(field('.release').disabled).toBe(false)
    await change('.transcript textarea', shifted)
    const options = field<HTMLSelectElement>(cue).options
    await change(cue, options[options.length - 1].value)
    await click('.save-review')
    await vi.waitFor(() => expect(saves).toHaveLength(1))
    expect(saves[0].questions.map((q) => q.cue)).toEqual([
      19,
      ...Array.from({ length: 19 }, (_, i) => i),
    ])
  })

  it('keeps a VOD draft accessible when a teammate starts uploading to the course', async () => {
    vi.useFakeTimers()
    const rows: StudioJob[] = []
    await mount([course()], rows, () => undefined)
    await click('.legacy input')
    await change('.add-lesson input', 'Keep my work')
    rows.push(job({ state: 'uploading' }))
    await vi.advanceTimersByTimeAsync(5100)
    expect(field('.add-lesson input').value).toBe('Keep my work')
    expect(root.querySelector('.studio')).toBeNull()
    await click('.add-lesson .secondary')
    await vi.waitFor(() => expect(root.querySelector('.studio')).not.toBeNull())
    expect(field('[data-panel=details]').disabled).toBe(false)
  })

  it('warns that a published course goes live immediately and retains a conflicting review', async () => {
    const current = { ...course(), status: 'published' }
    expect(supportsStudio(current)).toBe(false)
    current.lessons.push({
      id: 'prior',
      title: 'Prior',
      playback: 'file',
      status: 'published',
      duration_ms: 90000,
      has_video: true,
      chapters: [],
      sort_order: 1,
      credited_ms: 0,
      max_position_ms: 0,
      resume_ms: 0,
      last_activity_at: null,
      required_ms: 85500,
      complete: false,
    })
    const row = job()
    await mount([current], [row], (url) => {
      if (url === `${endpoint}/release`) {
        row.version++
        throw new Error('conflict')
      }
      return review()
    })
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(true)
    await click('.review-job')
    await vi.waitFor(() => expect(field('.release').matches(':disabled')).toBe(false))
    await click('.release')
    expect(confirm).toHaveBeenCalledWith(expect.stringContaining('trainingCenter.desk.liveRelease'))
    await vi.waitFor(() => expect(root.textContent).toContain('trainingCenter.studio.conflict'))
    expect(field('.release').disabled).toBe(true)
    expect(field('.metadata input').value).toBe(row.title)
  })

  it('lets authors paste missing captions and explicitly queue question generation', async () => {
    const row = job({
      state: 'failed',
      error: 'captions_failed',
      has_captions: false,
      has_quiz: false,
    })
    const saves: unknown[] = []
    await mount([course()], [row], (_url, init) => {
      if (!init.method) return { version: row.version, cues: [], questions: [] }
      saves.push(JSON.parse(String(init.body)))
      row.state = 'queued'
      return { ...row }
    })
    await click('.review-job')
    await vi.waitFor(() => expect(field('.save-review').disabled).toBe(true))
    const lines = review().cues.map((cue, i) => `${i} ${cue.text}`)
    await change('.transcript textarea', lines.join('\n'))
    await click('.modes button:first-child')
    expect(root.querySelectorAll('.pager option')).toHaveLength(20)
    expect(field('.save-review').disabled).toBe(true)
    await click('.modes button:last-child')
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    await click('.save-review')
    await vi.waitFor(() => expect(root.querySelector('.review')).toBeNull())
    expect(saves).toEqual([
      { title: row.title, sort_order: 1, cues: review().cues, questions: [], version: 4 },
    ])
  })

  it('polls team changes without overwriting an open review', async () => {
    vi.useFakeTimers()
    const row = job()
    await mount([course()], [row], () => review())
    await click('.review-job')
    await vi.waitFor(() => expect(root.querySelector('.review')).not.toBeNull())
    await change('.metadata input', 'Keep this draft')
    row.version++
    await vi.advanceTimersByTimeAsync(5100)
    expect(root.textContent).toContain('trainingCenter.studio.conflict')
    expect(field('.metadata input').value).toBe('Keep this draft')
    expect(field('.save-review').disabled).toBe(true)
    expect(field('.release').disabled).toBe(true)
  })

  it('uses the displayed version for cover, retry and discard actions', async () => {
    const rows = [job({ state: 'failed', duration_ms: 0 })]
    const actions: unknown[] = []
    await mount([course()], rows, (url, init) => {
      actions.push([url, JSON.parse(String(init.body))])
      if (url.endsWith('/discard')) rows.pop()
      return { ok: true }
    })
    expect(field<HTMLImageElement>('.thumb img').getAttribute('src')).toBe('/thumbnail')
    expect(root.querySelector('.review-job')).toBeNull()
    await click('.set-cover')
    await vi.waitFor(() => expect(field('.retry').matches(':disabled')).toBe(false))
    await click('.retry')
    await vi.waitFor(() => expect(field('.studio .danger').matches(':disabled')).toBe(false))
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    await click('.studio .danger')
    await vi.waitFor(() => expect(root.querySelector('.studio .row')).toBeNull())
    expect(actions).toEqual(
      ['cover', 'retry', 'discard'].map((action) => [`${endpoint}/${action}`, { version: 4 }])
    )
  })
})

describe('review validation', () => {
  it('rejects fractional, duplicate and out-of-range times and incomplete or duplicate quizzes', () => {
    expect(parseStudioCues('0 Start\n1:02:01 End', 4000000)?.[1].start_ms).toBe(3721000)
    for (const lines of [
      '1.3 Text',
      '1 First\n1 Second',
      '1:00 End',
      '1:99 Invalid',
      '1 No\nnewline',
    ]) {
      expect(parseStudioCues(lines, 60000)).toBeNull()
    }
    const { questions, cues } = review()
    expect(validateStudioQuiz(questions, cues)).toBe('')
    expect(validateStudioQuiz(questions.slice(1), cues)).toContain('bad_quiz')
    questions[0].cue = 1
    expect(validateStudioQuiz(questions, cues)).toContain('duplicate_question')
    questions[0].correct = 4
    expect(validateStudioQuiz(questions, cues)).toContain('bad_quiz')
    expect(studioError(new Error('private/internal/path'))).toBe(
      'trainingCenter.studio.requestFailed'
    )
  })
})
