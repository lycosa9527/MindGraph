/**
 * Voice-notes PCM helpers — Float32 → 16 kHz PCM16 base64 for Fun-ASR.
 */

export const VOICE_NOTES_TARGET_SAMPLE_RATE = 16000
export const VOICE_NOTES_SPEECH_RMS_THRESHOLD = 0.012

export function arrayBufferToBase64(buffer: ArrayBufferLike): string {
  let binary = ''
  const bytes = new Uint8Array(buffer)
  for (let i = 0; i < bytes.byteLength; i++) {
    binary += String.fromCharCode(bytes[i] as number)
  }
  return window.btoa(binary)
}

export function float32Rms(input: Float32Array): number {
  if (input.length === 0) return 0
  let sum = 0
  for (let i = 0; i < input.length; i++) {
    const sample = input[i] as number
    sum += sample * sample
  }
  return Math.sqrt(sum / input.length)
}

export function float32ToPcm16(input: Float32Array, inputRate: number): Int16Array {
  if (inputRate === VOICE_NOTES_TARGET_SAMPLE_RATE) {
    const pcm = new Int16Array(input.length)
    for (let i = 0; i < input.length; i++) {
      const sample = Math.max(-1, Math.min(1, input[i] as number))
      pcm[i] = sample < 0 ? sample * 0x8000 : sample * 0x7fff
    }
    return pcm
  }

  const ratio = inputRate / VOICE_NOTES_TARGET_SAMPLE_RATE
  const outLen = Math.floor(input.length / ratio)
  const pcm = new Int16Array(outLen)
  for (let i = 0; i < outLen; i++) {
    const start = Math.floor(i * ratio)
    const end = Math.min(Math.floor((i + 1) * ratio), input.length)
    let sum = 0
    for (let j = start; j < end; j++) {
      sum += input[j] as number
    }
    const avg = sum / Math.max(1, end - start)
    const sample = Math.max(-1, Math.min(1, avg))
    pcm[i] = sample < 0 ? sample * 0x8000 : sample * 0x7fff
  }
  return pcm
}

export function float32ToPcm16Base64(input: Float32Array, inputRate: number): string {
  return arrayBufferToBase64(float32ToPcm16(input, inputRate).buffer)
}

function writeAscii(view: DataView, offset: number, text: string): void {
  for (let index = 0; index < text.length; index += 1) {
    view.setUint8(offset + index, text.charCodeAt(index))
  }
}

/** 16 kHz mono PCM16 wrapped as a WAV the seminar can store. */
export function pcm16ChunksToWav(chunks: Int16Array[], sampleRate: number): Blob {
  let samples = 0
  for (const chunk of chunks) samples += chunk.length
  const dataBytes = samples * 2
  const buffer = new ArrayBuffer(44 + dataBytes)
  const view = new DataView(buffer)
  writeAscii(view, 0, 'RIFF')
  view.setUint32(4, 36 + dataBytes, true)
  writeAscii(view, 8, 'WAVE')
  writeAscii(view, 12, 'fmt ')
  view.setUint32(16, 16, true)
  view.setUint16(20, 1, true)
  view.setUint16(22, 1, true)
  view.setUint32(24, sampleRate, true)
  view.setUint32(28, sampleRate * 2, true)
  view.setUint16(32, 2, true)
  view.setUint16(34, 16, true)
  writeAscii(view, 36, 'data')
  view.setUint32(40, dataBytes, true)
  const pcm = new Int16Array(buffer, 44)
  let offset = 0
  for (const chunk of chunks) {
    pcm.set(chunk, offset)
    offset += chunk.length
  }
  return new Blob([buffer], { type: 'audio/wav' })
}
