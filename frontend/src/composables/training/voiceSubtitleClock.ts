/**
 * Slide voiceover and the glasses line each keep their own caption clock.
 * A glasses run is keyed `${courseId}:${index}`. A slide run is keyed `slide:${stepId}:${index}`.
 */
import { ref } from 'vue'

export type VoiceChannel = 'slide' | 'glasses'

export interface VoiceSubtitleRun {
  key: string
  startedAt: number
}

const channels = {
  slide: ref<VoiceSubtitleRun | null>(null),
  glasses: ref<VoiceSubtitleRun | null>(null),
}

/** Captions for the line the glasses are speaking. */
export const voiceSubtitleRun = channels.glasses

/** Captions for the slide voiceover playing on this computer. */
export const slideVoiceSubtitleRun = channels.slide

const METADATA_TIMEOUT_MS = 4000
const durations = new Map<string, number | null>()

export function voiceSubtitleKey(courseId: string | null | undefined, index: number): string {
  return `${(courseId || '').trim()}:${index}`
}

export function slideVoiceKey(stepId: string | null | undefined, index: number): string {
  return `slide:${(stepId || '').trim()}:${index}`
}

/** Two surfaces announcing the same slide together count as one start. */
const RESTART_GUARD_MS = 1000

export function startVoiceSubtitle(key: string, channel: VoiceChannel = 'glasses'): void {
  const now = performance.now()
  const holder = channels[channel]
  const run = holder.value
  if (run?.key === key && now - run.startedAt < RESTART_GUARD_MS) return
  holder.value = { key, startedAt: now }
}

export function stopVoiceSubtitle(key?: string, channel: VoiceChannel = 'glasses'): void {
  const holder = channels[channel]
  if (key && holder.value?.key !== key) return
  holder.value = null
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
