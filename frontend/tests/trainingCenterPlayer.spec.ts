import { createApp, nextTick } from 'vue'

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import CoursePlayer from '@/components/trainingCenter/CoursePlayer.vue'
import type { BeatResult, CenterLesson } from '@/utils/trainingCenterApi'

const mocks = vi.hoisted(() => ({
  fetch: vi.fn(),
  study: vi.fn(),
  chat: vi.fn(),
  jump: vi.fn(),
  beat: vi.fn<(...args: unknown[]) => Promise<BeatResult>>(),
  token: vi.fn(),
  tencent: vi.fn(),
  history: {
    location: '/certification/courses/lesson',
    state: { playLesson: '' },
    replace: vi.fn(),
  },
  attach: vi.fn(),
  levels: vi.fn<() => { height: number }[]>(),
  quality: vi.fn(),
  destroy: vi.fn(),
  leave: vi.fn(),
  update: vi.fn(),
  error: vi.fn(),
}))

vi.mock('@/utils/trainingCenterApi', () => ({
  fetchTrainingLesson: mocks.fetch,
  playTrainingLesson: mocks.token,
  trainingLessonMediaPath: () => '/lesson/media',
  beatTrainingLesson: mocks.beat,
  jumpTrainingLesson: mocks.jump,
}))
vi.mock('@/utils/apiClient', () => ({ apiRequestJson: mocks.study, apiPost: mocks.chat }))
vi.mock('@/composables/auth/useThinkingCoinSync', () => ({}))
vi.mock('@/components/diagram/DiagramSessionProvider.vue', () => ({
  default: {
    setup: () => ({ session: { selectNodes: vi.fn() } }),
    template: '<div><slot /></div>',
  },
}))
vi.mock('@/components/diagram/DiagramCanvasHost.vue', () => ({
  default: {
    emits: ['nodeClick'],
    template: `<button class="node" @click="$emit('nodeClick', { id: 'idea' })" />`,
  },
}))
vi.mock('vue-router', () => ({
  useRouter: () => ({ push: vi.fn(), options: { history: mocks.history } }),
  onBeforeRouteLeave: mocks.leave,
  onBeforeRouteUpdate: mocks.update,
}))
vi.mock('@/composables/core/useLanguage', () => ({
  useLanguage: () => ({
    isZh: { value: true },
    currentLanguage: { value: 'zh' },
    t: (key: string) => key,
    promptLanguage: { value: 'zh' },
  }),
}))
vi.mock('@/composables/core/useNotifications', () => ({
  useNotifications: () => ({ errorKey: mocks.error }),
}))
vi.mock('@/components/common/I18nText.vue', () => ({
  default: { props: ['k'], template: '<span>{{ k }}</span>' },
}))
vi.mock('tcplayer.js', () => ({ default: mocks.tencent }))
vi.mock('hls.js', () => ({
  default: class {
    static isSupported = () => true
    static Events = { ERROR: 'error', MANIFEST_PARSED: 'parsed' }
    levels = mocks.levels()
    set nextLevel(index: number) {
      mocks.quality(index)
    }
    on(event: string, callback: () => void) {
      if (event === 'parsed') callback()
    }
    loadSource = vi.fn()
    attachMedia = mocks.attach
    destroy = mocks.destroy
  },
}))

const progress = {
  credited_ms: 45_000,
  required_ms: 90_000,
  max_position_ms: 45_000,
  resume_ms: 12_000,
  last_activity_at: null,
  complete: false,
}
const result: BeatResult = { ...progress, accepted: true, snap_to_ms: null }
const lesson: CenterLesson = {
  ...progress,
  id: 'lesson',
  title: 'First',
  duration_ms: 100_000,
  has_video: true,
  status: 'published',
  playback: 'file',
  sort_order: 1,
  chapters: [
    { id: 'start', start_ms: 0, title: 'Start' },
    { id: 'locked', start_ms: 55_000, title: 'Later' },
  ],
}

let app: ReturnType<typeof createApp>

async function mount(playback: 'file' | 'vod' = 'file', changes: Partial<CenterLesson> = {}) {
  mocks.fetch.mockResolvedValue({ ...lesson, playback, ...changes })
  mocks.token.mockResolvedValue({ fileId: 'media' })
  mocks.tencent.mockImplementation((id: string) => {
    const video = document.getElementById(id) as HTMLVideoElement
    return {
      on: (name: string, handler: EventListener) => video.addEventListener(name, handler),
      currentTime(seconds?: number) {
        if (seconds != null) video.currentTime = seconds
        return video.currentTime
      },
      play: () => video.play(),
      pause: () => video.pause(),
      duration: () => 100,
      playbackRate: () => 1,
      dispose: vi.fn(),
    }
  })
  const root = document.createElement('div')
  document.body.appendChild(root)
  app = createApp(CoursePlayer, { lessonId: lesson.id })
  app.mount(root)
  await vi.waitFor(() =>
    expect(playback === 'file' ? mocks.attach : mocks.tencent).toHaveBeenCalled()
  )
  const video = root.querySelector('video')
  if (!video) throw new Error('Missing video element')
  const fire = (name: string) => video.dispatchEvent(new Event(name))
  return { video, fire, root }
}

