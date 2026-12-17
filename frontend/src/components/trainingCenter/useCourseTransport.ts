import { ref } from 'vue'

import { useEventListener, useTimeout } from '@vueuse/core'

/** Controls the existing media element. Seeking stays with the lesson's watch clock. */
export function useCourseTransport(
  video: HTMLVideoElement,
  stage: HTMLElement,
  toggleCaptions: () => void
) {
  const playing = ref(!video.paused)
  const waiting = ref(false)
  const volume = ref(video.volume)
  const muted = ref(video.muted || video.volume === 0)
  const failure = ref('')
  const { start: reveal, ready: idle } = useTimeout(2500, { controls: true })
  const isFullscreen = ref(document.fullscreenElement === stage)
  const native = video as HTMLVideoElement & { webkitEnterFullscreen?: () => void }
  const stageFullscreen =
    typeof stage.requestFullscreen === 'function' && document.fullscreenEnabled !== false
  const canExpand = stageFullscreen || !!native.webkitEnterFullscreen
  let revealOnly = false

  async function togglePlayback() {
    failure.value = ''
    if (!video.paused) {
      video.pause()
      return
    }
    try {
      await video.play()
    } catch (error) {
      if (error instanceof DOMException && error.name === 'AbortError') return
      failure.value = 'trainingCenter.playFailed'
    }
  }

  async function toggleFullscreen() {
    failure.value = ''
    try {
      // Fullscreen the stage, so the same controls and text track remain available.
      if (document.fullscreenElement === stage) await document.exitFullscreen()
      else if (stageFullscreen) await stage.requestFullscreen()
      else native.webkitEnterFullscreen?.()
    } catch {
      failure.value = 'notification.fullscreenFailed'
    }
    reveal()
  }

  function toggleMute() {
    if (video.volume === 0) {
      video.volume = 1
      video.muted = false
    } else video.muted = !video.muted
  }

  function setVolume(level: number) {
    video.volume = Math.min(1, Math.max(0, level))
    video.muted = video.volume === 0
  }

  useEventListener(document, 'fullscreenchange', () => {
    isFullscreen.value = document.fullscreenElement === stage
    reveal()
  })
  useEventListener(video, 'volumechange', () => {
    volume.value = video.volume
    muted.value = video.muted || video.volume === 0
  })
  useEventListener(video, ['play', 'playing', 'pause', 'ended', 'waiting'], ({ type }) => {
    waiting.value = type === 'waiting' && !video.paused
    if (type !== 'waiting') playing.value = type === 'play' || type === 'playing'
    reveal()
  })
  useEventListener(video, 'pointerdown', (event) => {
    revealOnly = event.pointerType === 'touch' && playing.value && idle.value
    reveal()
  })
  useEventListener(video, ['pointermove', 'focus'], () => reveal())
  useEventListener(video, 'click', () => {
    if (!revealOnly) void togglePlayback()
    revealOnly = false
  })
  useEventListener(video, 'dblclick', toggleFullscreen)
  useEventListener(video, 'keydown', (event) => {
    reveal()
    if (event.altKey || event.ctrlKey || event.metaKey || !event.key) return
    switch (event.key.toLowerCase()) {
      case ' ':
      case 'enter':
      case 'k':
        if (!event.repeat) void togglePlayback()
        break
      case 'm':
        if (!event.repeat) toggleMute()
        break
      case 'f':
        if (!event.repeat) void toggleFullscreen()
        break
      case 'c':
        if (!event.repeat) toggleCaptions()
        break
      case 'arrowup':
      case 'arrowdown':
        setVolume(video.volume + (event.key === 'ArrowUp' ? 0.05 : -0.05))
        break
      default:
        return
    }
    event.preventDefault()
    event.stopPropagation()
  })

  return {
    playing,
    waiting,
    volume,
    muted,
    failure,
    idle,
    reveal,
    isFullscreen,
    canExpand,
    togglePlayback,
    toggleFullscreen,
    toggleMute,
    setVolume,
  }
}
