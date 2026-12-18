import { type Ref, computed, shallowRef, watch } from 'vue'

import {
  type ClipAnalysis,
  type ClipLessonDetail,
  fetchClipAnalysis,
  startClipAnalysis,
} from '@/utils/clipTeachingApi'
import { type ClipSpan, sequenceLength } from '@/utils/clipTeachingTimeline'
import type { LessonCue } from '@/utils/trainingCenterStudy'

export type AnalysisStatus = ClipAnalysis['status'] | 'loading' | 'unavailable' | 'stale'
export interface Activity extends LessonCue {
  summary: string
}

export function projectAnalysis(data: ClipAnalysis | undefined, spans: ClipSpan[]) {
  const cues: LessonCue[] = []
  const activities: Activity[] = []
  if (!data) return { cues, activities }
  // ASR hears the final cut. A repeated range has its own timestamps already.
  const end = sequenceLength(spans)
  for (const cue of data.cues) {
    if (cue.start_ms >= end) break
    cues.push({
      id: cues.length,
      start_ms: cue.start_ms,
      end_ms: Math.min(cue.end_ms, end),
      text: cue.text,
    })
  }
  for (const [i, activity] of data.activities.entries()) {
    if (activity.start_ms >= end) break
    const until = data.activities[i + 1]?.start_ms ?? end
    activities.push({
      id: activities.length,
      start_ms: activity.start_ms,
      end_ms: Math.min(until, end),
      text: activity.title,
      summary: activity.summary,
    })
  }
  return { cues, activities }
}

export function useClipAnalysis(lesson: Ref<ClipLessonDetail | undefined>, spans: Ref<ClipSpan[]>) {
  const data = shallowRef<ClipAnalysis>()
  const status = shallowRef<AnalysisStatus>('loading')
  const timeline = computed(() => projectAnalysis(data.value, spans.value))
  const statusKey = computed(() => {
    if (status.value === 'loading') return 'clipTeaching.loading'
    if (status.value === 'stale') return 'clipTeaching.editor.stale'
    if (status.value === 'failed' && data.value?.cues.length) return 'clipTeaching.analysis.partial'
    if (status.value === 'processing' && data.value?.stage) {
      if (data.value.stage === 'extracting') return 'clipTeaching.editor.extracting'
      return `clipTeaching.tools.${data.value.stage}`
    }
    return `clipTeaching.analysis.${status.value}`
  })
  let request: (generate: boolean) => Promise<void> = async () => {}

  watch(
    [
      () => lesson.value?.id,
      () => lesson.value?.source_version,
      () => lesson.value?.revision,
      () => lesson.value?.editing_finished && lesson.value.has_video,
    ],
    ([id, version, revision, available], _, cleanup) => {
      data.value = undefined
      status.value = 'loading'
      if (!id || version == null || revision == null || !available) return
      const controller = new AbortController()
      const { signal } = controller
      let timer: ReturnType<typeof setTimeout>
      let pending = false
      cleanup(() => {
        controller.abort()
        clearTimeout(timer)
      })
      request = async (generate) => {
        if (pending || signal.aborted) return
        clearTimeout(timer)
        pending = true
        if (generate) status.value = 'processing'
        else if (!data.value) status.value = 'loading'
        try {
          const result = generate
            ? await startClipAnalysis(id, version, revision, signal)
            : await fetchClipAnalysis(id, signal)
          if (signal.aborted) return
          if (
            result.source_version !== version ||
            result.revision !== revision ||
            result.timebase !== 'sequence' ||
            !result.editing_finished
          ) {
            status.value = 'stale'
            data.value = undefined
            return
          }
          data.value = result
          status.value = result.status
          if (result.status === 'processing') timer = setTimeout(() => request(false), 5000)
        } catch (error) {
          if (!signal.aborted)
            status.value =
              error instanceof Error &&
              ['revision_conflict', 'source_changed'].includes(error.message)
                ? 'stale'
                : 'unavailable'
        } finally {
          pending = false
        }
      }
      void request(false)
    },
    { immediate: true }
  )

  function run() {
    if (status.value === 'unavailable') return request(false)
    if (status.value === 'idle' || status.value === 'failed') return request(true)
  }
  return { status, statusKey, timeline, run }
}
