import { ref, shallowRef, watch } from 'vue'

import { type ClipWaveform, fetchClipWaveform } from '@/utils/clipTeachingApi'
import type { ClipSpan } from '@/utils/clipTeachingTimeline'

/** The decoded envelope belongs to the source, not the current edit or playback position. */
export function useClipWaveform(source: { lessonId?: string; sourceVersion?: number }) {
  const wave = shallowRef<ClipWaveform>()
  const status = ref<'loading' | 'failed' | 'idle'>('idle')
  const attempt = ref(0)
  watch(
    [() => source.lessonId, () => source.sourceVersion, attempt],
    async ([id, version], _, cleanup) => {
      wave.value = undefined
      status.value = 'idle'
      if (!id || version == null) return
      const controller = new AbortController()
      const { signal } = controller
      cleanup(() => controller.abort())
      status.value = 'loading'
      try {
        await fetchClipWaveform(id, version, signal, (update) => {
          if (!signal.aborted) wave.value = update
        })
        if (!signal.aborted) status.value = 'idle'
      } catch {
        if (signal.aborted) return
        controller.abort()
        wave.value = undefined
        status.value = 'failed'
      }
    },
    { immediate: true }
  )
  return { wave, status, retry: () => attempt.value++ }
}

/** Pool source peaks into screen columns. Leave undecoded audio blank, not silent. */
export function waveformPath({ stepMs, peaks }: ClipWaveform, span: ClipSpan, pixels: number) {
  const length = span.end - span.start
  const width = Math.max(1, Math.ceil(pixels))
  const msPerPixel = length / width
  const bars: string[] = []
  for (let x = 0; x < width; x++) {
    const first = Math.floor((span.start + x * msPerPixel) / stepMs)
    if (first >= peaks.length) break
    const end = Math.min(span.end, span.start + (x + 1) * msPerPixel)
    const limit = Math.min(peaks.length, Math.ceil(end / stepMs))
    let peak = 0
    for (let i = first; i < limit; i++) peak = Math.max(peak, peaks[i])
    // A thin center line distinguishes true silence from missing data.
    const height = Math.max(6, peak)
    bars.push(`M${x + 0.5} -${height}V${height}`)
  }
  return { viewBox: `0 -255 ${width} 510`, d: bars.join('') }
}
