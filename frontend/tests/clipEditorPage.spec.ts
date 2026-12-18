import { type App, createApp, nextTick } from 'vue'

import { afterEach, describe, expect, it, vi } from 'vitest'

import ClipTeachingEditorPage from '@/pages/ClipTeachingEditorPage.vue'

const mocks = vi.hoisted(() => ({
  load: vi.fn(),
  save: vi.fn(),
  start: vi.fn(),
  push: vi.fn(),
  upload: vi.fn(),
  sign: vi.fn(),
  register: vi.fn(),
  vod: vi.fn(),
  deck: vi.fn(),
  replace: vi.fn(),
  leave: vi.fn(),
  update: vi.fn(),
  seek: vi.fn(),
}))
vi.mock('vue-router', () => ({
  useRouter: () => ({ replace: mocks.replace, push: mocks.push }),
  useRoute: () => ({ params: { id: 'lesson' } }),
  onBeforeRouteLeave: mocks.leave,
  onBeforeRouteUpdate: mocks.update,
}))
vi.mock('@/composables/core/useLanguage', () => ({
  useLanguage: () => ({ t: (key: string) => key }),
}))
vi.mock('@/components/common/I18nText.vue', () => ({
  default: { props: { k: String }, template: '<span>{{ k }}</span>' },
}))
vi.mock('@/utils/clipTeachingApi', () => ({
  fetchClipLesson: mocks.load,
  fetchClipWaveform: vi.fn(),
  saveClipSequence: mocks.save,
  startClipAnalysis: mocks.start,
  uploadClipVideo: mocks.upload,
  uploadClipDeck: mocks.deck,
  signClipUpload: mocks.sign,
  registerClipMedia: mocks.register,
}))
vi.mock('@/composables/admin/uploadVodFile', () => ({ uploadVodFile: mocks.vod }))
vi.mock('@/components/clipTeaching/ClipTeachingSlideStrip.vue', () => ({
  default: {
    props: ['status'],
    emits: ['upload'],
    template: `<button class="slides" @click="$emit('upload', {})">{{status}}</button>`,
  },
}))
vi.mock('@/components/clipTeaching/ClipTeachingPlayer.vue', () => ({
  default: {
    props: { sourceMode: Boolean, slices: Array, sourceVersion: Number },
    emits: ['time', 'duration'],
    methods: { seek: mocks.seek, pause: vi.fn() },
    template: `<button class="player" @click="$emit('time', {sliceId:'b',sourceMs:2500,sequenceMs:3500})">{{sourceMode}}:{{sourceVersion}}</button>`,
  },
}))

const lesson = {
  id: 'lesson',
  title: 'Lesson',
  revision: 3,
  source_version: 2,
  can_manage: true,
  is_owner: false,
  has_video: true,
  duration_ms: 9000,
  video_storage: 'local',
  preview_status: 'none',
  slices: [
    { id: 'a', title: 'A', start_ms: 1000, end_ms: 3000 },
    { id: 'b', title: 'B', start_ms: 1000, end_ms: null },
  ],
}

let root: HTMLElement
let app: App
async function settle() {
  await Promise.resolve()
  await nextTick()
  await nextTick()
}

async function mount(detail = lesson) {
  mocks.load.mockResolvedValue(detail)
  root = document.createElement('div')
  document.body.appendChild(root)
  app = createApp(ClipTeachingEditorPage)
  app.mount(root)
  await settle()
}

function element(selector: string) {
  const el = root.querySelector<HTMLInputElement>(selector)
  if (!el) throw new Error(`Missing ${selector}`)
  return el
}

async function change(selector: string, value: string, type = 'input') {
  const el = element(selector)
  el.value = value
  el.dispatchEvent(new Event(type, { bubbles: true }))
  await settle()
}

async function click(selector: string) {
  element(selector).click()
  await settle()
}

async function chooseVideo(file: File) {
  const input = element('input[type="file"]')
  Object.defineProperty(input, 'files', { value: [file], configurable: true })
  input.dispatchEvent(new Event('change'))
  await settle()
}

afterEach(() => {
  app.unmount()
  root.remove()
  vi.useRealTimers()
  vi.resetAllMocks()
})

