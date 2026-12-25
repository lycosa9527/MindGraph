import { type App, createApp, nextTick } from 'vue'

import { afterEach, describe, expect, it, vi } from 'vitest'

import CourseLanding from '@/components/trainingCenter/CourseLanding.vue'
import TrainingCenterManagePage from '@/pages/TrainingCenterManagePage.vue'
import type { CenterCourse } from '@/utils/trainingCenterApi'
import { formatChapterLines, parseChapterLines } from '@/utils/trainingCenterChapters'

const mocks = vi.hoisted(() => ({
  fetch: vi.fn(),
  create: vi.fn(),
  update: vi.fn(),
  upload: vi.fn(),
  remove: vi.fn(),
  addLesson: vi.fn(),
  removeLesson: vi.fn(),
  chapters: vi.fn(),
  notify: vi.fn(),
  leave: vi.fn(),
  courseId: 'shared',
}))
vi.mock('@/utils/trainingCenterApi', () => ({
  fetchTrainingProgram: mocks.fetch,
  createTrainingCourse: mocks.create,
  updateTrainingCourse: mocks.update,
  uploadTrainingCourseCover: mocks.upload,
  deleteTrainingCourse: mocks.remove,
  createTrainingLesson: mocks.addLesson,
  deleteTrainingLesson: mocks.removeLesson,
  saveTrainingChapters: mocks.chapters,
  saveTrainingOutline: vi.fn(),
}))
vi.mock('vue-router', async () => {
  const { reactive } = await import('vue')
  const route = reactive({ query: {} as Record<string, string> })
  const push = ({ query }: { query: Record<string, string> }) => {
    route.query = query
  }
  return {
    useRouter: () => ({ replace: push, push }),
    useRoute: () => {
      route.query = { course: mocks.courseId, tab: 'details' }
      return route
    },
    onBeforeRouteUpdate: vi.fn(),
    onBeforeRouteLeave: mocks.leave,
    RouterLink: { template: '<a><slot /></a>' },
  }
})
vi.mock('@/composables/core/useLanguage', () => ({
  useLanguage: () => ({ currentLanguage: { value: 'en' }, t: (key: string) => key }),
}))
vi.mock('@/composables/core/useNotifications', () => ({
  useNotifications: () => ({ successKey: mocks.notify, errorKey: mocks.notify }),
}))
vi.mock('@/components/common/I18nText.vue', () => ({
  default: { props: ['k'], template: '<span>{{ k }}</span>' },
}))

function course(id: string, shared = false): CenterCourse {
  return {
    id,
    title: `Course ${id}`,
    summary: '',
    status: shared ? 'published' : 'draft',
    sort_order: 4,
    outline_revision: shared ? 'revision' : undefined,
    lessons: [1, 2].map((n) => ({
      id: `${id}-${n}`,
      title: `Lesson ${n}`,
      lecture_title: shared ? 'Lecture' : undefined,
      duration_ms: 90_000,
      credited_ms: 0,
      max_position_ms: 0,
      resume_ms: 0,
      required_ms: 85_500,
      last_activity_at: null,
      complete: false,
      status: shared && n === 2 ? 'planned' : 'published',
      sort_order: n,
      playback: shared ? (n === 2 ? '' : 'file') : 'vod',
      has_video: !shared || n === 1,
      chapters: [{ id: `chapter-${n}`, title: `Intro ${n}`, start_ms: 500 }],
    })),
  }
}

let app: App
let root: HTMLElement
async function mount(courses = [course('shared', true), course('local')]) {
  mocks.courseId = courses[0].id
  mocks.fetch.mockImplementation(async () => ({
    author: true,
    watch_percent: 90,
    courses: structuredClone(courses),
  }))
  root = document.createElement('div')
  document.body.appendChild(root)
  app = createApp(TrainingCenterManagePage)
  app.mount(root)
  await vi.waitFor(() => expect(root.querySelector('.details, [role="alert"]')).not.toBeNull())
}

function field(selector: string) {
  const el = root.querySelector<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>(
    selector
  )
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
  const button = root.querySelector<HTMLButtonElement>(selector)
  if (!button) throw new Error(`Missing ${selector}`)
  button.click()
  await nextTick()
}

afterEach(() => {
  app?.unmount()
  root?.remove()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  vi.clearAllMocks()
})

