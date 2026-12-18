import { createApp, h, nextTick, reactive, ref } from 'vue'

import TCPlayer from 'tcplayer.js'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import ClipTeachingPlayer from '@/components/clipTeaching/ClipTeachingPlayer.vue'
import { playClipLesson } from '@/utils/clipTeachingApi'

const vodBuffer = vi.hoisted(() => vi.fn<() => TimeRanges | undefined>())

vi.mock('@/composables/core/useLanguage', () => ({
  useLanguage: () => ({ isZh: { value: true }, t: (key: string) => key }),
}))
vi.mock('@/components/common/I18nText.vue', () => ({
  default: { props: { k: String }, template: '<span>{{ k }}</span>' },
}))
vi.mock('@/utils/clipTeachingApi', () => ({ playClipLesson: vi.fn() }))
vi.mock('tcplayer.js', () => ({
  default: vi.fn((id: string) => {
    const video = document.getElementById(id) as HTMLVideoElement
    return {
      duration: () => video.duration,
      buffered: vodBuffer,
      currentTime: (ms?: number) => {
        if (ms != null) video.currentTime = ms
        return video.currentTime
      },
      pause: () => video.pause(),
      play: () => video.play(),
      on: (name: string, fn: EventListener) => video.addEventListener(name, fn),
      dispose: () => video.remove(),
    }
  }),
}))

const props = {
  lessonId: 'test',
  sourceVersion: 1,
  slices: [
    { id: 'one', title: 'A', start_ms: 5000, end_ms: null },
    { id: 'two', title: 'B', start_ms: 1000, end_ms: 3000 },
    { id: 'three', title: 'C', start_ms: 1000, end_ms: 3000 },
  ],
}

beforeEach(() => {
  vodBuffer.mockReset()
  vi.spyOn(HTMLMediaElement.prototype, 'duration', 'get').mockReturnValue(8)
  vi.spyOn(HTMLMediaElement.prototype, 'load').mockImplementation(() => {})
  vi.spyOn(HTMLMediaElement.prototype, 'play').mockImplementation(async function (
    this: HTMLMediaElement
  ) {
    this.dispatchEvent(new Event('play'))
  })
  vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(function (
    this: HTMLMediaElement
  ) {
    this.dispatchEvent(new Event('pause'))
  })
})
afterEach(() => {
  document.body.replaceChildren()
})

function timeRanges(...pairs: [number, number][]): TimeRanges {
  return { length: pairs.length, start: (i) => pairs[i][0], end: (i) => pairs[i][1] }
}

function bufferedMilliseconds(duration: number) {
  const ms = (percent: string) => Math.round((Number.parseFloat(percent) * duration) / 100)
  return Array.from(document.querySelectorAll<HTMLElement>('.track .buffered'), ({ style }) => [
    ms(style.left),
    ms(style.width),
  ])
}

