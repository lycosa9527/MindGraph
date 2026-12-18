import { effectScope, nextTick, ref } from 'vue'

import { describe, expect, it, vi } from 'vitest'

import { projectAnalysis, useClipAnalysis } from '@/components/clipTeaching/useClipAnalysis'
import type { ClipAnalysis, ClipLessonDetail } from '@/utils/clipTeachingApi'
import { clipSequence } from '@/utils/clipTeachingTimeline'

const api = vi.hoisted(() => ({ fetchClipAnalysis: vi.fn(), startClipAnalysis: vi.fn() }))
vi.mock('@/utils/clipTeachingApi', () => api)

const data: ClipAnalysis = {
  source_version: 1,
  revision: 1,
  editing_finished: true,
  timebase: 'sequence',
  status: 'ready',
  cues: [
    { start_ms: 100, end_ms: 500, text: 'Question' },
    { start_ms: 850, end_ms: 1250, text: 'Answer' },
  ],
  activities: [
    { start_ms: 100, title: 'Opening', summary: 'Pose the problem' },
    { start_ms: 850, title: 'Discussion', summary: 'Share answers' },
  ],
}
const spans = clipSequence(
  [
    { id: 'a', title: 'A', start_ms: 900, end_ms: 1000 },
    { id: 'b', title: 'B', start_ms: 1000, end_ms: 1200 },
    { id: 'c', title: 'C', start_ms: 0, end_ms: 850 },
    { id: 'd', title: 'D', start_ms: 200, end_ms: 400 },
  ],
  1500
)

describe('clip teaching analysis', () => {
  it('does not re-project edited audio cues or chapter starts onto repeated source ranges', () => {
    const { cues, activities } = projectAnalysis(data, spans)
    expect(cues.map(({ start_ms, end_ms }) => [start_ms, end_ms])).toEqual([
      [100, 500],
      [850, 1250],
    ])
    expect(activities.map(({ start_ms, end_ms }) => [start_ms, end_ms])).toEqual([
      [100, 850],
      [850, 1350],
    ])
  })
  it('hides stale results when a different cut was saved against the same recording', async () => {
    const scope = effectScope()
    const lesson = ref({
      id: 'cut',
      source_version: 1,
      revision: 2,
      editing_finished: true,
      has_video: true,
    } as ClipLessonDetail)
    api.fetchClipAnalysis.mockResolvedValueOnce(data)
    try {
      const model = scope.run(() => useClipAnalysis(lesson, ref(spans)))
      await vi.waitFor(() => expect(model?.status.value).toBe('stale'))
      expect(model?.timeline.value).toEqual({ cues: [], activities: [] })
    } finally {
      scope.stop()
      vi.clearAllMocks()
    }
  })

  it('resumes processing by reading status only and rejects a late response for a replaced source', async () => {
    vi.useFakeTimers()
    const scope = effectScope()
    const lesson = ref({
      id: 'a',
      source_version: 1,
      revision: 1,
      editing_finished: true,
      has_video: true,
    } as ClipLessonDetail)
    let resolvePrevious: ((result: ClipAnalysis) => void) | undefined
    const later = new Promise<ClipAnalysis>((resolve) => {
      resolvePrevious = resolve
    })
    api.fetchClipAnalysis
      .mockResolvedValueOnce({ ...data, status: 'processing', activities: [] })
      .mockReturnValueOnce(later)
      .mockResolvedValueOnce({
        ...data,
        source_version: 2,
        status: 'idle',
        cues: [],
        activities: [],
      })
    try {
      const model = scope.run(() => useClipAnalysis(lesson, ref(spans)))
      await vi.advanceTimersByTimeAsync(5000)
      expect(model?.timeline.value.cues).toHaveLength(2)
      expect(api.fetchClipAnalysis).toHaveBeenCalledTimes(2)
      const previous = api.fetchClipAnalysis.mock.calls[1][1] as AbortSignal
      lesson.value.source_version = 2
      await nextTick()
      expect(previous.aborted).toBe(true)
      resolvePrevious?.(data)
      await vi.advanceTimersByTimeAsync(5000)
      expect(model?.status.value).toBe('idle')
      expect(model?.timeline.value.cues).toEqual([])
      expect(api.startClipAnalysis).not.toHaveBeenCalled()
    } finally {
      scope.stop()
      vi.useRealTimers()
    }
  })
})
