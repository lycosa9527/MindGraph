import { describe, expect, it } from 'vitest'

import {
  chapterSegments,
  clampPlayhead,
  clipSequence,
  clockAt,
  imageBounds,
  playbackBounds,
  seekMsForRatio,
  sequenceLength,
  sequencePosition,
} from '@/utils/clipTeachingTimeline'

describe('clip teaching timeline', () => {
  const slices = [
    { id: 'first', title: 'A', start_ms: 4000, end_ms: 6000 },
    { id: 'second', title: 'B', start_ms: 1000, end_ms: 5000 },
    { id: 'copy', title: 'C', start_ms: 4000, end_ms: null },
  ]

  it('distinguishes repeated footage and advances at exact cut boundaries', () => {
    const spans = clipSequence(slices, 6000)
    expect(sequenceLength(spans)).toBe(8000)
    expect(clockAt(spans, -1)).toEqual({ sliceId: 'first', sourceMs: 4000, sequenceMs: 0 })
    expect(clockAt(spans, 2000)).toEqual({ sliceId: 'second', sourceMs: 1000, sequenceMs: 2000 })
    expect(clockAt(spans, 6000)).toEqual({ sliceId: 'copy', sourceMs: 4000, sequenceMs: 6000 })
    expect(clockAt(spans, 9000)?.sourceMs).toBe(6000)
    expect(sequencePosition(spans, 'first', 4500)).toBe(500)
    expect(sequencePosition(spans, 'copy', 4500)).toBe(6500)
    expect(sequencePosition(spans, 'second', 5000)).toBeNull()
    expect(sequencePosition(spans, 'removed', 4500)).toBeNull()
  })

  it('resolves open ends on metadata and skips out-of-media spans', () => {
    expect(clipSequence(slices, 0).length).toBe(2)
    expect(clipSequence(slices, 2000)).toEqual([
      { id: 'second', title: 'B', start: 1000, end: 2000, offset: 0 },
    ])
    expect(clockAt([], 0)).toBeNull()
  })

  it('aligns marks with the contained video instead of the letterbox', () => {
    expect(imageBounds(800, 450, 400, 300)).toEqual({ width: '600px', height: '450px' })
    expect(imageBounds(400, 300, 1600, 900)).toEqual({ width: '400px', height: '225px' })
    expect(imageBounds(400, 300, 0, 0)).toEqual({ width: '0px', height: '0px' })
  })

  it('clamps playback to the trim and pauses at the end', () => {
    expect(playbackBounds(1000, 5000, 9000)).toEqual({ startMs: 1000, endMs: 5000 })
    expect(playbackBounds(1000, null, 9000)).toEqual({ startMs: 1000, endMs: 9000 })
    expect(clampPlayhead(200, 1000, 5000, true)).toEqual({ seekMs: 1000, pause: false })
    expect(clampPlayhead(5000, 1000, 5000, true)).toEqual({ seekMs: null, pause: true })
    expect(clampPlayhead(2000, 1000, 5000, true)).toEqual({ seekMs: null, pause: false })
    expect(clampPlayhead(200, 1000, 5000, false)).toEqual({ seekMs: null, pause: false })
  })

  it('turns chapter starts into segments across the trim', () => {
    const segments = chapterSegments(
      [
        { id: 'b', title: '第二段', startMs: 3000 },
        { id: 'a', title: '第一段', startMs: 1000 },
      ],
      0,
      8000
    )
    expect(segments.map((segment) => [segment.id, segment.startMs, segment.endMs])).toEqual([
      ['lead', 0, 1000],
      ['a', 1000, 3000],
      ['b', 3000, 8000],
    ])
    expect(seekMsForRatio(0.25, 0, 8000)).toBe(2000)
    expect(seekMsForRatio(2, 0, 8000)).toBe(8000)
  })
})