describe('course management', () => {
  it('offers a focusable scroll area and recovers after the initial fetch fails', async () => {
    mocks.fetch.mockRejectedValueOnce(new Error('offline'))
    await mount()
    expect(root.querySelector('.min-h-0.flex-1 > .course-space[tabindex="0"]')).not.toBeNull()
    await click('[role="alert"] button')
    await vi.waitFor(() =>
      expect(root.querySelector('.course-shell .course-panel.details')).not.toBeNull()
    )
    expect(root.textContent).not.toContain('trainingCenter.settingsTitle')
  })

  it('mounts only the active course tool and keeps planned lessons out of markers', async () => {
    await mount()
    expect(root.querySelector('.publish, .video, .chapters, .danger')).toBeNull()
    await click('[data-panel=outline]')
    expect(root.querySelectorAll('.video')).toHaveLength(2)
    expect(root.querySelector('.details, .chapters')).toBeNull()
    await click('[data-panel=markers]')
    expect(root.querySelectorAll('.chapters option')).toHaveLength(1)
    expect(root.querySelector('.danger, .add-lesson')).toBeNull()
    await change('header select', 'local')
    await click('[data-panel=details]')
    expect(field('.details input').value).toBe('Course local')
    expect(root.querySelector('.details .danger')).not.toBeNull()
    expect(root.querySelector('[data-panel=outline]')).toBeNull()
    await click('[data-panel=media]')
    expect(root.querySelector('.add-lesson')).not.toBeNull()
    expect(root.querySelectorAll('.chapters option')).toHaveLength(2)
    expect(root.querySelector('.chapters .danger')).not.toBeNull()
    await click('[data-panel=publish]')
    expect(root.querySelector('.details, .chapters, .add-lesson')).toBeNull()
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(true)
    await click('.publish')
    expect(confirm).toHaveBeenCalledWith(expect.stringContaining('trainingCenter.desk.impact'))
    expect(mocks.update).toHaveBeenCalledExactlyOnceWith('local', {
      title: 'Course local',
      summary: '',
      sort_order: 4,
      status: 'published',
    })
  })

  it('keeps stale course edits until the author explicitly reloads', async () => {
    const current = { ...course('local'), edit_revision: 'initial' }
    await mount([current])
    await change('.details input', 'My title')
    current.title = 'New team title'
    mocks.update.mockRejectedValueOnce(new Error('conflict'))
    await click('.details .course-action')
    await vi.waitFor(() => expect(root.textContent).toContain('trainingCenter.desk.conflict'))
    expect(mocks.update).toHaveBeenCalledWith(
      'local',
      expect.objectContaining({ edit_revision: 'initial' })
    )
    expect(field('.details input').value).toBe('My title')
    await click('.details [role=alert] button')
    await vi.waitFor(() => expect(field('.details input').value).toBe('New team title'))
  })

  it('guards unsaved edits and does not publish stale metadata over them', async () => {
    await mount()
    await change('.details input', '  Updated title  ')
    expect(field('header select').disabled).toBe(true)
    expect(field('[data-panel=markers]').disabled).toBe(true)
    expect(field('[data-panel=outline]').disabled).toBe(true)
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false)
    expect(mocks.leave.mock.calls[0][0]()).toBe(false)
    expect(confirm).toHaveBeenCalledWith('trainingCenter.leaveCourse')
    await click('[data-panel=publish]')
    expect(root.querySelector('.publish')).toBeNull()
    expect(mocks.update).not.toHaveBeenCalled()
    mocks.update.mockRejectedValueOnce(new Error('offline'))
    await click('.details .course-action')
    await vi.waitFor(() => expect(mocks.notify).toHaveBeenCalledWith('training.builder.saveFailed'))
    expect(field('.details input').value.trim()).toBe('Updated title')
    expect(mocks.update).toHaveBeenCalledExactlyOnceWith('shared', {
      title: 'Updated title',
      summary: '',
      sort_order: 4,
      status: 'published',
    })
    await click('.details .form-actions:last-child .secondary')
    expect(field('.details input').value).toBe('Course shared')
    expect(field('header select').disabled).toBe(false)
  })

  it('retries a failed cover upload without repeating the successful metadata update', async () => {
    await mount()
    const revoke = vi.fn()
    vi.stubGlobal('URL', { createObjectURL: () => 'blob:preview', revokeObjectURL: revoke })
    await change('.details input', 'Updated title')
    const cover = field('.cover input')
    const file = new File(['image'], 'cover.webp', { type: 'image/webp' })
    Object.defineProperty(cover, 'files', { value: [file] })
    cover.dispatchEvent(new Event('change'))
    await nextTick()
    mocks.upload.mockRejectedValueOnce(new Error('bad_cover'))
    await click('.details .course-action')
    await vi.waitFor(() => expect(mocks.notify).toHaveBeenCalledWith('trainingCenter.badCover'))
    expect(root.querySelector('.preview img')?.getAttribute('src')).toBe('blob:preview')
    await click('.details .course-action')
    await vi.waitFor(() => expect(revoke).toHaveBeenCalledWith('blob:preview'))
    expect(mocks.update).toHaveBeenCalledTimes(1)
    expect(mocks.upload).toHaveBeenCalledTimes(2)
    expect(mocks.upload).toHaveBeenLastCalledWith('shared', file)
  })

  it('opens the new draft even when the first refresh has to be retried', async () => {
    const courses = [course('old')]
    await mount(courses)
    await click('header button')
    expect(root.querySelector('.publish, .add-lesson, .chapters')).toBeNull()
    await change('.details input', 'Course new')
    courses.push(course('new'))
    mocks.create.mockResolvedValueOnce({ id: 'new' })
    mocks.fetch.mockRejectedValueOnce(new Error('offline'))
    await click('.details .course-action')
    await vi.waitFor(() => expect(root.querySelector('[role="alert"] button')).not.toBeNull())
    await click('[role="alert"] button')
    await vi.waitFor(() => expect(field('header select').value).toBe('new'))
    expect(mocks.create).toHaveBeenCalledExactlyOnceWith({
      title: 'Course new',
      summary: '',
      status: 'draft',
    })
    expect(field('.chapters select').value).toBe('new-1')
  })

  it('resets successful lesson input and never reuses a deleted chapter target', async () => {
    const local = course('local')
    await mount([local])
    await click('[data-panel=media]')
    await change('.add-lesson input', 'Third lesson')
    const media = '.add-lesson input[maxlength="128"]'
    expect(field(media).required).toBe(true)
    expect(field('.add-lesson .course-action').disabled).toBe(true)
    await change(media, '   ')
    root.querySelector('.add-lesson')?.dispatchEvent(new Event('submit'))
    expect(mocks.addLesson).not.toHaveBeenCalled()
    await change(media, '  video-3  ')
    local.lessons.push({ ...local.lessons[0], id: 'third', title: 'Third lesson', chapters: [] })
    mocks.addLesson.mockResolvedValueOnce({ id: 'third' })
    await click('.add-lesson .course-action')
    expect(mocks.addLesson).toHaveBeenCalledWith(
      expect.objectContaining({ vod_media_id: 'video-3', status: 'published' })
    )
    await vi.waitFor(() => expect(field('.chapters select').value).toBe('third'))
    expect(field('.add-lesson input').value).toBe('')
    expect(field(media).value).toBe('')
    expect(field('.chapters textarea').value).toBe('')
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    local.lessons.pop()
    await click('.chapters .danger')
    await vi.waitFor(() => expect(field('.chapters select').value).toBe('local-1'))
    expect(mocks.removeLesson).toHaveBeenCalledExactlyOnceWith('third')
    expect(field('.chapters textarea').value).toBe('0.500 Intro 1')
  })

  it('keeps invalid chapter drafts local and saves the selected lesson with millisecond precision', async () => {
    await mount([course('local')])
    await click('[data-panel=media]')
    await change('.chapters select', 'local-2')
    expect(field('.chapters textarea').value).toBe('0.500 Intro 2')
    await change('.chapters textarea', '1:99 Test')
    expect(field('.chapters select').disabled).toBe(true)
    await click('.chapters .course-action')
    expect(mocks.chapters).not.toHaveBeenCalled()
    await change('.chapters textarea', '0.500 Intro 2\n1:01.2 Example')
    await click('.chapters .course-action')
    expect(mocks.chapters).toHaveBeenCalledExactlyOnceWith('local-2', [
      { title: 'Intro 2', start_ms: 500 },
      { title: 'Example', start_ms: 61_200 },
    ])
  })
})

describe('course chapter limits', () => {
  it('matches server bounds while allowing an author to clear the chapter list', () => {
    const rows = [{ title: 'Example', start_ms: 3_601_234 }]
    expect(parseChapterLines(formatChapterLines(rows))).toEqual(rows)
    expect(parseChapterLines('')).toEqual([])
    expect(parseChapterLines('480:00.001 Over')).toBeNull()
    expect(parseChapterLines(`0 ${'字'.repeat(81)}`)).toBeNull()
    expect(parseChapterLines('0 Start\n'.repeat(41))).toBeNull()
  })
})

describe('course availability', () => {
  it('labels upcoming lessons and avoids dead history links and playback buttons', () => {
    const selected = course('soon', true)
    selected.lessons = selected.lessons.slice(1)
    root = document.createElement('div')
    app = createApp(CourseLanding, {
      courses: [selected],
      selected,
      historyLoading: false,
      history: [{ course_id: selected.id, lesson_id: 'removed' }],
    })
    app.mount(root)
    expect(root.querySelector('.planned .state')?.textContent).toContain('trainingCenter.planned')
    expect(root.querySelector('.lesson:disabled')).not.toBeNull()
    expect(root.querySelector('.feature .course-action, .activity button')).toBeNull()
  })
})
