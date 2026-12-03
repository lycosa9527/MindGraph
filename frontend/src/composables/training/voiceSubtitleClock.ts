/**
 * When the glasses start speaking a slide, the screen starts that slide's subtitles.
 * Runs are keyed `${courseId}:${index}` so every surface showing the slide agrees.
 */
import { ref } from 'vue'

export interface VoiceSubtitleRun {
  key: string
  startedAt: number
}

export const voiceSubtitleRun = ref<VoiceSubtitleRun | null>(null)

const METADATA_TIMEOUT_MS = 4000
const durations = new Map<string, number | null>()

export function voiceSubtitleKey(courseId: string | null | undefined, index: number): string {
  return `${(courseId || '').trim()}:${index}`
}

/** Two surfaces announcing the same slide together count as one start. */
const RESTART_GUARD_MS = 1000

export function startVoiceSubtitle(key: string): void {
  const now = performance.now()
  const run = voiceSubtitleRun.value
  if (run?.key === key && now - run.startedAt < RESTART_GUARD_MS) return
  voiceSubtitleRun.value = { key, startedAt: now }
}

export function stopVoiceSubtitle(key?: string): void {
  if (key && voiceSubtitleRun.value?.key !== key) return
  voiceSubtitleRun.value = null
}

/** Length of a recording in seconds, or null when the browser cannot read it. */
export function voiceRecordingSeconds(url: string | null | undefined): Promise<number | null> {
  const src = (url || '').trim()
  if (!src || typeof Audio === 'undefined') return Promise.resolve(null)
  if (durations.has(src)) return Promise.resolve(durations.get(src) ?? null)
  return new Promise((resolve) => {
    const audio = new Audio()
    let settled = false
    const finish = (value: number | null): void => {
      if (settled) return
      settled = true
      window.clearTimeout(timer)
      durations.set(src, value)
      audio.removeAttribute('src')
      resolve(value)
    }
    const timer = window.setTimeout(() => finish(null), METADATA_TIMEOUT_MS)
    audio.preload = 'metadata'
    audio.addEventListener('loadedmetadata', () => {
      finish(Number.isFinite(audio.duration) && audio.duration > 0 ? audio.duration : null)
    })
    audio.addEventListener('error', () => finish(null))
    audio.src = src
  })
}