describe('teaching editor page', () => {
  it('redirects an owner without management permission before exposing editing controls', async () => {
    await mount({ ...lesson, can_manage: false, is_owner: true })
    expect(mocks.replace).toHaveBeenCalledWith('/clip-teaching/lesson')
    expect(root.querySelector('.studio,input[type=file]')).toBeNull()
  })

  it('keeps repeated source ranges distinct across selection, preview and source clocks', async () => {
    await mount()
    await click('.track button:nth-child(2)')
    await change('.playhead', '2500')
    expect(root.querySelectorAll('.player')).toHaveLength(2)
    expect(mocks.seek.mock.calls.slice(-2)).toEqual([[2500], [3500]])
    expect(root.querySelector('.scrubber')).not.toBeNull()
    expect(element('#clip-slice-name').value).toBe('B')
    await click('.monitor .replay')
    expect(mocks.seek).toHaveBeenLastCalledWith(0, true)
  })

  it('starts transcription against the saved revision before entering the room', async () => {
    await mount()
    await change('.handle.start', '1400')
    mocks.save.mockResolvedValue({ ...lesson, revision: 4 })
    await click('header .finish')
    expect(mocks.save).toHaveBeenCalledOnce()
    expect(mocks.start).toHaveBeenCalledExactlyOnceWith('lesson', 2, 4)
    expect(mocks.push).toHaveBeenCalledWith('/clip-teaching/lesson')
  })

  it('isolates shortcuts from text inputs and only persists precise edits on explicit save', async () => {
    await mount()
    await change('.handle.start', '1200')
    await change('.point:nth-child(2) input', '2.987', 'change')
    await change('.playhead', '2560')
    const key = () => new KeyboardEvent('keydown', { key: 's', bubbles: true })
    element('#clip-slice-name').dispatchEvent(key())
    document.body.dispatchEvent(key())
    await settle()
    expect(root.querySelectorAll('.track button')).toHaveLength(2)
    element('.playhead').dispatchEvent(key())
    await settle()
    expect(root.querySelectorAll('.track button')).toHaveLength(3)
    expect(mocks.save).not.toHaveBeenCalled()
    mocks.save.mockResolvedValue(lesson)
    await click('header .course-action')
    expect(mocks.save).toHaveBeenCalledWith('lesson', 'Lesson', 3, [
      { ...lesson.slices[0], start_ms: 1200, end_ms: 2560 },
      { title: 'A', start_ms: 2560, end_ms: 2987, id: expect.any(String), split_from: 'a' },
      lesson.slices[1],
    ])
  })

  it('zooms the track, reorders with drag and keeps original slice IDs on save', async () => {
    await mount()
    await change('.sequence input[type="range"]', '3')
    expect(element('.track').style.width).toBe('300%')
    element('.track button').dispatchEvent(new Event('dragstart'))
    element('.track button:nth-child(2)').dispatchEvent(new Event('drop'))
    await settle()
    expect(element('.track button').textContent).toContain('1. B')
    mocks.save.mockResolvedValue(lesson)
    await click('.tool-row .save-button')
    expect(mocks.save).toHaveBeenCalledWith('lesson', 'Lesson', 3, [...lesson.slices].reverse())
    expect(mocks.start).not.toHaveBeenCalled()
  })

  it('guards navigation, keeps a conflicting draft and requires consent to reload', async () => {
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false)
    await mount()
    await change('.title input', 'My draft')
    expect(mocks.leave.mock.calls[0][0]()).toBe(false)
    expect(
      mocks.update.mock.calls[0][0]({ params: { id: 'other' } }, { params: { id: 'lesson' } })
    ).toBe(false)
    const before = new Event('beforeunload', { cancelable: true })
    window.dispatchEvent(before)
    expect(before.defaultPrevented).toBe(true)
    mocks.save.mockRejectedValue(new Error('revision_conflict'))
    await click('header .course-action')
    expect(root.textContent).toContain('clipTeaching.editor.conflict')
    expect(element('header .course-action').disabled).toBe(true)
    await click('[role="alert"] button')
    expect(element('.title input').value).toBe('My draft')
    confirm.mockReturnValue(true)
    mocks.load.mockResolvedValue({ ...lesson, title: 'Other edit', revision: 4 })
    await click('[role="alert"] button')
    expect(element('.title input').value).toBe('Other edit')
    expect(mocks.leave.mock.calls[0][0]()).toBe(true)
  })

  it('confirms replacements and retries failed local uploads with the original revision', async () => {
    await mount()
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false)
    const file = new File(['mp4'], 'test.mp4')
    await chooseVideo(file)
    expect(mocks.upload).not.toHaveBeenCalled()
    confirm.mockReturnValue(true)
    mocks.upload
      .mockRejectedValueOnce(new Error('failed'))
      .mockResolvedValue({ ...lesson, source_version: 3 })
    await chooseVideo(file)
    expect(root.textContent).toContain('clipTeaching.editor.uploadFailed')
    await click('[role="alert"] button')
    expect(mocks.upload).toHaveBeenCalledTimes(2)
    expect(mocks.upload).toHaveBeenCalledWith('lesson', file, 3)
    expect(element('.player').textContent).toBe('true:3')
  })

  it('saves a title without footage, signs a Tencent upload and registers against the new revision', async () => {
    const blank = { ...lesson, video_storage: 'vod', has_video: false, slices: [] }
    await mount(blank)
    await change('.title input', 'Renamed')
    mocks.save.mockResolvedValue({ ...blank, title: 'Renamed', revision: 4 })
    await click('header .course-action')
    expect(mocks.save).toHaveBeenCalledWith('lesson', 'Renamed', 3, [])
    const payload = { fileId: 'recording', sourceContext: 'upload-context' }
    mocks.register.mockResolvedValue(lesson)
    mocks.vod.mockImplementation(async ({ signUpload, onProgress, registerMedia }) => {
      await signUpload()
      onProgress({ percent: 0.43 })
      await nextTick()
      expect(element('progress').value).toBe(43)
      return registerMedia(payload)
    })
    await chooseVideo(new File(['mp4'], 'test.mp4'))
    await settle()
    expect(mocks.sign).toHaveBeenCalledWith('lesson')
    expect(mocks.register).toHaveBeenCalledWith('lesson', payload, 4)
  })

  it('polls for slides without overwriting an unsaved timeline or adopting a stale revision', async () => {
    vi.useFakeTimers()
    await mount()
    await change('#clip-slice-name', 'My edit')
    mocks.deck.mockResolvedValue({ ...lesson, preview_status: 'pending' })
    await click('.slides')
    expect(element('.slides').textContent).toBe('pending')
    mocks.load.mockResolvedValue({ ...lesson, preview_status: 'ready', revision: 4 })
    await vi.advanceTimersByTimeAsync(2000)
    expect(element('.slides').textContent).toBe('ready')
    expect(element('#clip-slice-name').value).toBe('My edit')
    expect(root.textContent).toContain('clipTeaching.editor.conflict')
    expect(element('header .course-action').disabled).toBe(true)
  })
})