beforeEach(() => {
  mocks.history.state.playLesson = ''
  mocks.levels.mockReturnValue([])
  vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(() => {})
  vi.spyOn(HTMLMediaElement.prototype, 'load').mockImplementation(() => {})
  mocks.beat.mockResolvedValue(result)
  mocks.study.mockResolvedValue({
    revision: 'version',
    cues: [
      { id: 0, start_ms: 0, end_ms: 55_000, text: 'Introduction' },
      { id: 1, start_ms: 55_000, end_ms: 80_000, text: 'Middle' },
      { id: 2, start_ms: 80_000, end_ms: 100_000, text: 'Summary' },
    ],
    map: {
      spec: { topic: 'First', children: [{ uid: 'idea', text: 'Summary' }] },
      anchors: { topic: 0, idea: 80_000 },
    },
  })
})

afterEach(() => {
  app?.unmount()
  document.body.replaceChildren()
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

describe('course classroom', () => {
  it.each(['file', 'vod'] as const)(
    'autoplays a selected %s lesson once and restores the bookmark',
    async (type) => {
      mocks.history.state.playLesson = lesson.id
      const play = vi.spyOn(HTMLMediaElement.prototype, 'play').mockResolvedValue()
      const { video, fire } = await mount(type)
      expect(play).toHaveBeenCalledOnce()
      expect(mocks.history.replace).toHaveBeenCalledWith(mocks.history.location, {
        playLesson: null,
      })
      fire('loadedmetadata')
      fire('seeked')
      fire('canplay')
      expect(video.currentTime).toBe(12)
      expect(play).toHaveBeenCalledOnce()
      expect(mocks.beat).not.toHaveBeenCalled()
      fire('playing')
      await vi.waitFor(() => expect(mocks.beat.mock.calls[0]?.[2]).toBe(12_000))
    }
  )

  it('keeps manual Play available without claiming progress when autoplay is blocked', async () => {
    mocks.history.state.playLesson = lesson.id
    const play = vi
      .spyOn(HTMLMediaElement.prototype, 'play')
      .mockRejectedValueOnce(new DOMException('Requires tap', 'NotAllowedError'))
      .mockResolvedValue()
    const { root } = await mount('file', { watched_ranges: [] })
    expect(root.textContent).not.toContain('trainingCenter.playFailed')
    expect(mocks.beat).not.toHaveBeenCalled()
    root.querySelector<HTMLButtonElement>('.play')?.click()
    expect(play).toHaveBeenCalledTimes(2)
  })

  it('does not start a selected lesson in a hidden tab', async () => {
    mocks.history.state.playLesson = lesson.id
    vi.spyOn(document, 'hidden', 'get').mockReturnValue(true)
    const play = vi.spyOn(HTMLMediaElement.prototype, 'play').mockResolvedValue()
    await mount()
    expect(play).not.toHaveBeenCalled()
  })

  it('shows the transcript summary under the lesson title without a map or chat request', async () => {
    const summary = '梯子搭错了方向，爬得越快，离目标越远。'
    mocks.study.mockResolvedValueOnce({ revision: 'current', summary, cues: [], map: null })
    const { root } = await mount('file', { watched_ranges: [] })
    expect(root.querySelector('h1 + .lesson-summary')?.textContent).toBe(summary)
    expect(root.querySelector('.lesson-summary + .actions')).toBeTruthy()
    expect(mocks.study).toHaveBeenCalledOnce()
    expect(mocks.chat).not.toHaveBeenCalled()
  })

  it('closes the numbered ring only after the server confirms 95% coverage', async () => {
    const near = {
      required_ms: 95_000,
      credited_ms: 94_999,
      watched_ranges: [[0, 94_999]] as [number, number][],
    }
    const { root, fire } = await mount('file', near)
    root.querySelector<HTMLButtonElement>('.toggle')?.click()
    await nextTick()
    const ring = root.querySelector('.marker .credit')
    expect(ring?.getAttribute('stroke-dashoffset')).toBe('1')
    mocks.beat.mockResolvedValueOnce({
      ...result,
      required_ms: 95_000,
      credited_ms: 95_000,
      watched_ranges: [[0, 95_000]],
      complete: true,
    })
    fire('loadedmetadata')
    fire('seeked')
    fire('playing')
    await vi.waitFor(() => expect(ring?.getAttribute('stroke-dashoffset')).toBe('0'))
    expect(root.querySelector('.lesson.finished .marker')?.textContent?.trim()).toBe('01')
  })

  it('preloads without a chat turn, streams an answer and keeps the same player across tabs', async () => {
    const { root, video, fire } = await mount('file', { watched_ranges: [[0, 45_000]] })
    fire('loadedmetadata')
    fire('seeked')
    await nextTick()
    expect(mocks.chat).not.toHaveBeenCalled()
    const input = root.querySelector('textarea')
    if (!input) throw new Error('Missing study chat')
    input.value = 'Explain'
    input.dispatchEvent(new Event('input'))
    mocks.chat.mockResolvedValueOnce(
      new Response(
        'data: {"event":"message","answer":"An "}\n\ndata: {"event":"message","answer":"idea"}\n\ndata: {"event":"message_end","conversation_id":"first"}\n\n'
      )
    )
    root.querySelector('form')?.dispatchEvent(new Event('submit'))
    await vi.waitFor(() =>
      expect(root.querySelector('.answer')?.textContent?.trim()).toBe('An idea')
    )
    expect(mocks.chat.mock.calls[0][1]).toEqual({
      question: 'Explain',
      position_ms: 12_000,
      language: 'zh',
    })
    const tabs = root.querySelectorAll<HTMLButtonElement>('[role="tab"]')
    tabs[0].dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true }))
    await nextTick()
    expect(tabs[1].getAttribute('aria-selected')).toBe('true')
    expect(root.querySelector('.lines [aria-current]')?.textContent).toContain('Introduction')
    const search = root.querySelector<HTMLInputElement>('input[type=search]')
    if (!search) throw new Error('Missing caption search')
    search.value = 'summ'
    search.dispatchEvent(new Event('input'))
    await nextTick()
    expect(root.querySelectorAll('.lines button')).toHaveLength(1)
    tabs[0].click()
    await nextTick()
    expect(root.querySelector('.answer')?.textContent?.trim()).toBe('An idea')
    expect(root.querySelector('video')).toBe(video)
    input.value = 'More'
    input.dispatchEvent(new Event('input'))
    mocks.chat.mockResolvedValueOnce(
      new Response(
        'data: {"event":"message","answer":"Draft"}\n\ndata: {"event":"message_replace","answer":"Final"}\n\ndata: {"event":"message_end"}\n\n'
      )
    )
    root.querySelector('form')?.dispatchEvent(new Event('submit'))
    await vi.waitFor(() =>
      expect(root.querySelectorAll('.answer')[1]?.textContent?.trim()).toBe('Final')
    )
    expect(mocks.chat.mock.calls[1][1].conversation_id).toBe('first')
    expect(mocks.beat).not.toHaveBeenCalled()
  })

  it('renders companion answers as markdown', async () => {
    const { root, fire } = await mount('file', { watched_ranges: [[0, 45_000]] })
    fire('loadedmetadata')
    fire('seeked')
    await nextTick()
    const input = root.querySelector('textarea')
    if (!input) throw new Error('Missing study chat')
    input.value = 'Explain'
    input.dispatchEvent(new Event('input'))
    mocks.chat.mockResolvedValueOnce(
      new Response(
        'data: {"event":"message","answer":"**核心**\\n\\n- 一点\\n\\n<script>alert(1)</script>"}\n\ndata: {"event":"message_end","conversation_id":"md"}\n\n'
      )
    )
    root.querySelector('form')?.dispatchEvent(new Event('submit'))
    await vi.waitFor(() => expect(root.querySelector('.answer strong')?.textContent).toBe('核心'))
    expect(root.querySelector('.answer li')?.textContent).toBe('一点')
    expect(root.querySelector('.answer script')).toBeNull()
    expect(root.querySelector('.answer')?.textContent).toContain('<script>alert(1)</script>')
  })

  it('jumps by map node only, keeps the gap locked and returns to its start', async () => {
    const watched = { watched_ranges: [[0, 45_000]] as [number, number][], first_gap_ms: 45_000 }
    const { root, video, fire } = await mount('file', watched)
    fire('loadedmetadata')
    fire('seeked')
    mocks.jump.mockResolvedValueOnce({ ...result, ...watched, resume_ms: 80_000 })
    root.querySelectorAll<HTMLButtonElement>('[role="tab"]')[2].click()
    await vi.waitFor(() => expect(root.querySelector('.node')).toBeTruthy())
    root.querySelector<HTMLButtonElement>('.node')?.click()
    await vi.waitFor(() => expect(video.currentTime).toBe(80))
    expect(mocks.jump.mock.calls[0].slice(2)).toEqual(['idea', 'version'])
    fire('seeking')
    fire('seeked')
    expect(video.currentTime).toBe(80)
    root.querySelector<HTMLButtonElement>('.toggle')?.click()
    await nextTick()
    expect(root.querySelector('.marker .credit')?.getAttribute('stroke-dashoffset')).toBe('50')
    expect(root.querySelectorAll<HTMLButtonElement>('.chapter')[1].disabled).toBe(true)
    expect(root.querySelectorAll<HTMLButtonElement>('.lines button')[1].disabled).toBe(true)
    expect(root.querySelector('.lines [aria-current]')?.textContent).toContain('Summary')
    root.querySelector<HTMLButtonElement>('.gap')?.click()
    expect(video.currentTime).toBe(45)
  })

  it('keeps the draft and transcript when refreshing a stale map fails', async () => {
    const { root } = await mount('file', { watched_ranges: [] })
    const draft = root.querySelector('textarea')
    if (!draft) throw new Error('Missing chat')
    draft.value = 'Keep this question'
    draft.dispatchEvent(new Event('input'))
    mocks.jump.mockRejectedValueOnce(new Error('stale_map'))
    root.querySelectorAll<HTMLButtonElement>('[role="tab"]')[2].click()
    await vi.waitFor(() => expect(root.querySelector('.node')).toBeTruthy())
    root.querySelector<HTMLButtonElement>('.node')?.click()
    mocks.study.mockRejectedValueOnce(new Error('offline'))
    await vi.waitFor(() => expect(root.querySelector('.notice button')).toBeTruthy())
    root.querySelector<HTMLButtonElement>('.notice button')?.click()
    await vi.waitFor(() => expect(root.textContent).toContain('trainingCenter.study.jumpFailed'))
    expect(root.querySelector('textarea')?.value).toBe('Keep this question')
    expect(root.querySelector('.lines')?.textContent).toContain('Introduction')
  })

  it('keeps playback available when the transcript cannot load', async () => {
    mocks.study.mockRejectedValueOnce(new Error('offline'))
    const { root, video, fire } = await mount('file', { watched_ranges: [[0, 45_000]] })
    fire('loadedmetadata')
    expect(video.currentTime).toBe(12)
    expect(root.textContent).toContain('trainingCenter.study.unavailable')
    expect(root.querySelector('.lesson-summary')).toBeNull()
    root.querySelector<HTMLButtonElement>('.notice button')?.click()
    await vi.waitFor(() => expect(root.querySelector('textarea')).toBeTruthy())
    expect(root.querySelector('video')).toBe(video)
  })

  function mockCaptions() {
    const track = { mode: 'disabled', addCue: vi.fn(), removeCue: vi.fn() }
    const events = new EventTarget()
    vi.stubGlobal(
      'VTTCue',
      class {
        constructor(
          public start: number,
          public end: number,
          public text: string
        ) {}
      }
    )
    vi.spyOn(HTMLMediaElement.prototype, 'addTextTrack').mockReturnValue(
      track as unknown as TextTrack
    )
    vi.spyOn(HTMLMediaElement.prototype, 'textTracks', 'get').mockReturnValue(
      events as TextTrackList
    )
    return { track, events }
  }

  function menuButton(root: HTMLElement, kind: string) {
    const button = root.querySelector<HTMLButtonElement>(`.${kind}-picker [aria-haspopup]`)
    if (!button) throw new Error(`Missing ${kind} button`)
    return button
  }

  async function openMenu(root: HTMLElement, kind: string) {
    menuButton(root, kind).click()
    await nextTick()
    const panel = root.querySelector<HTMLElement>(`.stage .${kind}-menu`)
    if (!panel) throw new Error(`Missing ${kind} menu`)
    return panel
  }

  async function choose(root: HTMLElement, kind: string, value: string) {
    const panel = root.querySelector(`.${kind}-menu`) ?? (await openMenu(root, kind))
    const option = panel.querySelector<HTMLButtonElement>(`[role=option][value="${value}"]`)
    if (!option) throw new Error(`Missing ${kind} ${value}`)
    option.click()
    await nextTick()
  }

  it('puts the study controls in one row with audio and fullscreen, fading only during playback', async () => {
    const { root, video, fire } = await mount('file', { watched_ranges: [] })
    expect(video.controls).toBe(false)
    expect(root.querySelectorAll('.controls')).toHaveLength(1)
    const overlay = root.querySelector('.stage > .controls')
    expect(overlay?.querySelectorAll('.scrubber')).toHaveLength(1)
    const row = overlay?.querySelector('.control-row')
    expect(row?.querySelector('.play')).toBeTruthy()
    expect(row?.querySelector('.audio')).toBeTruthy()
    expect(row?.querySelector('[aria-pressed]')).toBeTruthy()
    expect(row?.querySelector('select')).toBeNull()
    expect(row?.querySelectorAll('[aria-haspopup="dialog"]')).toHaveLength(3)
    expect(row?.lastElementChild?.classList.contains('fullscreen')).toBe(true)
    const key = new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true, cancelable: true })
    menuButton(root, 'speed').dispatchEvent(key)
    expect(key.defaultPrevented).toBe(false)

    vi.useFakeTimers()
    fire('playing')
    await vi.advanceTimersByTimeAsync(2600)
    expect(overlay?.classList.contains('idle')).toBe(true)
    for (const action of ['pointermove', 'pointerdown', 'keydown']) {
      fire(action)
      await nextTick()
      expect(overlay?.classList.contains('idle')).toBe(false)
      await vi.advanceTimersByTimeAsync(2600)
      expect(overlay?.classList.contains('idle')).toBe(true)
    }
    fire('pause')
    await vi.advanceTimersByTimeAsync(2600)
    expect(overlay?.classList.contains('idle')).toBe(false)
  })

  it('plays, pauses, mutes, adjusts volume and enters fullscreen with the entire stage', async () => {
    const play = vi.spyOn(HTMLMediaElement.prototype, 'play').mockResolvedValue()
    const enter = vi.fn().mockResolvedValue(undefined)
    const exit = vi.fn().mockResolvedValue(undefined)
    Object.defineProperty(HTMLElement.prototype, 'requestFullscreen', {
      configurable: true,
      value: enter,
    })
    Object.defineProperty(document, 'exitFullscreen', { configurable: true, value: exit })
    try {
      const { root, video, fire } = await mount('file', { watched_ranges: [] })
      root.querySelector<HTMLButtonElement>('.play')?.click()
      expect(play).toHaveBeenCalledOnce()
      vi.spyOn(video, 'paused', 'get').mockReturnValue(false)
      fire('playing')
      await nextTick()
      expect(root.querySelector('.play')?.getAttribute('aria-label')).toBe(
        'trainingCenter.player.pause'
      )
      video.click()
      expect(video.pause).toHaveBeenCalledOnce()
      root.querySelector<HTMLButtonElement>('.audio')?.click()
      expect(video.muted).toBe(true)
      const slider = root.querySelector<HTMLInputElement>('.volume')
      if (!slider) throw new Error('Missing volume slider')
      slider.value = '0.35'
      slider.dispatchEvent(new Event('input'))
      expect(video.muted).toBe(false)
      expect(video.volume).toBeCloseTo(0.35)
      const expand = root.querySelector<HTMLButtonElement>('.fullscreen')
      expand?.click()
      await vi.waitFor(() => expect(enter).toHaveBeenCalledOnce())
      expect(enter.mock.contexts[0]).toBe(root.querySelector('.stage'))
      Object.defineProperty(document, 'fullscreenElement', {
        configurable: true,
        value: root.querySelector('.stage'),
      })
      document.dispatchEvent(new Event('fullscreenchange'))
      await vi.waitFor(() =>
        expect(expand?.getAttribute('aria-label')).toBe('trainingCenter.player.exitFullscreen')
      )
      expand?.click()
      expect(exit).toHaveBeenCalledOnce()
    } finally {
      Reflect.deleteProperty(HTMLElement.prototype, 'requestFullscreen')
      Reflect.deleteProperty(document, 'exitFullscreen')
      Reflect.deleteProperty(document, 'fullscreenElement')
    }
  })

  it('previews without seeking and commits only watched destinations on the single scrubber', async () => {
    const { root, video, fire } = await mount('file', {
      watched_ranges: [
        [0, 45_000],
        [80_000, 90_000],
      ],
    })
    fire('loadedmetadata')
    fire('seeked')
    await nextTick()
    const slider = root.querySelector<HTMLInputElement>('.scrubber')
    if (!slider) throw new Error('Missing scrubber')
    expect(slider.value).toBe('12000')
    slider.value = '60000'
    slider.dispatchEvent(new Event('input'))
    await nextTick()
    expect(root.querySelector('.time')?.textContent).toContain('01:00')
    expect(video.currentTime).toBe(12)
    slider.dispatchEvent(new Event('change'))
    await nextTick()
    expect(video.currentTime).toBe(12)
    expect(slider.value).toBe('12000')
    slider.value = '85000'
    slider.dispatchEvent(new Event('change'))
    await nextTick()
    expect(video.currentTime).toBe(85)
    expect(slider.value).toBe('85000')
  })

  it('starts with captions on and toggles them independently of the transcript tab', async () => {
    const { track, events } = mockCaptions()
    const { root } = await mount('file', { watched_ranges: [] })
    expect(track.addCue).toHaveBeenCalledTimes(3)
    expect(track.addCue.mock.calls[1][0]).toMatchObject({ start: 55, end: 80, text: 'Middle' })
    const tabs = root.querySelectorAll<HTMLButtonElement>('[role="tab"]')
    const toggle = root.querySelector<HTMLButtonElement>('.controls [aria-pressed]')
    expect(toggle?.getAttribute('aria-pressed')).toBe('true')
    expect(track.mode).toBe('showing')
    toggle?.click()
    tabs[1].click()
    await nextTick()
    expect(track.mode).toBe('disabled')
    expect(root.querySelector('.tools [aria-pressed]')).toBeNull()
    toggle?.click()
    await nextTick()
    tabs[0].click()
    await nextTick()
    expect(track.mode).toBe('showing')
    track.mode = 'disabled'
    events.dispatchEvent(new Event('change'))
    await nextTick()
    expect(toggle?.getAttribute('aria-pressed')).toBe('false')
  })

  it('translates the native track on demand and restores the original cues on failure', async () => {
    const { track } = mockCaptions()
    const session = { translate: vi.fn(async (text: string) => `<${text}>`), destroy: vi.fn() }
    const create = vi
      .fn()
      .mockResolvedValueOnce(session)
      .mockRejectedValueOnce(new Error('offline'))
    vi.stubGlobal('Translator', {
      availability: async ({ targetLanguage }: { targetLanguage: string }) =>
        targetLanguage === 'en' ? 'downloadable' : 'unavailable',
      create,
    })
    const { root } = await mount('file', { watched_ranges: [] })
    const panel = await openMenu(root, 'language')
    expect(
      Array.from(panel.querySelectorAll('[role=option]'), (o) => o.getAttribute('value'))
    ).toEqual(['zh', 'en'])
    expect(create).not.toHaveBeenCalled()
    await choose(root, 'language', 'en')
    await vi.waitFor(() => expect(track.addCue.mock.calls[1][0].text).toBe('&lt;Middle&gt;'))
    expect(create).toHaveBeenCalledWith(
      expect.objectContaining({ sourceLanguage: 'zh', targetLanguage: 'en' })
    )
    expect(track.addCue).toHaveBeenCalledTimes(3)
    expect(menuButton(root, 'language').getAttribute('aria-expanded')).toBe('false')
    expect(
      (await openMenu(root, 'language'))
        .querySelector('[aria-selected="true"]')
        ?.getAttribute('value')
    ).toBe('en')
    await choose(root, 'language', 'zh')
    expect(session.destroy).toHaveBeenCalledOnce()
    expect(track.addCue.mock.calls[1][0].text).toBe('Middle')
    await choose(root, 'language', 'en')
    await vi.waitFor(() => expect(root.textContent).toContain('trainingCenter.player.fallback'))
    expect(menuButton(root, 'language').getAttribute('aria-label')).toContain(
      'trainingCenter.player.original'
    )
  })

  it('searches native and localized language names, keeps the player visible and restores focus', async () => {
    mockCaptions()
    vi.stubGlobal('Translator', { availability: async () => 'available', create: vi.fn() })
    const { root, fire } = await mount('file', { watched_ranges: [] })
    vi.useFakeTimers()
    fire('playing')
    const panel = await openMenu(root, 'language')
    await vi.advanceTimersByTimeAsync(3000)
    expect(root.querySelector('.controls.idle')).toBeNull()
    const input = panel.querySelector('input')
    if (!input) throw new Error('Missing language search')
    for (const query of ['English', '英语', 'en']) {
      input.value = query
      input.dispatchEvent(new Event('input'))
      await nextTick()
      expect(panel.querySelector('[value="en"]')?.textContent).toContain('English')
    }
    input.value = '英语'
    input.dispatchEvent(new Event('input'))
    await nextTick()
    input.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowDown', bubbles: true }))
    expect(document.activeElement?.getAttribute('value')).toBe('en')
    document.activeElement?.dispatchEvent(
      new KeyboardEvent('keydown', { key: 'Escape', bubbles: true })
    )
    await nextTick()
    expect(root.querySelector('.language-menu')).toBeNull()
    expect(document.activeElement).toBe(menuButton(root, 'language'))
  })

  it('explains unavailable translation while preserving the original caption option', async () => {
    mockCaptions()
    vi.stubGlobal('Translator', undefined)
    const { root } = await mount('file', { watched_ranges: [] })
    const panel = await openMenu(root, 'language')
    expect(panel.textContent).toContain('trainingCenter.player.localOnly')
    expect(panel.querySelectorAll('[role="option"]')).toHaveLength(1)
    expect(panel.querySelector('[aria-selected="true"]')?.getAttribute('value')).toBe('zh')
  })

  it('prioritizes a map jump and ignores late translations after returning to Chinese', async () => {
    const { track } = mockCaptions()
    const first = Promise.withResolvers<string>()
    const last = Promise.withResolvers<string>()
    const translate = vi.fn().mockReturnValueOnce(first.promise).mockReturnValueOnce(last.promise)
    vi.stubGlobal('Translator', {
      availability: async () => 'available',
      create: async () => ({ translate, destroy: vi.fn() }),
    })
    const { root, video, fire } = await mount('file', { watched_ranges: [] })
    fire('loadedmetadata')
    fire('seeked')
    await choose(root, 'language', 'en')
    await vi.waitFor(() => expect(translate).toHaveBeenCalledWith('Introduction'))
    mocks.jump.mockResolvedValueOnce({ ...result, watched_ranges: [], resume_ms: 80_000 })
    root.querySelectorAll<HTMLButtonElement>('[role="tab"]')[2].click()
    await vi.waitFor(() => expect(root.querySelector('.node')).toBeTruthy())
    root.querySelector<HTMLButtonElement>('.node')?.click()
    await vi.waitFor(() => expect(video.currentTime).toBe(80))
    first.resolve('Translated introduction')
    await vi.waitFor(() => expect(translate).toHaveBeenNthCalledWith(2, 'Summary'))
    await choose(root, 'language', 'zh')
    last.resolve('Late summary')
    await nextTick()
    expect(track.addCue.mock.calls.map(([cue]) => cue.text)).toEqual([
      'Introduction',
      'Middle',
      'Summary',
    ])
  })

  it('keeps auto for a single stream and controls speed even without a transcript', async () => {
    mocks.study.mockRejectedValueOnce(new Error('offline'))
    const { video, root, fire } = await mount('file', { watched_ranges: [] })
    Object.defineProperty(video, 'videoHeight', { value: 1080 })
    fire('resize')
    await nextTick()
    const quality = await openMenu(root, 'quality')
    expect(quality.querySelector('[aria-selected="true"]')?.textContent).toContain('1080p')
    expect(quality.querySelectorAll('[role=option]')).toHaveLength(1)
    expect(quality.textContent).toContain('trainingCenter.player.autoOnly')
    const speed = await openMenu(root, 'speed')
    expect(root.querySelectorAll('.player-menu')).toHaveLength(1)
    expect(quality.isConnected).toBe(false)
    expect(speed.querySelector('input')).toBeNull()
    expect(speed.querySelectorAll('[role=option]')).toHaveLength(7)
    await choose(root, 'speed', '1.75')
    expect(video.playbackRate).toBe(1.75)
    expect(menuButton(root, 'speed').textContent).toContain('1.75×')
    expect(document.activeElement).toBe(menuButton(root, 'speed'))
    expect(menuButton(root, 'language').disabled).toBe(true)
  })

  it('switches real playlist levels by height and returns to adaptive playback', async () => {
    mocks.levels.mockReturnValue([{ height: 720 }, { height: 1080 }, { height: 480 }])
    const { root } = await mount('file', { watched_ranges: [] })
    const quality = await openMenu(root, 'quality')
    expect(
      Array.from(quality.querySelectorAll<HTMLButtonElement>('[role=option]'), (o) => o.value)
    ).toEqual(['-1', '480', '720', '1080'])
    await choose(root, 'quality', '480')
    expect(mocks.quality).toHaveBeenLastCalledWith(2)
    expect(menuButton(root, 'quality').textContent).toContain('480p')
    const reopened = await openMenu(root, 'quality')
    expect(reopened.querySelector('[aria-selected="true"]')?.textContent).toContain('480p')
    await choose(root, 'quality', '1080')
    expect(mocks.quality).toHaveBeenLastCalledWith(1)
    await choose(root, 'quality', '-1')
    expect(mocks.quality).toHaveBeenLastCalledWith(-1)
  })

  it.each(['file', 'vod'] as const)(
    'restores %s before saving and uses one timeline',
    async (type) => {
      const { video, fire, root } = await mount(type)
      if (type === 'file') expect(video.controls).toBe(true)
      else expect(mocks.tencent.mock.calls[0][1].controlBar.progressControl).toBe(true)
      expect(root.querySelector('.play-line')).toBeNull()
      fire('loadedmetadata')
      expect(video.currentTime).toBe(12)
      fire('playing')
      await nextTick()
      expect(mocks.beat).not.toHaveBeenCalled()
      fire('seeked')
      await vi.waitFor(() => expect(mocks.beat).toHaveBeenCalledTimes(1))
      expect(mocks.beat.mock.calls[0][2]).toBe(12_000)
      video.currentTime = 15
      fire('timeupdate')
      fire('loadedmetadata')
      expect(video.currentTime).toBe(15)
      video.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowLeft', bubbles: true }))
      expect(video.currentTime).toBe(10)
      fire('seeked')
      fire('pause')
      await mocks.leave.mock.calls[0][0]()
      expect(mocks.beat.mock.calls.map((call) => call.slice(2))).toContainEqual([10_000, 'seek'])
      expect(mocks.beat.mock.calls.at(-1)?.slice(2)).toEqual([10_000, 'release', 100])
    }
  )

  it('renders locked chapters, and ignores idle visits without touching the watch', async () => {
    const { fire, root } = await mount()
    fire('loadedmetadata')
    fire('seeked')
    root.querySelector<HTMLButtonElement>('.toggle')?.click()
    await nextTick()
    const chapters = root.querySelectorAll<HTMLButtonElement>('.chapter')
    expect(chapters[0].getAttribute('aria-current')).toBe('location')
    expect(chapters[1].disabled).toBe(true)
    await mocks.leave.mock.calls[0][0]()
    expect(mocks.beat).not.toHaveBeenCalled()
  })

  it('corrects native scrubbing before a locked segment loads and pauses on hide', async () => {
    const { fire, video } = await mount()
    fire('loadedmetadata')
    fire('seeked')
    fire('playing')
    video.currentTime = 80
    fire('seeking')
    expect(video.currentTime).toBe(45)
    fire('seeked')
    vi.spyOn(document, 'hidden', 'get').mockReturnValue(true)
    document.dispatchEvent(new Event('visibilitychange'))
    expect(video.pause).toHaveBeenCalled()
    await mocks.leave.mock.calls[0][0]()
    expect(mocks.beat.mock.calls.some((args) => args[2] === 80_000)).toBe(false)
  })

  it('serializes a pause and rapid navigation behind an in-flight beat', async () => {
    const { fire, video } = await mount()
    const first = Promise.withResolvers<BeatResult>()
    mocks.beat.mockReturnValueOnce(first.promise)
    fire('loadedmetadata')
    fire('seeked')
    fire('playing')
    video.currentTime = 16
    fire('pause')
    const leaving = mocks.update.mock.calls[0][0](
      { params: { lessonId: 'next' } },
      { params: { lessonId: 'lesson' } }
    )
    await nextTick()
    expect(mocks.beat).toHaveBeenCalledTimes(1)
    first.resolve(result)
    await leaving
    expect(mocks.beat.mock.calls.map((args) => args.slice(2))).toEqual([
      [12_000, 'watch', 100],
      [16_000, 'watch', 100],
      [16_000, 'release', 100],
    ])
  })

  it('stops on a held session without sending a release for the other tab', async () => {
    const { fire, root, video } = await mount()
    mocks.beat.mockRejectedValueOnce(new Error('session_held'))
    fire('loadedmetadata')
    fire('seeked')
    fire('playing')
    await vi.waitFor(() => expect(root.textContent).toContain('trainingCenter.playbackBusy'))
    expect(video.pause).toHaveBeenCalled()
    await mocks.leave.mock.calls[0][0]()
    expect(mocks.beat).toHaveBeenCalledTimes(1)
  })

  it('flushes on end, displays a save failure and retries without an idle timer', async () => {
    const { fire, video, root } = await mount()
    vi.useFakeTimers()
    fire('loadedmetadata')
    fire('seeked')
    fire('playing')
    await vi.advanceTimersByTimeAsync(15_000)
    expect(mocks.beat).toHaveBeenCalledTimes(2)
    mocks.beat.mockRejectedValueOnce(new Error('offline'))
    video.currentTime = 17
    fire('ended')
    await vi.advanceTimersByTimeAsync(30_000)
    expect(mocks.beat).toHaveBeenCalledTimes(3)
    expect(root.textContent).toContain('trainingCenter.saveFailed')
    root.querySelector<HTMLButtonElement>('.save-alert button')?.click()
    await vi.advanceTimersByTimeAsync(1)
    expect(root.textContent).not.toContain('trainingCenter.saveFailed')
    expect(mocks.beat.mock.calls.at(-1)?.[2]).toBe(17_000)
    await mocks.leave.mock.calls[0][0]()
  })
})
