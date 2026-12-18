import { type App, createApp, h, nextTick, reactive } from 'vue'

import { afterEach, describe, expect, it, vi } from 'vitest'

import ClipInlineEditor from '@/components/clipTeaching/ClipInlineEditor.vue'
import type { ClipLessonDetail } from '@/utils/clipTeachingApi'

const api = vi.hoisted(() => ({
  fetchClipLesson: vi.fn(),
  saveClipSequence: vi.fn(),
  startClipAnalysis: vi.fn(),
  fetchClipWaveform: vi.fn(),
  scanClipSpeech: vi.fn(),
  playClipLesson: vi.fn(),
}))
vi.mock('@/utils/clipTeachingApi', () => api)
const auth = reactive({ user: { id: 'teacher' } })
vi.mock('@/stores/auth', () => ({ useAuthStore: () => auth }))
vi.mock('@/composables/core/useLanguage', () => ({
  useLanguage: () => ({ t: (key: string) => key }),
}))
vi.mock('@/components/common/I18nText.vue', () => ({
  default: { props: ['k'], template: '<span>{{k}}</span>' },
}))

const lesson: ClipLessonDetail = {
  id: 'one',
  revision: 5,
  source_version: 3,
  editing_finished: false,
  organization_id: 2,
  title: 'Lesson',
  owner_id: 1,
  owner_name: 'Lee',
  is_owner: true,
  can_manage: false,
  has_video: true,
  has_deck: false,
  video_storage: 'local',
  video_status: null,
  vod_media_id: null,
  preview_status: 'none',
  duration_ms: 9000,
  trim_start_ms: 0,
  trim_end_ms: null,
  chapters: [],
  created_at: null,
  updated_at: null,
  slices: [
    { id: 'a', title: 'First', start_ms: 1000, end_ms: 3000 },
    { id: 'b', title: 'Repeated', start_ms: 1000, end_ms: 3000 },
    { id: 'c', title: 'Last', start_ms: 5000, end_ms: null },
  ],
}
let app: App
const root = document.createElement('div')

async function settle() {
  await nextTick()
  await nextTick()
  await nextTick()
}

function mount(manage = false) {
  api.playClipLesson.mockResolvedValue({ mode: 'local', url: '/video' })
  vi.spyOn(HTMLMediaElement.prototype, 'load').mockImplementation(() => {})
  vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(function (
    this: HTMLMediaElement
  ) {
    this.dispatchEvent(new Event('pause'))
  })
  vi.spyOn(HTMLMediaElement.prototype, 'play').mockImplementation(async function (
    this: HTMLMediaElement
  ) {
    this.dispatchEvent(new Event('play'))
  })
  vi.spyOn(HTMLMediaElement.prototype, 'duration', 'get').mockReturnValue(9)
  const state = reactive({
    lesson: { ...lesson, can_manage: manage },
  })
  const dirty = vi.fn()
  const finished = vi.fn()
  const saved = vi.fn((detail: ClipLessonDetail) => {
    state.lesson = detail
  })
  app = createApp({
    render: () =>
      h(ClipInlineEditor, {
        ...state,
        onDirty: dirty,
        onFinished: finished,
        onSaved: saved,
      }),
  })
  app.component('RouterLink', ({ to }: { to: string }) => h('a', { href: to }))
  app.mount(document.body.appendChild(root))
  return { state, dirty, finished, saved }
}

function el(selector: string) {
  const item = root.querySelector<HTMLInputElement>(selector)
  if (!item) throw Error(`Missing ${selector}`)
  return item
}

async function click(selector: string) {
  el(selector).click()
  await settle()
}

async function change(selector: string, value: string) {
  el(selector).value = value
  el(selector).dispatchEvent(new Event('input', { bubbles: true }))
  await settle()
}

async function key(key: string, ctrlKey = false) {
  el('.studio').dispatchEvent(new KeyboardEvent('keydown', { bubbles: true, key, ctrlKey }))
  await settle()
}

afterEach(() => {
  app.unmount()
  root.remove()
  auth.user.id = 'teacher'
  vi.restoreAllMocks()
  vi.resetAllMocks()
})