describe.each(['local', 'vod'])('%s clip playback', (mode) => {
  async function mountPlayer() {
    vi.mocked(playClipLesson).mockResolvedValue(
      mode === 'local'
        ? { mode: 'local', url: '/video' }
        : { mode: 'vod', appId: 'a', fileId: 'f', psign: 's', licenseKey: 'k', licenseUrl: 'u' }
    )
    const player = ref<InstanceType<typeof ClipTeachingPlayer>>()
    const config = reactive({
      ...props,
      sourceMode: false,
      locked: false,
      chapters: [{ id: 2, ms: 3500, label: 'AI chapter', active: true }],
      markers: [{ id: 2, ms: 3500, endMs: 4200, label: 'Observation', active: false }],
      caption: '',
    })
    const onTime = vi.fn()
    const onDuration = vi.fn()
    const onChapter = vi.fn()
    const onMarker = vi.fn()
    const app = createApp({
      render: () =>
        h(
          ClipTeachingPlayer,
          { ...config, ref: player, onTime, onDuration, onChapter, onMarker },
          () => h('svg', { class: 'drawing' })
        ),
    })
    app.mount(document.body.appendChild(document.createElement('div')))
    await vi.waitFor(() => {
      const video = document.querySelector('video')
      video?.dispatchEvent(new Event('loadedmetadata'))
      expect(video?.currentTime).toBe(5)
    })
    const video = document.querySelector('video')
    if (!video) throw new Error('Player did not attach the media element')
    expect(onDuration).toHaveBeenCalledWith(8000)
    await nextTick()
    return { app, config, player, video, onTime, onChapter, onMarker }
  }

  it('replays the right occurrence, handles ended, range stops and source replacement', async () => {
    const { app, video, player, config, onTime } = await mountPlayer()
    video.dispatchEvent(new Event('play'))
    video.currentTime = 8
    video.dispatchEvent(new Event('ended'))
    expect(video.currentTime).toBe(1)
    expect(onTime).toHaveBeenLastCalledWith({ sliceId: 'two', sourceMs: 1000, sequenceMs: 3000 })
    video.currentTime = 3
    video.dispatchEvent(new Event('timeupdate'))
    expect(video.currentTime).toBe(1)
    expect(onTime).toHaveBeenLastCalledWith({ sliceId: 'three', sourceMs: 1000, sequenceMs: 5000 })
    player.value?.seek(3200, true, 4000)
    expect(video.currentTime).toBe(1.2)
    video.currentTime = 2.1
    video.dispatchEvent(new Event('timeupdate'))
    expect(video.currentTime).toBe(1.999)
    config.sourceMode = true
    await nextTick()
    player.value?.seek(500)
    expect(video.currentTime).toBe(0.5)
    expect(playClipLesson).toHaveBeenCalledTimes(1)
    config.sourceVersion = 2
    await vi.waitFor(() => expect(playClipLesson).toHaveBeenCalledTimes(2))
    expect(document.querySelector('video')).not.toBe(video)
    app.unmount()
  })

  it('preloads, clips and repeats buffered ranges and updates after eviction and reset', async () => {
    const { app, video, config } = await mountPlayer()
    expect(video.preload).toBe('auto')
    const ranges = timeRanges([0, 0.5], [1.5, 3.5], [4, 5.7])
    const native = vi.spyOn(video, 'buffered', 'get')
    if (mode === 'vod') {
      expect(TCPlayer).toHaveBeenCalledWith(
        expect.any(String),
        expect.objectContaining({
          preload: 'auto',
          hlsConfig: {
            maxBufferLength: 120,
            maxMaxBufferLength: 120,
            backBufferLength: 30,
            startFragPrefetch: false,
          },
        })
      )
      vodBuffer.mockReturnValue(ranges)
    } else native.mockReturnValue(ranges)
    video.dispatchEvent(new Event('progress'))
    await nextTick()
    expect(bufferedMilliseconds(7000)).toEqual([
      [0, 700],
      [3500, 1500],
      [5500, 1500],
    ])
    vodBuffer.mockReturnValue(undefined)
    native.mockReturnValue(timeRanges([6, 7]))
    video.dispatchEvent(new Event('timeupdate'))
    await nextTick()
    expect(bufferedMilliseconds(7000)).toEqual([[1000, 1000]])
    config.sourceMode = true
    await nextTick()
    expect(bufferedMilliseconds(8000)).toEqual([[6000, 1000]])
    video.dispatchEvent(new Event('seeking'))
    config.sourceVersion++
    await nextTick()
    video.dispatchEvent(new Event('progress'))
    await nextTick()
    expect(bufferedMilliseconds(8000)).toEqual([])
    expect(document.querySelector('.buffering')).toBeNull()
    app.unmount()
  })

  it('distinguishes actual waits from paused or still playable network stalls', async () => {
    const { app, video } = await mountPlayer()
    const readyState = vi.spyOn(video, 'readyState', 'get')
    async function check(event: string, visible: boolean) {
      video.dispatchEvent(new Event(event))
      await nextTick()
      expect(!!document.querySelector('.buffering[aria-label="clipTeaching.buffering"]')).toBe(
        visible
      )
    }
    await check('stalled', false)
    await check('playing', false)
    readyState.mockReturnValue(HTMLMediaElement.HAVE_FUTURE_DATA)
    await check('stalled', false)
    readyState.mockReturnValue(HTMLMediaElement.HAVE_CURRENT_DATA)
    await check('stalled', true)
    await check('canplay', false)
    await check('waiting', true)
    await check('playing', false)
    await check('waiting', true)
    await check('pause', false)
    await check('waiting', false)
    await check('seeking', true)
    await check('seeked', false)
    await check('play', false)
    await check('waiting', true)
    await check('error', false)
    expect(document.querySelector('[role="alert"]')).not.toBeNull()
    app.unmount()
  })

  it('previews drags, commits one seek and ignores stale source ticks during the jump', async () => {
    const { app, video, onTime } = await mountPlayer()
    const slider = document.querySelector<HTMLInputElement>('.timeline input')
    if (!slider) throw new Error('Missing seek bar')
    video.dispatchEvent(new Event('play'))
    slider.value = '3500'
    slider.dispatchEvent(new Event('input'))
    await nextTick()
    expect(document.querySelector<HTMLElement>('.progress')?.style.width).toBe('50%')
    expect(video.currentTime).toBe(5)
    slider.dispatchEvent(new Event('pointercancel'))
    await nextTick()
    expect(slider.value).toBe('0')
    slider.value = '3500'
    slider.dispatchEvent(new Event('input'))
    slider.dispatchEvent(new Event('change'))
    expect(video.currentTime).toBe(1.5)
    video.dispatchEvent(new Event('seeking'))
    video.currentTime = 5
    video.dispatchEvent(new Event('timeupdate'))
    expect(onTime).toHaveBeenLastCalledWith({ sliceId: 'two', sourceMs: 1500, sequenceMs: 3500 })
    video.currentTime = 1.6
    video.dispatchEvent(new Event('seeked'))
    expect(onTime).toHaveBeenLastCalledWith({ sliceId: 'two', sourceMs: 1600, sequenceMs: 3600 })
    app.unmount()
  })

  it('routes chapter clicks separately from observations and keeps captions under the drawing layer', async () => {
    const { app, video, config, onChapter, onMarker } = await mountPlayer()
    const chapter = document.querySelector<HTMLButtonElement>('.chapter')
    if (!chapter) throw new Error('Missing AI chapter dot')
    expect(chapter.style.left).toBe('50%')
    expect(chapter.getAttribute('aria-current')).toBe('time')
    expect(chapter.title).toBe('AI chapter')
    chapter.click()
    expect(onChapter).toHaveBeenCalledWith(2)
    expect(onMarker).not.toHaveBeenCalled()
    expect(video.currentTime).toBe(5)
    document.querySelector<HTMLButtonElement>('.marker')?.click()
    expect(onMarker).toHaveBeenCalledWith(2)
    config.locked = true
    expect(document.querySelector('.caption')).toBeNull()
    config.caption = 'Current cue'
    await nextTick()
    expect(chapter.disabled).toBe(true)
    chapter.click()
    expect(onChapter).toHaveBeenCalledTimes(1)
    const cc = document.querySelector<HTMLButtonElement>('[aria-label="clipTeaching.captions"]')
    if (!cc) throw new Error('Missing caption toggle')
    expect(cc.getAttribute('aria-pressed')).toBe('true')
    expect(document.querySelector('.stage .picture .caption')?.textContent).toBe('Current cue')
    expect(document.querySelector('.caption + .drawing')).not.toBeNull()
    cc.click()
    config.caption = 'Next cue'
    await nextTick()
    expect(cc.getAttribute('aria-pressed')).toBe('false')
    expect(document.querySelector('.caption')).toBeNull()
    cc.click()
    await nextTick()
    expect(document.querySelector('.caption')?.textContent).toBe('Next cue')
    config.caption = ' '
    await nextTick()
    expect(document.querySelector('.caption')).toBeNull()
    app.unmount()
  })
})
