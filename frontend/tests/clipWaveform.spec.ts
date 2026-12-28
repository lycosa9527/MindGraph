import { describe, expect, it, vi } from 'vitest'

import { waveformPath } from '@/components/clipTeaching/useClipWaveform'
import { apiRequest } from '@/utils/apiClient'
import { fetchClipWaveform } from '@/utils/clipTeachingApi'

vi.mock('@/utils/apiClient', () => ({ apiRequest: vi.fn() }))

describe('audio peaks', () => {
  it('appends streamed bytes without stretching partial results', async () => {
    const signal = new AbortController().signal
    const update = vi.fn()
    const part = '{"step_ms":16,"peaks":"AP8=","complete":false}\n'
    const end = '{"step_ms":16,"peaks":"QA==","complete":true}\n'
    vi.mocked(apiRequest)
      .mockResolvedValueOnce(new Response(part + end))
      .mockResolvedValueOnce(new Response(part))
      .mockResolvedValueOnce(new Response(part + '{"error":"waveform_failed"}\n'))
    await fetchClipWaveform('lesson', 4, signal, update)
    expect(apiRequest).toHaveBeenCalledWith('/api/clip-teaching/lesson/waveform?source_version=4', {
      signal,
    })
    expect(update).toHaveBeenNthCalledWith(1, { stepMs: 16, peaks: new Uint8Array([0, 255]) })
    expect(update).toHaveBeenLastCalledWith({ stepMs: 16, peaks: new Uint8Array([0, 255, 64]) })
    await expect(fetchClipWaveform('lesson', 4, signal, update)).rejects.toThrow('waveform_failed')
    await expect(fetchClipWaveform('lesson', 4, signal, update)).rejects.toThrow('waveform_failed')
  })

  it('pools peaks inside trim bounds and distinguishes silence from the unloaded tail', () => {
    const audio = { stepMs: 16, peaks: new Uint8Array([255, 20, 100, 0, 0, 200]) }
    const span = { id: 'a', title: 'A', offset: 10000, start: 16, end: 80 }
    expect(waveformPath(audio, span, 2).d).toBe('M0.5 -100V100M1.5 -6V6')
    expect(waveformPath(audio, { ...span, start: 80, end: 144 }, 4)).toEqual({
      viewBox: '0 -255 4 510',
      d: 'M0.5 -200V200',
    })
    expect(waveformPath(audio, { ...span, start: 96, end: 97 }, 0.01).d).toBe('')
  })
})
