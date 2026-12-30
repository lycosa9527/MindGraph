/**
 * Face-chat studio playback, waveform, and split-pane drag.
 */
import { type Ref, computed, onBeforeUnmount, ref, watch } from 'vue'

import { useNotifications } from '@/composables/core/useNotifications'
import type { VoiceNotesTurn } from '@/utils/voiceNotesTranscript'

const SPLIT_KEY = 'mg_face_studio_split'

function readSplitRatio(): number {
  try {
    const raw = Number(localStorage.getItem(SPLIT_KEY))
    if (Number.isFinite(raw) && raw >= 0.28 && raw <= 0.72) return raw
  } catch {
    /* Keep the default split. */
  }
  return 0.54
}

function formatClock(ms: number): string {
  const total = Math.max(0, Math.floor(ms / 1000))
  const minutes = Math.floor(total / 60)
  const seconds = total % 60
  return `${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}`
}

export function useFaceChatStudioPlayback(input: {
  playbackWav: Ref<Blob | null>
  elapsedMs: Ref<number>
}): {
  audioRef: Ref<HTMLAudioElement | null>
  objectUrl: Ref<string>
  playing: Ref<boolean>
  currentMs: Ref<number>
  durationMs: Ref<number>
  rate: Ref<number>
  playerCollapsed: Ref<boolean>
  bodyEl: Ref<HTMLElement | null>
  splitRatio: Ref<number>
  splitting: Ref<boolean>
  splitStyle: Ref<{ '--studio-left': string }>
  durationLabel: Ref<string>
  currentLabel: Ref<string>
  waveBars: number[]
  playedRatio: Ref<number>
  togglePlay: () => void
  cycleRate: () => void
  seekTurn: (turn: VoiceNotesTurn) => void
  onLoaded: () => void
  onTime: () => void
  onSplitPointerDown: (event: PointerEvent) => void
  collapsePlayerFromScroll: (scrollTop: number) => void
} {
  const notify = useNotifications()
  const playing = ref(false)
  const currentMs = ref(0)
  const durationMs = ref(input.elapsedMs.value)
  const rate = ref(1)
  const audioRef = ref<HTMLAudioElement | null>(null)
  const objectUrl = ref('')
  const playerCollapsed = ref(false)
  const bodyEl = ref<HTMLElement | null>(null)
  const splitRatio = ref(readSplitRatio())
  const splitting = ref(false)
  let stopSplit: (() => void) | null = null

  function bindAudio(): void {
    if (objectUrl.value) URL.revokeObjectURL(objectUrl.value)
    objectUrl.value = input.playbackWav.value ? URL.createObjectURL(input.playbackWav.value) : ''
    playing.value = false
    currentMs.value = 0
  }

  watch(input.playbackWav, bindAudio, { immediate: true })

  function onLoaded(): void {
    const audio = audioRef.value
    if (!audio || !Number.isFinite(audio.duration)) return
    durationMs.value = Math.round(audio.duration * 1000)
  }

  function onTime(): void {
    const audio = audioRef.value
    if (!audio) return
    currentMs.value = Math.round(audio.currentTime * 1000)
  }

  function togglePlay(): void {
    const audio = audioRef.value
    if (!audio || !objectUrl.value) {
      notify.warningKey('mindmate.faceChat.noAudio')
      return
    }
    if (audio.paused) {
      audio.playbackRate = rate.value
      void audio.play()
      playing.value = true
      return
    }
    audio.pause()
    playing.value = false
  }

  function cycleRate(): void {
    const next = rate.value === 1 ? 1.5 : rate.value === 1.5 ? 2 : 1
    rate.value = next
    if (audioRef.value) audioRef.value.playbackRate = next
  }

  function seekTurn(turn: VoiceNotesTurn): void {
    const audio = audioRef.value
    currentMs.value = turn.startTime
    if (!audio || !objectUrl.value) return
    audio.currentTime = turn.startTime / 1000
  }

  function collapsePlayerFromScroll(scrollTop: number): void {
    if (scrollTop > 12) playerCollapsed.value = true
    else if (scrollTop <= 1) playerCollapsed.value = false
  }

  function onSplitPointerDown(event: PointerEvent): void {
    const body = bodyEl.value
    if (!body) return
    event.preventDefault()
    stopSplit?.()
    splitting.value = true
    const move = (next: PointerEvent) => {
      const rect = body.getBoundingClientRect()
      if (rect.width <= 0) return
      const ratio = (next.clientX - rect.left) / rect.width
      splitRatio.value = Math.min(0.72, Math.max(0.28, ratio))
    }
    const stop = () => {
      splitting.value = false
      window.removeEventListener('pointermove', move)
      window.removeEventListener('pointerup', stop)
      stopSplit = null
      try {
        localStorage.setItem(SPLIT_KEY, String(splitRatio.value))
      } catch {
        /* Ignore storage failures. */
      }
    }
    stopSplit = stop
    window.addEventListener('pointermove', move)
    window.addEventListener('pointerup', stop)
    move(event)
  }

  onBeforeUnmount(() => {
    stopSplit?.()
    audioRef.value?.pause()
    if (objectUrl.value) URL.revokeObjectURL(objectUrl.value)
  })

  const splitStyle = computed(() => ({
    '--studio-left': `${splitRatio.value * 100}%`,
  }))
  const durationLabel = computed(() => formatClock(durationMs.value || input.elapsedMs.value))
  const currentLabel = computed(() => formatClock(currentMs.value))
  const waveBars = Array.from({ length: 56 }, (_, index) => 18 + ((index * 17) % 62))
  const playedRatio = computed(() => {
    const total = durationMs.value || input.elapsedMs.value
    if (!total) return 0
    return Math.min(1, currentMs.value / total)
  })

  return {
    audioRef,
    objectUrl,
    playing,
    currentMs,
    durationMs,
    rate,
    playerCollapsed,
    bodyEl,
    splitRatio,
    splitting,
    splitStyle,
    durationLabel,
    currentLabel,
    waveBars,
    playedRatio,
    togglePlay,
    cycleRate,
    seekTurn,
    onLoaded,
    onTime,
    onSplitPointerDown,
    collapsePlayerFromScroll,
  }
}
