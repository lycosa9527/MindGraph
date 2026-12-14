import { describe, expect, it } from 'vitest'

import { formatChapterLines, parseChapterLines } from '@/utils/trainingCenterChapters'
import { notePlayback, seekWithinWatched } from '@/utils/trainingCenterSeek'

describe('training center playhead', () => {
  it('lets playback creep forward and snaps a jump', () => {
    expect(notePlayback(1500, 0)).toEqual({ furthestMs: 1500, snapToMs: null })
    expect(notePlayback(8000, 1500)).toEqual({ furthestMs: 1500, snapToMs: 1500 })
  })

  it('opens a chapter only inside the watched range', () => {
    expect(seekWithinWatched(4000, 5000)).toBe(4000)
    expect(seekWithinWatched(9000, 5000)).toBeNull()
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
