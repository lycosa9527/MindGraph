/**
 * PCM kept while one 记录面聊 recording is open, then wrapped as WAV on stop.
 * The original transcript is saved separately. This is the microphone audio.
 */
import { VOICE_NOTES_TARGET_SAMPLE_RATE, pcm16ChunksToWav } from '@/utils/voiceNotesAudio'

const MAX_SAMPLES = VOICE_NOTES_TARGET_SAMPLE_RATE * 60 * 60

let active = false
let chunks: Int16Array[] = []
let samples = 0

export function beginFaceChatAudioCapture(): void {
  active = true
  chunks = []
  samples = 0
}

export function faceChatAudioCaptureActive(): boolean {
  return active
}

export function noteFaceChatPcm(pcm: Int16Array): void {
  if (!active || pcm.length === 0) return
  if (samples + pcm.length > MAX_SAMPLES) {
    active = false
    return
  }
  chunks.push(pcm)
  samples += pcm.length
}

export function peekFaceChatAudioWav(): Blob | null {
  if (!chunks.length) return null
  return pcm16ChunksToWav(chunks, VOICE_NOTES_TARGET_SAMPLE_RATE)
}

export function takeFaceChatAudioWav(): Blob | null {
  active = false
  const kept = chunks
  chunks = []
  samples = 0
  if (!kept.length) return null
  return pcm16ChunksToWav(kept, VOICE_NOTES_TARGET_SAMPLE_RATE)
}
