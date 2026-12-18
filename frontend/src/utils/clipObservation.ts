import type { ClipComment, ClipLessonDetail } from '@/utils/clipTeachingApi'
import { formatClock, playbackBounds } from '@/utils/clipTeachingTimeline'

export const teachingTags = [
  'question',
  'wait',
  'response',
  'feedback',
  'followUp',
  'reasoning',
  'peer',
  'gesture',
] as const

export interface TimedObservation {
  note: ClipComment
  ms: number
  endMs: number | null
}

export function observationStamp(ms: number): string {
  const fraction = Math.round(ms) % 1000
  return formatClock(Math.round(ms)) + (fraction ? `.${String(fraction).padStart(3, '0')}` : '')
}

/** Slice IDs identify occurrences, even when the same footage appears twice. */
export function isPlayableObservation(
  comment: ClipComment,
  lesson: ClipLessonDetail,
  duration: number
): boolean {
  const { slice_id, source_version, start_ms, end_ms } = comment
  if (
    !lesson.has_video ||
    source_version !== lesson.source_version ||
    !slice_id ||
    start_ms == null
  ) {
    return false
  }
  const slice = lesson.slices.find((item) => item.id === slice_id)
  if (!slice || !Number.isSafeInteger(start_ms) || start_ms < slice.start_ms) return false
  const { endMs: limit } = playbackBounds(
    slice.start_ms,
    slice.end_ms,
    duration || lesson.duration_ms || 0
  )
  return (
    start_ms < limit &&
    (end_ms == null || (Number.isSafeInteger(end_ms) && end_ms > start_ms && end_ms <= limit))
  )
}
