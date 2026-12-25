import { createApp, h, nextTick } from 'vue'
import { RouterView, createMemoryHistory, createRouter } from 'vue-router'

import { afterEach, describe, expect, it, vi } from 'vitest'

import { trainingCenterRoutes } from '@/router/trainingCenter'

const api = vi.hoisted(() => ({ json: vi.fn(), post: vi.fn() }))
vi.mock('@/stores/auth', () => ({ useAuthStore: () => ({ isSuperAdmin: false }) }))
vi.mock('@/stores/ui', () => ({ useUIStore: () => ({ language: 'zh' }) }))
vi.mock('@/utils/apiClient', () => ({ apiRequestJson: api.json, apiPost: api.post }))
vi.mock('@/composables/core/useNotifications', () => ({ useNotifications: () => ({}) }))
vi.mock('@/composables/core/useLanguage', () => ({
  useLanguage: () => ({ t: (key: string) => key, currentLanguage: { value: 'zh' } }),
}))
vi.mock('@/components/common/I18nText.vue', () => ({
  default: { props: ['k', 'params'], template: '<span>{{ k }} {{ params }}</span>' },
}))
vi.mock('hls.js', () => ({ default: { isSupported: () => false } }))

const lessons = Array.from({ length: 30 }, (_, i) => ({
  id: `lesson-${i + 1}`,
  title: `Video ${i + 1}`,
  lecture_title: `Section ${Math.floor(i / 3) + 1}`,
  playback: 'file',
  status: 'published',
  has_video: true,
  duration_ms: 75000,
  chapters: [],
}))
const original = {
  id: 'zgq',
  title: '思维发展型课堂理论',
  summary: '',
  status: 'published',
  cover_url: '/cover.jpg',
  outline_revision: 'zgq-v1',
  lessons: [
    ...lessons,
    { ...lessons[0], id: 'planned', status: 'planned' },
    { ...lessons[0], id: 'empty', has_video: false },
  ],
}
const inventory = {
  items: lessons.map(({ id }) => ({ id, captions: true, quiz: true, mindmap: true })),
}
let app: ReturnType<typeof createApp>
async function mount(query = 'view=media') {
  const router = createRouter({ history: createMemoryHistory(), routes: trainingCenterRoutes })
  await router.push(`/certification/courses/manage?${query}`)
  const root = document.createElement('div')
  document.body.appendChild(root)
  app = createApp({ render: () => h(RouterView) })
  app.use(router).mount(root)
  await nextTick()
  return root
}
afterEach(() => {
  app?.unmount()
  document.body.replaceChildren()
  vi.restoreAllMocks()
  vi.resetAllMocks()
})

