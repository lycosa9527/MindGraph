import { describe, expect, it } from 'vitest'

import {
  SHOWCASE_DEFAULT_INTERVAL,
  advanceIndex,
  bumpInterval,
  carouselTick,
  clampSplitRatio,
  clearSelected,
  compareGrid,
  selectAll,
  toggleSelected,
} from '@/composables/learningSpace/useLearningShowcaseDeck'

describe('learning showcase deck', () => {
  it('appends a new id and removes it without leaving a hole', () => {
    const once = toggleSelected([1, 3], 5)
    expect(once).toEqual([1, 3, 5])
    expect(toggleSelected(once, 1)).toEqual([3, 5])
  })

  it('selects the catalog order and clears it', () => {
    expect(selectAll([4, 1, 9])).toEqual([4, 1, 9])
    expect(clearSelected()).toEqual([])
  })

  it('lays out one, two, three, four, and six slides', () => {
    expect(compareGrid(0)).toEqual({ columns: 1, rows: 1 })
    expect(compareGrid(1)).toEqual({ columns: 1, rows: 1 })
    expect(compareGrid(2)).toEqual({ columns: 2, rows: 1 })
    expect(compareGrid(3)).toEqual({ columns: 3, rows: 1 })
    expect(compareGrid(4)).toEqual({ columns: 2, rows: 2 })
    expect(compareGrid(6)).toEqual({ columns: 3, rows: 2 })
  })

  it('keeps both panes at least 220px on a 1000px split', () => {
    expect(clampSplitRatio(0.05, 1000)).toBeCloseTo(0.22)
    expect(clampSplitRatio(0.95, 1000)).toBeCloseTo(0.78)
    expect(clampSplitRatio(0.1, 400)).toBe(0.5)
  })

  it('wraps the slide index', () => {
    expect(advanceIndex(0, 3, -1)).toBe(2)
    expect(advanceIndex(2, 3, 1)).toBe(0)
    expect(advanceIndex(0, 1, 1)).toBe(0)
    expect(advanceIndex(0, 0, 1)).toBe(0)
  })

  it('steps the interval inside 5 to 120 seconds', () => {
    expect(SHOWCASE_DEFAULT_INTERVAL).toBe(20)
    expect(bumpInterval(20, -1)).toBe(15)
    expect(bumpInterval(5, -1)).toBe(5)
    expect(bumpInterval(120, 1)).toBe(120)
  })

  it('advances only after the current interval has elapsed', () => {
    expect(carouselTick(19999, 20)).toEqual({ advanced: false, remainingMs: 1 })
    expect(carouselTick(20000, 20)).toEqual({ advanced: true, remainingMs: 0 })
    expect(carouselTick(4999, 5).advanced).toBe(false)
    expect(carouselTick(5000, 5)).toEqual({ advanced: true, remainingMs: 0 })
  })
})
