import type { ClipSlice, SpeechScan } from '@/utils/clipTeachingApi'
import { type ClipSpan, sequenceLength } from '@/utils/clipTeachingTimeline'

/** Half-open interval on the program monitor, not the source recording. */
export interface CutRange {
  start: number
  end: number
}

export interface CutCandidate extends CutRange {
  review?: boolean
}

export interface ActivityRange extends CutRange {
  kind: 'voice' | 'mixed' | 'pause' | 'review' | 'quiet'
}

const breathingRoom = 750

/** Map the acoustic estimate onto every occurrence; gaps overlay the coarser activity strip. */
export function activityRanges(
  spans: ClipSpan[],
  scan: SpeechScan,
  cuts: CutCandidate[]
): ActivityRange[] {
  const ranges: ActivityRange[] = []
  const activity = scan.activity ?? []
  for (const span of spans) {
    let low = 0
    let high = activity.length
    while (low < high) {
      const mid = (low + high) >>> 1
      if (activity[mid].end_ms <= span.start) low = mid + 1
      else high = mid
    }
    for (let i = low; i < activity.length && activity[i].start_ms < span.end; i++) {
      const item = activity[i]
      const start = span.offset + Math.max(0, item.start_ms - span.start)
      const end = span.offset + Math.min(span.end, item.end_ms) - span.start
      const last = ranges[ranges.length - 1]
      if (last?.end === start && last.kind === item.kind) last.end = end
      else ranges.push({ start, end, kind: item.kind })
    }
  }
  for (const cut of cuts) ranges.push({ ...cut, kind: cut.review ? 'review' : 'quiet' })
  return ranges
}

export function suggestCuts(
  spans: ClipSpan[],
  scan: SpeechScan,
  minimumMs: number
): CutCandidate[] {
  if (!scan.has_speech) return []
  const total = sequenceLength(spans)
  const gaps: CutCandidate[] = []
  // Each replay has its own decision. Rejoin a gap spanning an existing edit point.
  for (const span of spans) {
    for (const gap of scan.gaps) {
      if (gap.start_ms >= span.end) break
      if (gap.end_ms <= span.start) continue
      const start = span.offset + Math.max(0, gap.start_ms - span.start)
      const end = span.offset + Math.min(span.end, gap.end_ms) - span.start
      const last = gaps[gaps.length - 1]
      if (last?.end === start) {
        last.end = end
        if (gap.review) last.review = true
      } else gaps.push(gap.review ? { start, end, review: true } : { start, end })
    }
  }
  return gaps
    .filter((gap) => gap.end - gap.start >= minimumMs)
    .map((gap) => ({
      ...gap,
      start: gap.start === 0 ? gap.start : gap.start + breathingRoom,
      end: gap.end === total ? gap.end : gap.end - breathingRoom,
    }))
}

/** Subtract checked program ranges from every occurrence, retaining source coordinates. */
export function keptParts(slices: ClipSlice[], spans: ClipSpan[], cuts: CutRange[]) {
  const parts: ClipSlice[] = []
  if (slices.length !== spans.length) return parts
  let cursor = 0
  for (const [index, span] of spans.entries()) {
    const slice = slices[index]
    const until = span.offset + span.end - span.start
    let left = span.offset
    while (cursor < cuts.length && cuts[cursor].end <= left) cursor++
    for (let i = cursor; i < cuts.length && cuts[i].start < until; i++) {
      const cut = cuts[i]
      if (cut.start > left) {
        parts.push({
          ...slice,
          start_ms: span.start + left - span.offset,
          end_ms: span.start + cut.start - span.offset,
        })
      }
      left = Math.max(left, cut.end)
    }
    if (left < until) parts.push({ ...slice, start_ms: span.start + left - span.offset })
  }
  return parts
}
