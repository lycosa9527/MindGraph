import { createApp, nextTick } from 'vue'

import { afterEach, describe, expect, it, vi } from 'vitest'

import TrainingCenterManagePage from '@/pages/TrainingCenterManagePage.vue'
import type { CenterCourse, OutlineItem } from '@/utils/trainingCenterApi'
import {
  durationText,
  editLectures,
  moveItem,
  parseVideoDuration,
  renumberLectures,
  serializeOutline,
} from '@/utils/trainingCenterOutline'

const mocks = vi.hoisted(() => ({
  fetch: vi.fn(),
  save: vi.fn(),
  leave: vi.fn(),
  notify: vi.fn(),
  redirect: vi.fn(),
}))
vi.mock('@/utils/trainingCenterApi', () => ({
  fetchTrainingProgram: mocks.fetch,
  saveTrainingOutline: mocks.save,
}))
vi.mock('vue-router', () => ({
  useRoute: () => ({ query: { course: 'course' } }),
  onBeforeRouteUpdate: vi.fn(),
  useRouter: () => ({ replace: mocks.redirect }),
  onBeforeRouteLeave: mocks.leave,
}))
vi.mock('@/composables/core/useLanguage', () => ({
  useLanguage: () => ({ t: (key: string) => key }),
}))
vi.mock('@/composables/core/useNotifications', () => ({
  useNotifications: () => ({ successKey: mocks.notify, errorKey: mocks.notify }),
}))
vi.mock('@/components/common/I18nText.vue', () => ({
  default: { props: ['k'], template: '<span>{{ k }}</span>' },
}))

function course(): CenterCourse {
  return {
    id: 'course',
    title: 'Course',
    summary: '',
    status: 'published',
    sort_order: 0,
    outline_revision: 'initial',
    lessons: Array.from({ length: 30 }, (_, index) => ({
      id: `v${index}`,
      title: `Video ${index}`,
      lecture_title: `Group ${Math.floor(index / 3) + 1}`,
      duration_ms: 794_240,
      credited_ms: 0,
      max_position_ms: 0,
      resume_ms: 0,
      last_activity_at: null,
      required_ms: 0,
      complete: false,
      sort_order: index,
      status: index ? 'planned' : 'published',
      has_video: index === 0,
      playback: index ? '' : 'file',
      chapters: [],
    })),
  }
}

describe('outline drafts', () => {
  it('retains newly released lessons without section titles', () => {
    const lessons = course().lessons.slice(0, 3)
    lessons[0].lecture_title = ''
    lessons[1].lecture_title = 'Basics'
    lessons[2].lecture_title = undefined
    const rows = serializeOutline(editLectures(lessons, 'First section'))
    expect(rows?.map((row) => row.id)).toEqual(['v0', 'v1', 'v2'])
    expect(rows?.map((row) => row.lecture_title)).toEqual(['First section', 'Basics', 'Basics'])
  })
  it('round-trips milliseconds and rejects invalid or out-of-range durations', () => {
    for (const ms of [1, 794_240, 3_676_124, 28_800_000]) {
      expect(parseVideoDuration(durationText(ms))).toBe(ms)
    }
    expect(parseVideoDuration('1:03.2')).toBe(63_200)
    for (const value of ['1', '00:00', '12:61', '0:62:30', '08:00:00.001', '-2:00']) {
      expect(parseVideoDuration(value)).toBeNull()
    }
  })

  it('renumbers only the original numbered headings and keeps the video IDs', () => {
    const groups = editLectures(course().lessons)
    groups[0].title = '第1讲 · Intro'
    groups[1].title = '第2讲 · Basics'
    moveItem(groups, 0, 1)
    renumberLectures(groups)
    expect(groups.map((g) => g.title).slice(0, 3)).toEqual([
      '第1讲 · Basics',
      '第2讲 · Intro',
      'Group 3',
    ])
    expect(serializeOutline(groups)?.[0].id).toBe('v3')
    groups[2].title = groups[0].title
    expect(serializeOutline(groups)).toBeNull()
  })
})

let app: ReturnType<typeof createApp>
async function mount(author = true) {
  mocks.fetch.mockResolvedValue({ author, courses: [course()] })
  const root = document.createElement('div')
  document.body.appendChild(root)
  app = createApp(TrainingCenterManagePage)
  app.mount(root)
  await vi.waitFor(() => {
    if (author) expect(root.querySelector('.outline-editor')).not.toBeNull()
    else expect(mocks.redirect).toHaveBeenCalled()
  })
  return root
}

