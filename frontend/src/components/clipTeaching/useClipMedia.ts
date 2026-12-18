import { nextTick, onBeforeUnmount, ref, shallowRef, useId, watch } from 'vue'

import type TCPlayer from 'tcplayer.js'

import { useLanguage } from '@/composables/core/useLanguage'
import { playClipLesson } from '@/utils/clipTeachingApi'

interface MediaEvents {
  metadata: (durationMs: number) => void
  tick: () => void
  ended: () => void
  playing: (value: boolean) => void
  reset: () => void
}

/** Own the media element for the lifetime of the source, not of the selected slice. */
export function useClipMedia(
  source: { lessonId: string; sourceVersion: number; monitor?: boolean },
  events: MediaEvents
) {
  const { isZh } = useLanguage()
  const host = ref<HTMLElement>()
  const playerId = `mg-clip-${useId().replace(/:/g, '')}`
  const failed = ref(false)
  const waiting = ref(false)
  const seeking = ref(false)
  const buffered = shallowRef<[number, number][]>([])
  const intrinsic = ref({ width: 0, height: 0 })
  let generation = 0
  let player: ReturnType<typeof TCPlayer> | null = null
  let native: HTMLVideoElement | null = null
  let listeners: AbortController | null = null

  function video() {
    return host.value?.querySelector('video') ?? native
  }

  // MSE can append or evict ranges without a native progress event. Sample on
  // timeupdate as well, but only invalidate the slice projection when it changes.
  function readBuffer() {
    const ranges = player?.buffered?.() ?? video()?.buffered
    const next: [number, number][] = []
    if (ranges) {
      for (let i = 0; i < ranges.length; i++) {
        const start = Math.round(ranges.start(i) * 1000)
        const end = Math.round(ranges.end(i) * 1000)
        if (end > start) next.push([start, end])
      }
    }
    const previous = buffered.value
    if (
      next.length !== previous.length ||
      next.some(([start, end], i) => start !== previous[i][0] || end !== previous[i][1])
    ) {
      buffered.value = next
    }
  }

  function playable() {
    waiting.value = false
    readBuffer()
  }

  function stalled() {
    // A network stall may not interrupt playback if enough frames remain.
    if ((video()?.readyState ?? 0) < HTMLMediaElement.HAVE_FUTURE_DATA) waiting.value = true
  }

  function stopped() {
    waiting.value = false
    events.playing(false)
  }

  function measure() {
    const element = video()
    if (element?.videoWidth && element.videoHeight) {
      intrinsic.value = { width: element.videoWidth, height: element.videoHeight }
    }
  }

  function destroy() {
    listeners?.abort()
    player?.dispose()
    player = null
    if (native) {
      native.pause()
      native.removeAttribute('src')
      native.load()
      native = null
    }
    host.value?.replaceChildren()
    waiting.value = false
    seeking.value = false
    buffered.value = []
    intrinsic.value = { width: 0, height: 0 }
  }

  function pause() {
    if (player) player.pause()
    else native?.pause()
    stopped()
  }

  async function play() {
    const gen = generation
    try {
      if (player) await player.play()
      else await native?.play()
    } catch (error) {
      if (gen !== generation || (error instanceof DOMException && error.name === 'AbortError'))
        return
      stopped()
      if (!(error instanceof DOMException && error.name === 'NotAllowedError')) failed.value = true
    }
  }

  function position() {
    return Math.round((player?.currentTime() ?? native?.currentTime ?? 0) * 1000)
  }

  function seek(ms: number) {
    if (player) player.currentTime(ms / 1000)
    else if (native) native.currentTime = ms / 1000
  }

  function metadata() {
    measure()
    readBuffer()
    const duration = player?.duration() ?? native?.duration ?? 0
    if (duration > 0 && Number.isFinite(duration)) events.metadata(Math.round(duration * 1000))
  }

  async function load() {
    const gen = ++generation
    destroy()
    events.reset()
    failed.value = false
    await nextTick()
    if (gen !== generation || !host.value) return
    try {
      const ticket = await playClipLesson(source.lessonId, source.sourceVersion)
      if (gen !== generation) return
      const element = document.createElement('video')
      element.id = playerId
      element.playsInline = true
      element.preload = source.monitor ? 'metadata' : 'auto'
      host.value.append(element)
      listeners = new AbortController()
      const { signal } = listeners
      if (ticket.mode === 'local') {
        native = element
        element.src = ticket.url
      } else {
        const [loaded] = await Promise.all([
          import('tcplayer.js'),
          import('tcplayer.js/dist/tcplayer.min.css'),
        ])
        if (gen !== generation) return
        player = loaded.default(playerId, {
          fileID: ticket.fileId,
          appID: ticket.appId,
          psign: ticket.psign,
          licenseUrl: ticket.licenseUrl,
          licenseKey: ticket.licenseKey,
          language: isZh.value ? 'zh-CN' : 'en',
          controls: false,
          autoplay: false,
          preload: source.monitor ? 'meta' : 'auto',
          // Match CoursePlayer's forward and back buffer for HLS renditions.
          hlsConfig: {
            maxBufferLength: 120,
            maxMaxBufferLength: 120,
            backBufferLength: 30,
            startFragPrefetch: false,
          },
          width: '100%',
          height: '100%',
        })
      }
      const handlers: Record<string, () => void> = {
        loadedmetadata: metadata,
        durationchange: metadata,
        loadeddata: () => {
          measure()
          readBuffer()
        },
        progress: readBuffer,
        canplay: playable,
        canplaythrough: playable,
        waiting: () => {
          waiting.value = true
        },
        stalled,
        timeupdate: () => {
          readBuffer()
          if ((video()?.readyState ?? 0) >= HTMLMediaElement.HAVE_FUTURE_DATA) waiting.value = false
          events.tick()
        },
        seeking: () => {
          seeking.value = true
        },
        seeked: () => {
          seeking.value = false
          playable()
          events.tick()
        },
        play: () => events.playing(true),
        playing: () => {
          playable()
          events.playing(true)
        },
        pause: stopped,
        ended: () => {
          waiting.value = false
          events.ended()
        },
        error: () => {
          failed.value = true
          stopped()
        },
      }
      for (const [name, handler] of Object.entries(handlers)) {
        if (player)
          player.on(name, () => {
            if (gen === generation) handler()
          })
        else element.addEventListener(name, handler, { signal })
      }
      video()?.addEventListener('resize', measure, { signal })
      if (player) video()?.addEventListener('stalled', stalled, { signal })
      if (video()?.readyState) metadata()
    } catch {
      if (gen === generation) failed.value = true
    }
  }

  watch([() => source.lessonId, () => source.sourceVersion], load, { immediate: true })
  onBeforeUnmount(() => {
    generation++
    destroy()
  })
  return {
    host,
    intrinsic,
    failed,
    waiting,
    seeking,
    buffered,
    load,
    seek,
    position,
    pause,
    play,
    video,
  }
}
