import { describe, expect, it } from 'vitest'

import {
  LIBRARY_VISIBLE_BATCH,
  nextLibraryVisibleCount,
  sliceLibraryVisible,
} from '@/composables/sidebar/libraryVisibleWindow'

describe('LIBRARY_VISIBLE_BATCH', () => {
  it('loads thirty cards at a time', () => {
    expect(LIBRARY_VISIBLE_BATCH).toBe(30)
  })
})

describe('sliceLibraryVisible', () => {
  it('keeps the first batch only', () => {
    const items = Array.from({ length: 45 }, (_, index) => index)
    expect(sliceLibraryVisible(items, LIBRARY_VISIBLE_BATCH)).toHaveLength(30)
    expect(sliceLibraryVisible(items, LIBRARY_VISIBLE_BATCH)[0]).toBe(0)
    expect(sliceLibraryVisible(items, LIBRARY_VISIBLE_BATCH)[29]).toBe(29)
  })
})

describe('nextLibraryVisibleCount', () => {
  it('adds the next batch until the list ends', () => {
    expect(nextLibraryVisibleCount(30, 45)).toBe(45)
    expect(nextLibraryVisibleCount(30, 90)).toBe(60)
    expect(nextLibraryVisibleCount(60, 60)).toBe(60)
    expect(nextLibraryVisibleCount(30, 0)).toBe(0)
  })
})