async function change(root: HTMLElement, selector: string, value: string) {
  const field = root.querySelector<HTMLInputElement | HTMLSelectElement>(selector)
  if (!field) throw new Error(`Missing ${selector}`)
  field.value = value
  field.dispatchEvent(new Event(field instanceof HTMLSelectElement ? 'change' : 'input'))
  await nextTick()
}

async function click(root: HTMLElement, selector: string) {
  const button = root.querySelector<HTMLButtonElement>(selector)
  if (!button) throw new Error(`Missing ${selector}`)
  button.click()
  await nextTick()
}

afterEach(() => {
  app?.unmount()
  document.body.replaceChildren()
})

describe('course management video list', () => {
  it('edits all 30 rows in one save without mounting the chapter form', async () => {
    const root = await mount()
    expect(root.querySelectorAll('.lecture')).toHaveLength(10)
    expect(root.querySelector('.chapters')).toBeNull()
    expect(root.querySelector('.primary:disabled')).not.toBeNull()
    await change(root, '.heading input', 'Introduction')
    await change(root, '.video-title', 'New title')
    expect(root.querySelector<HTMLInputElement>('.duration')?.readOnly).toBe(true)
    await change(root, '.duration:not([readonly])', '04:05.123')
    await click(root, '.video .arrows button:last-child')
    await change(root, '.video select', 'v3')
    mocks.save.mockResolvedValueOnce({ revision: 'updated' })
    await click(root, '.primary')
    await vi.waitFor(() => expect(mocks.save).toHaveBeenCalledTimes(1))
    const [id, revision, rows] = mocks.save.mock.calls[0] as [string, string, OutlineItem[]]
    expect([id, revision]).toEqual(['course', 'initial'])
    expect(new Set(rows.map((item) => item.id)).size).toBe(30)
    expect(rows[0]).toEqual({
      id: 'v0',
      title: 'New title',
      lecture_title: 'Introduction',
      duration_ms: 794_240,
    })
    expect(rows[5]).toEqual({
      id: 'v1',
      title: 'Video 1',
      lecture_title: 'Group 2',
      duration_ms: 245_123,
    })
    expect(mocks.notify).toHaveBeenCalledWith('trainingCenter.saved')
  })

  it('blocks invalid edits across groups and discards only after confirmation', async () => {
    const root = await mount()
    await change(root, '.duration:not([readonly])', '99:99')
    await click(root, '.lecture:nth-child(2)')
    expect(root.querySelector('.primary:disabled')).not.toBeNull()
    expect(root.textContent).toContain('trainingCenter.invalidOutline')
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false)
    expect(mocks.leave.mock.calls[0][0]()).toBe(false)
    await click(root, '.actions button:first-child')
    expect(root.textContent).toContain('trainingCenter.invalidOutline')
    confirm.mockReturnValue(true)
    await click(root, '.actions button:first-child')
    expect(root.textContent).not.toContain('trainingCenter.invalidOutline')
    expect(mocks.save).not.toHaveBeenCalled()
  })

  it('supports adding a group and removing only empty groups', async () => {
    const root = await mount()
    await click(root, '.add')
    expect(root.querySelectorAll('.lecture')).toHaveLength(11)
    expect(root.querySelector('.primary:disabled')).not.toBeNull()
    await click(root, '.empty button')
    expect(root.querySelectorAll('.lecture')).toHaveLength(10)
    expect(root.querySelector('.empty button')).toBeNull()
  })

  it('keeps edits on failed requests and prevents stale overwrites', async () => {
    const root = await mount()
    await change(root, '.video-title', 'Draft')
    mocks.save.mockRejectedValueOnce(new Error('offline'))
    await click(root, '.primary')
    await vi.waitFor(() => expect(root.textContent).toContain('trainingCenter.outlineFailed'))
    mocks.save.mockRejectedValueOnce(new Error('outline_conflict'))
    await click(root, '.primary')
    await vi.waitFor(() => expect(root.textContent).toContain('trainingCenter.outlineConflict'))
    expect(root.querySelector<HTMLInputElement>('.video-title')?.value).toBe('Draft')
    expect(root.querySelector('.primary:disabled')).not.toBeNull()
    expect(mocks.fetch).toHaveBeenCalledTimes(1)
  })

  it('keeps non-authors out of the editor', async () => {
    const root = await mount(false)
    expect(root.querySelector('.outline-editor')).toBeNull()
    expect(mocks.redirect).toHaveBeenCalledWith('/certification/courses')
  })
})
