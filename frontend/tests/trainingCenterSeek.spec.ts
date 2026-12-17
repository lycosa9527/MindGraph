import { describe, expect, it } from 'vitest'

import { formatChapterLines, parseChapterLines } from '@/utils/trainingCenterChapters'
import {
  type WatchedRanges,
  addWatchedSpan,
  notePlayback,
  replayKey,
  seekWithinWatched,
} from '@/utils/trainingCenterSeek'

describe('training center playhead', () => {
  it('lets playback creep forward and snaps a jump', () => {
    expect(notePlayback(1500, 0)).toEqual({ furthestMs: 1500, snapToMs: null })
    expect(notePlayback(8000, 1500)).toEqual({ furthestMs: 1500, snapToMs: 1500 })
  })

  it('opens a chapter only inside the watched range', () => {
    expect(seekWithinWatched(4000, 5000)).toBe(4000)
    expect(seekWithinWatched(9000, 5000)).toBeNull()
  })

  it('does not treat the map bookmark as evidence of watching its prefix', () => {
    const ranges: WatchedRanges = [
      [0, 2_000],
      [10_000, 13_000],
    ]
    expect(seekWithinWatched(0, 20_000, [])).toBe(0)
    expect(seekWithinWatched(1, 20_000, [])).toBeNull()
    expect(seekWithinWatched(2_000, 20_000, ranges)).toBe(2_000)
    expect(seekWithinWatched(2_001, 20_000, ranges)).toBeNull()
    expect(seekWithinWatched(10_000, 20_000, ranges)).toBe(10_000)
    expect(seekWithinWatched(20_000, 20_000, ranges)).toBeNull()
    expect(replayKey('ArrowRight', 1_000, 20_000, ranges)).toBeNull()
    expect(replayKey('ArrowLeft', 11_000, 20_000, ranges)).toBeNull()
    expect(replayKey('ArrowRight', 20_000, 20_000, ranges)).toBeNull()
    expect(replayKey('End', 1_000, 20_000, ranges)).toBe(13_000)
  })

  it('merges only actual playback, preserves the server snapshot and joins a filled gap', () => {
    const first = addWatchedSpan([], 0, 300_000)
    const both = addWatchedSpan(first, 900_000, 1_200_000)
    expect(first).toEqual([[0, 300_000]])
    expect(both.reduce((sum, [start, end]) => sum + end - start, 0)).toBe(600_000)
    expect(addWatchedSpan(both, 0, 120_000)).toBe(both)
    expect(addWatchedSpan(both, 300_000, 900_000)).toEqual([[0, 1_200_000]])
    expect(addWatchedSpan([[10, 12]], 3, 7)).toEqual([
      [3, 7],
      [10, 12],
    ])
  })

  it('bounds keyboard replay, leaving other controls alone', () => {
    expect(replayKey('ArrowLeft', 2000, 4000)).toBe(0)
    expect(replayKey('ArrowRight', 2000, 4000)).toBe(4000)
    expect(replayKey('ArrowRight', 2000, 9000)).toBe(7000)
    expect(replayKey('Home', 2000, 4000)).toBe(0)
    expect(replayKey('End', 2000, 4000)).toBe(4000)
    expect(replayKey(' ', 2000, 4000)).toBeNull()
  })
})

describe('training center chapter lines', () => {
  it('reads seconds and clock times', () => {
    expect(parseChapterLines('0 开场\n1:30 练习\n')).toEqual([
      { title: '开场', start_ms: 0 },
      { title: '练习', start_ms: 90_000 },
    ])
    expect(parseChapterLines('nope')).toBeNull()
  })

  it('writes a line the parser accepts again', () => {
    const lines = formatChapterLines([{ title: '练习', start_ms: 90_000 }])
    expect(parseChapterLines(lines)).toEqual([{ title: '练习', start_ms: 90_000 }])
  })
})