describe('Academy media library', () => {
  it('navigates tabs by keyboard and keeps each search and the selected job stage until cleared', async () => {
    const course = { id: 'draft', title: 'Editing', summary: '', status: 'draft', lessons: [] }
    const jobs = ['ready', 'failed'].map((state, i) => ({
      id: `job-${i}`,
      title: `Part ${i}`,
      state,
      course_id: course.id,
    }))
    api.json.mockImplementation(async (path: string) => {
      if (path.endsWith('/program')) return { author: true, courses: [original, course] }
      if (path.endsWith('/jobs')) return { items: jobs }
      return inventory
    })
    const root = await mount('view=media&filter=review')
    await vi.waitFor(() => expect(root.querySelectorAll('.task')).toHaveLength(1))
    const [library, tasks] = root.querySelectorAll<HTMLButtonElement>('[role=tablist] [role=tab]')
    const search = () => root.querySelector<HTMLInputElement>('.filters input')
    const key = (tab: HTMLButtonElement, value: string) =>
      tab.dispatchEvent(new KeyboardEvent('keydown', { key: value, bubbles: true }))
    function type(text: string) {
      const input = search()
      if (!input) throw new Error('Missing search')
      input.value = text
      input.dispatchEvent(new Event('input'))
    }
    expect(tasks.getAttribute('aria-selected')).toBe('true')
    expect(tasks.querySelector('.count')?.textContent).toBe('2')
    expect(library.tabIndex).toBe(-1)
    expect(api.json.mock.calls.some(([path]) => path.endsWith('/assets'))).toBe(false)
    tasks.click()
    type('Part')
    await nextTick()
    expect(root.querySelectorAll('.task')).toHaveLength(1)
    key(tasks, 'Home')
    await vi.waitFor(() => expect(root.querySelectorAll('.media-folder')).toHaveLength(2))
    expect(root.querySelector('.library-video')).toBeNull()
    expect(document.activeElement).toBe(library)
    expect(library.tabIndex).toBe(0)
    expect(root.querySelector('[role=tabpanel]:not([hidden])')?.id).toBe(
      library.getAttribute('aria-controls')
    )
    expect(search()?.value).toBe('')
    type('video 29')
    await nextTick()
    expect(root.querySelectorAll('.library-video')).toHaveLength(1)
    key(library, 'ArrowRight')
    await vi.waitFor(() => expect(tasks.getAttribute('aria-selected')).toBe('true'))
    expect(document.activeElement).toBe(tasks)
    expect(search()?.value).toBe('Part')
    expect(root.querySelectorAll('.task')).toHaveLength(1)
    expect(root.querySelector<HTMLSelectElement>('.queue select:last-of-type')?.value).toBe(
      'review'
    )
    root.querySelector<HTMLButtonElement>('.filters .result button')?.click()
    await vi.waitFor(() => expect(root.querySelectorAll('.task')).toHaveLength(2))
    expect(search()?.value).toBe('')
    expect(document.activeElement).toBe(search())
    key(tasks, 'ArrowLeft')
    await vi.waitFor(() => expect(root.querySelectorAll('.library-video')).toHaveLength(1))
    expect(search()?.value).toBe('video 29')
    expect(api.json.mock.calls.filter(([path]) => path.endsWith('/assets'))).toHaveLength(1)
    root.querySelector<HTMLButtonElement>('.filters .result button')?.click()
    await nextTick()
    expect(root.querySelectorAll('.media-folder')).toHaveLength(2)
    expect(root.querySelector('.library-video')).toBeNull()
    key(library, 'End')
    await vi.waitFor(() => expect(root.querySelectorAll('.task')).toHaveLength(2))
  })

  it('shows imported course media without jobs and opens the exact lesson in the marker editor', async () => {
    api.json
      .mockResolvedValueOnce({ author: true, courses: [original] })
      .mockResolvedValue(inventory)
    const root = await mount('view=home')
    await vi.waitFor(() =>
      expect(root.querySelector('[data-metric=library] strong')?.textContent).toBe('30')
    )
    root.querySelector<HTMLButtonElement>('[data-metric=library]')?.click()
    await vi.waitFor(() => expect(root.querySelectorAll('.media-folder')).toHaveLength(1))
    const folder = root.querySelector<HTMLButtonElement>('[data-folder="zgq"]')
    expect(root.querySelector('.library-video')).toBeNull()
    expect(folder?.textContent).toContain(original.title)
    expect(folder?.textContent).toContain('37:30')
    expect(folder?.textContent).toContain('30 / 30')
    expect(folder?.querySelector('img')?.getAttribute('src')).toBe('/cover.jpg')
    folder?.click()
    await vi.waitFor(() => expect(root.querySelectorAll('.library-video')).toHaveLength(30))
    expect(root.querySelector('.folder-bar h2')?.textContent).toContain(original.title)
    expect(root.querySelector('.folder-bar input[type=file]')).toBeNull()
    const sections = root.querySelectorAll<HTMLButtonElement>('.section-toggle')
    expect(sections).toHaveLength(10)
    expect(sections[0].textContent).toContain('Section 1')
    sections[0].click()
    await nextTick()
    expect(sections[0].getAttribute('aria-expanded')).toBe('false')
    expect(root.querySelectorAll('.library-video')).toHaveLength(27)
    sections[0].click()
    await nextTick()
    expect(root.querySelector('.library-video img')?.getAttribute('src')).toBe('/cover.jpg')
    expect(root.querySelector('.library-video')?.textContent).toContain(
      'trainingCenter.library.present'
    )
    expect(api.json.mock.calls.map(([path]) => path)).toEqual([
      '/api/certification/center/program',
      '/api/certification/center/studio/courses/zgq/assets',
    ])
    root.querySelector<HTMLButtonElement>('[data-section=jobs]')?.click()
    await vi.waitFor(() => expect(root.textContent).toContain('trainingCenter.library.noJobs'))
    root.querySelector<HTMLButtonElement>('[data-section=library]')?.click()
    await vi.waitFor(() => expect(root.querySelector('.library input')).toBeTruthy())
    expect(root.querySelector('.folder-bar h2')?.textContent).toContain(original.title)
    expect(root.querySelectorAll('.library-video')).toHaveLength(30)
    root.querySelector<HTMLButtonElement>('.folder-bar .back')?.click()
    await vi.waitFor(() => expect(root.querySelectorAll('.media-folder')).toHaveLength(1))
    expect(document.activeElement).toBe(root.querySelector('.media-folder'))
    const input = root.querySelector<HTMLInputElement>('.library input')
    if (!input) throw new Error('Missing media search')
    input.value = 'video 27'
    input.dispatchEvent(new Event('input'))
    await nextTick()
    expect(root.querySelectorAll('.library-video')).toHaveLength(1)
    root.querySelector<HTMLButtonElement>('.library-video .markers')?.click()
    await vi.waitFor(() =>
      expect(root.querySelector<HTMLSelectElement>('fieldset select')?.value).toBe('lesson-27')
    )
    root.querySelector<HTMLButtonElement>('[data-panel=media]')?.click()
    await vi.waitFor(() => expect(root.querySelectorAll('.library-video')).toHaveLength(30))
    expect(root.querySelector('.studio')).toBeNull()
  })

  it('keeps catalog rows when storage is unavailable and loads study content only for the preview', async ({
    onTestFinished,
  }) => {
    // jsdom exposes <dialog> without the native modal lifecycle.
    const proto = HTMLDialogElement.prototype
    if (!proto.showModal) {
      Object.assign(proto, {
        showModal(this: HTMLDialogElement) {
          this.open = true
        },
        close(this: HTMLDialogElement) {
          if (!this.open) return
          this.open = false
          this.dispatchEvent(new Event('close'))
        },
      })
      onTestFinished(() => {
        Reflect.deleteProperty(proto, 'showModal')
        Reflect.deleteProperty(proto, 'close')
      })
    }
    api.json
      .mockResolvedValueOnce({ author: true, courses: [original] })
      .mockRejectedValueOnce(Error('offline'))
      .mockResolvedValueOnce(inventory)
      .mockResolvedValueOnce({
        cues: [{ id: 1, start_ms: 11000, end_ms: 14000, text: 'The selected passage' }],
      })
    const root = await mount('view=media&folder=zgq')
    await vi.waitFor(() => expect(root.textContent).toContain('trainingCenter.library.unavailable'))
    expect(root.querySelectorAll('.library-video')).toHaveLength(30)
    expect(root.textContent).not.toContain('trainingCenter.library.absent')
    root.querySelector<HTMLButtonElement>('.library [role=alert] button')?.click()
    await vi.waitFor(() => expect(root.textContent).toContain('trainingCenter.library.present'))
    expect(api.json).toHaveBeenCalledTimes(3)
    root.querySelectorAll<HTMLButtonElement>('.library-video .preview')[2].click()
    await vi.waitFor(() =>
      expect(root.querySelector('dialog video')?.getAttribute('src')).toBe(
        '/api/certification/center/studio/lessons/lesson-3/preview/index.m3u8'
      )
    )
    expect(root.textContent).toContain('The selected passage')
    root.querySelector<HTMLButtonElement>('.cues button')?.click()
    expect(root.querySelector('video')?.currentTime).toBe(11)
    const createURL = vi.fn((_blob: Blob) => 'blob:captions')
    vi.stubGlobal(
      'URL',
      class extends URL {
        static override createObjectURL = createURL
        static override revokeObjectURL = vi.fn()
      }
    )
    const download = vi
      .spyOn(HTMLAnchorElement.prototype, 'click')
      .mockImplementation(() => undefined)
    root.querySelector<HTMLButtonElement>('dialog section .secondary')?.click()
    expect(download).toHaveBeenCalledOnce()
    const file = createURL.mock.calls[0][0]
    expect(file.type).toBe('text/vtt;charset=utf-8')
    const reader = new FileReader()
    reader.readAsText(file)
    await vi.waitFor(() =>
      expect(reader.result).toContain(
        'WEBVTT\n\n00:00:11.000 --> 00:00:14.000\nThe selected passage'
      )
    )
    vi.unstubAllGlobals()
    expect(api.json.mock.calls[3][0]).toBe('/api/certification/center/lessons/lesson-3/study')
    expect(api.json).toHaveBeenCalledTimes(4)
    expect(api.post).not.toHaveBeenCalled()
    root.querySelector<HTMLDialogElement>('dialog')?.close()
    await vi.waitFor(() => expect(root.querySelector('video')).toBeNull())
  })

  it('filters same-title lessons by course and visibility and joins a released thumbnail only once', async () => {
    const draft = {
      id: 'draft',
      title: 'Draft',
      summary: '',
      status: 'draft',
      lessons: [{ ...lessons[0], id: 'new' }],
    }
    const job = {
      id: 'new',
      course_id: 'draft',
      state: 'released',
      thumbnail_url: '/lesson.jpg',
      title: lessons[0].title,
    }
    api.json.mockImplementation(async (path: string) => {
      if (path.endsWith('/program')) return { author: true, courses: [draft, original] }
      if (path.endsWith('/jobs')) return { items: [job] }
      if (path.endsWith('/draft/assets'))
        return { items: [{ id: 'new', captions: true, quiz: false, mindmap: false }] }
      return inventory
    })
    const root = await mount()
    await vi.waitFor(() => expect(root.querySelectorAll('.media-folder')).toHaveLength(2))
    root.querySelector<HTMLButtonElement>('.all-videos')?.click()
    await vi.waitFor(() =>
      expect(root.querySelector('.library-video img')?.getAttribute('src')).toBe('/lesson.jpg')
    )
    expect(root.querySelector('.library-video')?.textContent).toContain(
      'trainingCenter.library.absent'
    )
    root.querySelectorAll<HTMLButtonElement>('.pager button')[1].click()
    await nextTick()
    expect(root.querySelectorAll('.library-video')).toHaveLength(1)
    const [course, status] = root.querySelectorAll<HTMLSelectElement>('.library select')
    course.value = 'draft'
    course.dispatchEvent(new Event('change'))
    await nextTick()
    expect(root.querySelectorAll('.library-video')).toHaveLength(1)
    expect(root.querySelector('.library-video')?.textContent).toContain('Draft')
    status.value = 'live'
    status.dispatchEvent(new Event('change'))
    await nextTick()
    expect(root.textContent).toContain('trainingCenter.desk.noMatches')
    expect(api.json.mock.calls.filter(([path]) => path.endsWith('/assets'))).toHaveLength(2)
    const upload = root.querySelector<HTMLSelectElement>('.upload-course')
    if (!upload) throw new Error('Missing course upload shortcut')
    expect(Array.from(upload.options, (option) => option.value)).toEqual(['', 'draft'])
    upload.value = 'draft'
    upload.dispatchEvent(new Event('change'))
    await vi.waitFor(() => expect(root.querySelector('.studio input[multiple]')).toBeTruthy())
    expect(root.querySelector('.library-video')).toBeNull()
    root.querySelector<HTMLButtonElement>('.course-library')?.click()
    await vi.waitFor(() => expect(root.querySelectorAll('.library-video')).toHaveLength(1))
    expect(root.querySelector('.studio')).toBeNull()
  })

  it('offers batch uploads for an empty Studio folder and sends MP4s only to that course', async () => {
    const course = { id: 'draft', title: 'New draft', summary: '', status: 'draft', lessons: [] }
    const uploaded: string[] = []
    api.json.mockImplementation(async (path: string, init?: RequestInit) => {
      if (path.endsWith('/program')) return { author: true, courses: [original, course] }
      if (path.endsWith('/assets')) return inventory
      if (path.endsWith('/jobs') && init?.method === 'POST') {
        uploaded.push(path)
        return {
          id: `queued-${uploaded.length}`,
          course_id: course.id,
          title: 'Video',
          state: 'queued',
          size: 20,
          uploaded: 20,
          version: 1,
        }
      }
      return { items: [] }
    })
    const root = await mount()
    await vi.waitFor(() => expect(root.querySelector('[data-folder=draft]')).toBeTruthy())
    root.querySelector<HTMLButtonElement>('[data-folder=draft]')?.click()
    await vi.waitFor(() => expect(root.textContent).toContain('trainingCenter.library.folderEmpty'))
    expect(root.querySelector('.upload-course')).toBeNull()
    const input = root.querySelector<HTMLInputElement>('.folder-bar input[multiple]')
    if (!input) throw new Error('Missing folder upload input')
    Object.defineProperty(input, 'files', {
      value: ['one.mp4', 'two.mp4', 'wrong.txt'].map(
        (name) => new File([new Uint8Array(20)], name)
      ),
    })
    input.dispatchEvent(new Event('change'))
    await vi.waitFor(() =>
      expect(uploaded).toEqual(Array(2).fill('/api/certification/center/studio/courses/draft/jobs'))
    )
    expect(root.textContent).toContain('trainingCenter.studio.skipped')
    expect(api.json.mock.calls.filter(([path]) => path.endsWith('/assets'))).toHaveLength(1)
  })

  it('searches empty drafts and restores the right folder page without splitting a chapter', async () => {
    const drafts = Array.from({ length: 12 }, (_, i) => ({
      id: `d${i}`,
      title: `Draft ${i}`,
      summary: '',
      status: 'draft',
      lessons: [],
    }))
    const extended = {
      ...original,
      lessons: Array.from({ length: 32 }, (_, i) => ({
        ...lessons[0],
        id: `lesson-${i}`,
        title: `Clip ${i}`,
      })),
    }
    api.json.mockImplementation(async (path: string) => {
      if (path.endsWith('/program')) return { author: true, courses: [...drafts, extended] }
      if (path.endsWith('/assets')) return inventory
      return { items: [] }
    })
    const root = await mount()
    await vi.waitFor(() => expect(root.querySelectorAll('.media-folder')).toHaveLength(12))
    const input = root.querySelector<HTMLInputElement>('.library input')
    if (!input) throw new Error('Missing folder search')
    input.value = 'draft 11'
    input.dispatchEvent(new Event('input'))
    await nextTick()
    expect(root.querySelectorAll('.media-folder')).toHaveLength(1)
    expect(root.querySelector('.media-folder')?.textContent).toContain('Draft 11')
    expect(root.textContent).not.toContain('trainingCenter.desk.noMatches')
    root.querySelector<HTMLButtonElement>('.filters .result button')?.click()
    await nextTick()
    expect(api.json.mock.calls.filter(([path]) => path.endsWith('/assets'))).toHaveLength(0)
    root.querySelectorAll<HTMLButtonElement>('.pager button')[1].click()
    await nextTick()
    root.querySelector<HTMLButtonElement>('[data-folder=zgq]')?.click()
    await vi.waitFor(() => expect(root.querySelectorAll('.library-video')).toHaveLength(32))
    expect(root.querySelectorAll('.section-toggle')).toHaveLength(1)
    expect(root.querySelector('.pager')).toBeNull()
    root.querySelector<HTMLButtonElement>('.folder-bar .back')?.click()
    await vi.waitFor(() => expect(root.querySelector('.pager')?.textContent).toContain('2 / 2'))
    expect(document.activeElement).toBe(root.querySelector('[data-folder=zgq]'))
  })

  it('recovers from a removed folder link without showing another course’s videos', async () => {
    api.json
      .mockResolvedValueOnce({ author: true, courses: [original] })
      .mockResolvedValue(inventory)
    const root = await mount('view=media&folder=removed')
    await vi.waitFor(() => expect(root.textContent).toContain('trainingCenter.desk.missing'))
    expect(root.querySelector('.library-video')).toBeNull()
    expect(api.json).toHaveBeenCalledOnce()
    root.querySelector<HTMLButtonElement>('.library [role=alert] button')?.click()
    await vi.waitFor(() => expect(root.querySelectorAll('.media-folder')).toHaveLength(1))
  })
})