describe('inline slice editor', () => {
  it('saves a personal cut and reopens it only for this user and recording', async () => {
    const { dirty, saved } = mount()
    expect(el('.tool-row .save-button').disabled).toBe(true)
    expect(el('.save-button').textContent).toContain('clipTeaching.inline.saveDraft')
    await change('#clip-slice-name', 'Personal cut')
    await change('.handle.start', '1234')
    await click('.save-button')
    expect(dirty).toHaveBeenLastCalledWith(false)
    expect(saved).not.toHaveBeenCalled()
    expect(el('.actions [role="status"]').textContent).toContain('clipTeaching.inline.localSaved')
    expect(el('.finish').disabled).toBe(true)
    expect(api.saveClipSequence).not.toHaveBeenCalled()
    expect(api.startClipAnalysis).not.toHaveBeenCalled()
    app.unmount()
    const { state } = mount()
    expect(el('#clip-slice-name').value).toBe('First')
    await click('.open-draft')
    expect(el('#clip-slice-name').value).toBe('Personal cut')
    expect(el('.handle.start').value).toBe('1234')
    await click('.actions .editor-tool')
    expect(el('#clip-slice-name').value).toBe('First')
    expect(el('.finish').disabled).toBe(false)
    auth.user.id = 'another'
    await settle()
    expect(root.querySelector('.open-draft')).toBeNull()
    auth.user.id = 'teacher'
    state.lesson = { ...state.lesson, source_version: 4 }
    await settle()
    expect(root.querySelector('.open-draft')).toBeNull()
  })

  it('keeps unsaved changes if local storage rejects a draft', async () => {
    const { dirty } = mount()
    vi.spyOn(localStorage, 'setItem').mockImplementation(() => {
      throw new Error('Quota exceeded')
    })
    await change('#clip-slice-name', 'Pending')
    await key('s', true)
    expect(root.textContent).toContain('clipTeaching.inline.localFailed')
    expect(dirty).toHaveBeenLastCalledWith(true)
    expect(el('.save-button').disabled).toBe(false)
    expect(api.saveClipSequence).not.toHaveBeenCalled()
  })

  it('draws only on A1, reuses source peaks for repeats and zoom, and cancels on replacement', async () => {
    vi.spyOn(HTMLElement.prototype, 'offsetWidth', 'get').mockReturnValue(400)
    api.fetchClipWaveform.mockImplementationOnce((_id, _version, _signal, update) => {
      update({ stepMs: 1000, peaks: new Uint8Array([0, 50, 220, 0, 0, 90, 90, 90, 90]) })
      return new Promise(() => {})
    })
    const { state, dirty } = mount()
    await settle()
    const paths = () =>
      Array.from(root.querySelectorAll('.audio-track path'), (node) => node.getAttribute('d'))
    const [first, second, last] = paths()
    expect(first).toContain('V220')
    expect(second).toBe(first)
    expect(last).toContain('V90')
    expect(last).not.toContain('V220')
    expect(root.querySelector('.track .waveform')).toBeNull()
    await change('.bar input', '3')
    expect(paths()[0]?.length).toBeGreaterThan(first?.length ?? 0)
    expect(api.fetchClipWaveform).toHaveBeenCalledOnce()
    expect(api.scanClipSpeech).not.toHaveBeenCalled()
    expect(api.startClipAnalysis).not.toHaveBeenCalled()
    expect(dirty).not.toHaveBeenCalled()
    const signal = api.fetchClipWaveform.mock.calls[0][2] as AbortSignal
    state.lesson = { ...state.lesson, source_version: 4, revision: 6 }
    await settle()
    expect(signal.aborted).toBe(true)
    expect(paths()).toEqual([])
    expect(api.fetchClipWaveform).toHaveBeenCalledTimes(2)
  })

  it('keeps the editor usable after a waveform error and allows retry', async () => {
    api.fetchClipWaveform.mockRejectedValueOnce(new Error('waveform_failed'))
    mount()
    await settle()
    expect(root.textContent).toContain('clipTeaching.waveform.failed')
    expect(el('.audio-track button').disabled).toBe(false)
    await click('.wave-status button')
    expect(api.fetchClipWaveform).toHaveBeenCalledTimes(2)
    expect(root.querySelector('.wave-status')).toBeNull()
  })

  it('scans on demand, previews and removes only checked gaps from the draft in one undo step', async () => {
    const { state, dirty } = mount(true)
    state.lesson = {
      ...state.lesson,
      revision: 6,
      duration_ms: 90000,
      slices: [{ id: 'full', title: 'Class', start_ms: 0, end_ms: null }],
    }
    vi.spyOn(HTMLMediaElement.prototype, 'duration', 'get').mockReturnValue(90)
    await settle()
    const [original, program] = root.querySelectorAll('video')
    original.dispatchEvent(new Event('loadedmetadata'))
    program.dispatchEvent(new Event('loadedmetadata'))
    await settle()
    expect(api.scanClipSpeech).not.toHaveBeenCalled()
    api.scanClipSpeech.mockResolvedValue({
      source_version: 3,
      has_speech: true,
      gaps: [
        { start_ms: 10000, end_ms: 30000 },
        { start_ms: 41000, end_ms: 49000 },
        { start_ms: 60000, end_ms: 85000 },
      ],
    })
    await click('.ai-button')
    expect(api.scanClipSpeech).toHaveBeenCalledWith(
      'one',
      3,
      expect.any(AbortSignal),
      expect.any(Function)
    )
    expect(root.querySelectorAll('.cut-marks i')).toHaveLength(2)
    expect(dirty).not.toHaveBeenCalled()
    await click('.range button')
    expect(program.currentTime).toBe(9.75)
    expect(original.currentTime).toBe(0)
    await click('.range:last-child input')
    expect(root.querySelectorAll('.cut-marks i')).toHaveLength(1)
    await click('.ai-cut .apply')
    expect(dirty).toHaveBeenLastCalledWith(true)
    expect(root.querySelectorAll('.sequence .track button')).toHaveLength(2)
    expect(root.querySelectorAll('.audio-track button')).toHaveLength(2)
    expect(el('.handle.start').value).toBe('29250')
    expect(api.saveClipSequence).not.toHaveBeenCalled()
    expect(api.startClipAnalysis).not.toHaveBeenCalled()
    await key('z', true)
    expect(dirty).toHaveBeenLastCalledWith(false)
    await click('.ai-button')
    const select = el('.ai-cut select')
    select.value = '5'
    select.dispatchEvent(new Event('change'))
    await settle()
    expect(root.querySelectorAll('.range')).toHaveLength(3)
    expect(api.scanClipSpeech).toHaveBeenCalledOnce()
  })

  it('preselects quiet time, leaves uncertain audio unchecked and waits for explicit deletion', async () => {
    const { state, dirty } = mount(true)
    state.lesson = {
      ...state.lesson,
      revision: 6,
      duration_ms: 90000,
      slices: [{ id: 'class', title: 'Class', start_ms: 0, end_ms: null }],
    }
    vi.spyOn(HTMLMediaElement.prototype, 'duration', 'get').mockReturnValue(90)
    await settle()
    for (const video of root.querySelectorAll('video'))
      video.dispatchEvent(new Event('loadedmetadata'))
    await settle()
    api.scanClipSpeech.mockResolvedValueOnce({
      source_version: 3,
      has_speech: true,
      gaps: [
        { start_ms: 10000, end_ms: 30000 },
        { start_ms: 60000, end_ms: 85000, review: true },
      ],
      activity: [
        { start_ms: 0, end_ms: 10000, kind: 'voice' },
        { start_ms: 10000, end_ms: 30000, kind: 'pause' },
        { start_ms: 30000, end_ms: 60000, kind: 'mixed' },
        { start_ms: 60000, end_ms: 90000, kind: 'pause' },
      ],
    })
    await click('.ai-button')
    expect(el('.range input').checked).toBe(true)
    expect(el('.range.uncertain input').checked).toBe(false)
    expect(el('.audio-track .activity-strip .mixed').getAttribute('d')).toBe('M30000 0.5H60000')
    expect(root.querySelectorAll('.cut-marks i')).toHaveLength(1)
    await click('.range.uncertain input')
    expect(root.querySelectorAll('.cut-marks i')).toHaveLength(2)
    await click('.range input')
    await click('.ai-cut .close')
    expect(root.querySelector('.activity-strip, .cut-marks')).toBeNull()
    expect(root.querySelectorAll('.audio-track button')).toHaveLength(1)
    expect(dirty).not.toHaveBeenCalled()
    expect(api.saveClipSequence).not.toHaveBeenCalled()
    expect(api.startClipAnalysis).not.toHaveBeenCalled()
  })

  it('cancels an in-flight scan and ignores any late result', async () => {
    mount()
    let complete!: (value: unknown) => void
    api.scanClipSpeech.mockReturnValueOnce(
      new Promise((resolve) => {
        complete = resolve
      })
    )
    await click('.ai-button')
    const signal = api.scanClipSpeech.mock.calls[0][2] as AbortSignal
    await click('.ai-cut .close')
    expect(signal.aborted).toBe(true)
    complete({ source_version: 3, has_speech: true, gaps: [] })
    await settle()
    api.scanClipSpeech.mockRejectedValueOnce(new Error('busy'))
    await click('.ai-button')
    expect(api.scanClipSpeech).toHaveBeenCalledTimes(2)
    expect(root.textContent).toContain('clipTeaching.aiCut.busy')
  })

  it('shows both monitors, pauses the peer and ignores inactive clocks on repeated footage', async () => {
    mount()
    await settle()
    const videos = root.querySelectorAll('video')
    expect(videos).toHaveLength(2)
    const [original, program] = videos
    for (const video of videos) {
      expect(video.preload).toBe('metadata')
      video.dispatchEvent(new Event('loadedmetadata'))
    }
    await settle()
    expect(original.currentTime).toBe(1)
    await click('.sequence .track button:nth-child(2)')
    await change('.playhead', '2500')
    expect(program.currentTime).toBe(2.5)
    expect(el('.monitor:last-child .timeline input').value).toBe('3500')
    await original.play()
    await program.play()
    original.currentTime = 6
    original.dispatchEvent(new Event('timeupdate'))
    await settle()
    expect(el('.monitor:first-child .surface').getAttribute('aria-label')).toBe('clipTeaching.play')
    expect(el('.monitor:last-child .surface').getAttribute('aria-label')).toBe('clipTeaching.pause')
    expect(el('#clip-slice-name').value).toBe('Repeated')
    expect(el('.playhead').value).toBe('2500')
    await key('k')
    await click('.monitor .replay')
    expect(el('#clip-slice-name').value).toBe('First')
    expect(api.playClipLesson).toHaveBeenCalledTimes(2)
  })

  it('links V1 and A1 controls to the program monitor without modifying the source or draft', async () => {
    const { dirty } = mount(true)
    await settle()
    const [original, program] = root.querySelectorAll('video')
    original.dispatchEvent(new Event('loadedmetadata'))
    program.dispatchEvent(new Event('loadedmetadata'))
    await click('.sequence .headers button:first-of-type')
    expect(el('.monitor:last-child .host').style.visibility).toBe('hidden')
    expect(el('.monitor:first-child .host').style.visibility).not.toBe('hidden')
    await click('.sequence .headers button:last-of-type')
    expect(program.muted).toBe(true)
    expect(original.muted).toBe(false)
    await click('.monitor:last-child [aria-label="clipTeaching.unmute"]')
    expect(program.muted).toBe(false)
    expect(el('.sequence .headers button:last-of-type').getAttribute('aria-pressed')).toBe('false')
    expect(dirty).not.toHaveBeenCalled()
  })

  it('previews draft edits, restores undo and falls back to source when the track is empty', async () => {
    const { dirty } = mount()
    await click('.sequence .track button:nth-child(2)')
    await change('.playhead', '2500')
    await key('s')
    expect(root.querySelectorAll('.sequence .track button')).toHaveLength(4)
    expect(el('.sequence .track button:nth-child(3)').getAttribute('aria-pressed')).toBe('true')
    await key('z', true)
    expect(root.querySelectorAll('.sequence .track button')).toHaveLength(3)
    expect(dirty).toHaveBeenLastCalledWith(false)
    for (const _slice of lesson.slices) await key('Delete')
    expect(el('.replay').disabled).toBe(true)
    expect(el('.actions .course-action').disabled).toBe(true)
    await key('a')
    expect(el('.playhead').value).toBe('0')
  })

  it('keeps local drafts through metadata updates but never transcribes an unsaved edit', async () => {
    const { state, dirty, finished } = mount()
    expect(root.querySelector('a')).toBeNull()
    expect(root.textContent).toContain('clipTeaching.inline.localHint')
    expect(root.textContent).not.toContain('clipTeaching.editor.save')
    await click('.sequence .track button:nth-child(2)')
    await change('.handle.start', '1200')
    await change('#clip-slice-name', 'My excerpt')
    expect(dirty).toHaveBeenCalledExactlyOnceWith(true)
    state.lesson = { ...state.lesson, preview_status: 'ready' }
    await settle()
    expect(el('#clip-slice-name').value).toBe('My excerpt')
    expect(el('.handle.start').value).toBe('1200')
    await key('s', true)
    await click('.finish')
    expect(api.startClipAnalysis).not.toHaveBeenCalled()
    expect(api.saveClipSequence).not.toHaveBeenCalled()
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    await click('.actions button.editor-tool')
    expect(dirty).toHaveBeenLastCalledWith(false)
    expect(lesson.slices[1].title).toBe('Repeated')
    await click('.finish')
    expect(api.startClipAnalysis).toHaveBeenCalledExactlyOnceWith('one', 3, 5)
    expect(finished).toHaveBeenCalledWith(expect.objectContaining({ editing_finished: true }))
  })

  it('saves the cut before transcription and retries failed starts without a second save', async () => {
    const { state, finished } = mount(true)
    await change('.handle.start', '1500')
    api.saveClipSequence.mockResolvedValueOnce({
      ...state.lesson,
      revision: 6,
      slices: [{ ...lesson.slices[0], start_ms: 1500 }],
    })
    api.startClipAnalysis.mockRejectedValueOnce(new Error('offline'))
    await click('.finish')
    expect(api.startClipAnalysis).toHaveBeenCalledWith('one', 3, 6)
    expect(root.textContent).toContain('clipTeaching.editor.finishFailed')
    expect(finished).not.toHaveBeenCalled()
    await click('.finish')
    expect(api.saveClipSequence).toHaveBeenCalledOnce()
    expect(finished).toHaveBeenCalledOnce()
  })

  it('publishes edits only for managers, preserves selection and reuses the returned revision', async () => {
    const { saved, dirty, state } = mount(true)
    await click('.sequence .track button:nth-child(2)')
    expect(el('a').getAttribute('href')).toBe('/clip-teaching/one/edit')
    await change('#clip-slice-name', 'Updated')
    const slices = [lesson.slices[0], { ...lesson.slices[1], title: 'Updated' }, lesson.slices[2]]
    const result = { ...state.lesson, revision: 6, slices }
    api.saveClipSequence.mockResolvedValueOnce(result)
    await key('s', true)
    expect(api.saveClipSequence).toHaveBeenCalledExactlyOnceWith('one', 'Lesson', 5, slices)
    expect(saved).toHaveBeenCalledExactlyOnceWith(result)
    expect(el('#clip-slice-name').value).toBe('Updated')
    expect(dirty).toHaveBeenLastCalledWith(false)
    expect(el('.actions .course-action').disabled).toBe(true)
    api.saveClipSequence.mockRejectedValueOnce(new Error('slice_invalid'))
    await change('#clip-slice-name', 'Another edit')
    expect(el('.save-button').textContent).toContain('clipTeaching.editor.save')
    await click('.save-button')
    expect(api.saveClipSequence.mock.calls[1][2]).toBe(6)
    expect(root.textContent).toContain('clipTeaching.editor.invalid')
    expect(dirty).toHaveBeenLastCalledWith(true)
  })

  it('retains conflicting edits until a confirmed reload replaces the published sequence', async () => {
    const { saved, dirty, state } = mount(true)
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false)
    await change('#clip-slice-name', 'Draft')
    api.saveClipSequence.mockRejectedValueOnce(new Error('revision_conflict'))
    await click('.finish')
    expect(api.startClipAnalysis).not.toHaveBeenCalled()
    expect(el('.actions .course-action').disabled).toBe(true)
    expect(saved).not.toHaveBeenCalled()
    await click('[role="alert"] button')
    expect(api.fetchClipLesson).not.toHaveBeenCalled()
    expect(el('#clip-slice-name').value).toBe('Draft')
    confirm.mockReturnValue(true)
    const latest = { ...state.lesson, revision: 9, slices: [lesson.slices[2]] }
    api.fetchClipLesson.mockResolvedValueOnce(latest)
    await click('[role="alert"] button')
    expect(saved).toHaveBeenCalledExactlyOnceWith(latest)
    expect(el('#clip-slice-name').value).toBe('Last')
    expect(dirty).toHaveBeenLastCalledWith(false)
  })

  it('does not silently rebase a dirty draft onto a newer published revision', async () => {
    const { state } = mount(true)
    await change('#clip-slice-name', 'Draft')
    state.lesson = { ...state.lesson, revision: 7 }
    await settle()
    expect(el('#clip-slice-name').value).toBe('Draft')
    expect(el('[role="alert"]').textContent).toContain('clipTeaching.editor.conflict')
    await key('s', true)
    expect(api.saveClipSequence).not.toHaveBeenCalled()
  })

  it('ignores a late save when the lesson changes', async () => {
    const { state, saved } = mount(true)
    let resolveSave!: (detail: ClipLessonDetail) => void
    api.saveClipSequence.mockReturnValueOnce(
      new Promise<ClipLessonDetail>((resolve) => {
        resolveSave = resolve
      })
    )
    await change('#clip-slice-name', 'Draft')
    await click('.actions .course-action')
    state.lesson = { ...lesson, id: 'two', slices: [lesson.slices[2]] }
    await settle()
    resolveSave({ ...lesson, revision: 6 })
    await settle()
    expect(saved).not.toHaveBeenCalled()
    expect(root.querySelector('a')).toBeNull()
    expect(el('#clip-slice-name').value).toBe('Last')
  })
})
