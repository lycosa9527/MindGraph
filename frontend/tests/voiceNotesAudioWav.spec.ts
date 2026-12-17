import { describe, expect, it } from 'vitest'

import { VOICE_NOTES_TARGET_SAMPLE_RATE, pcm16ChunksToWav } from '@/utils/voiceNotesAudio'

describe('face-chat wav', () => {
  it('wraps pcm16 as a mono 16 kHz wav', async () => {
    const wav = pcm16ChunksToWav([new Int16Array([1, -1])], VOICE_NOTES_TARGET_SAMPLE_RATE)
    const bytes = new Uint8Array(await wav.arrayBuffer())
    expect(String.fromCharCode(...bytes.slice(0, 4))).toBe('RIFF')
    expect(String.fromCharCode(...bytes.slice(8, 12))).toBe('WAVE')
    expect(bytes.length).toBe(48)
    expect(wav.type).toBe('audio/wav')
  })
})
