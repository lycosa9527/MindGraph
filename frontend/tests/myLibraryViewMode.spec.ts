import { afterEach, describe, expect, it } from 'vitest'

import {
  DEFAULT_MY_LIBRARY_VIEW_MODE,
  parseMyLibraryViewMode,
  readMyLibraryViewMode,
  writeMyLibraryViewMode,
} from '@/utils/myLibraryViewMode'

afterEach(() => {
  localStorage.clear()
})

describe('parseMyLibraryViewMode', () => {
  it('keeps thumbnails as the default', () => {
    expect(DEFAULT_MY_LIBRARY_VIEW_MODE).toBe('thumbnail')
    expect(parseMyLibraryViewMode(null)).toBe('thumbnail')
    expect(parseMyLibraryViewMode('thumbnail')).toBe('thumbnail')
    expect(parseMyLibraryViewMode('grid')).toBe('thumbnail')
  })

  it('accepts the stored list choice', () => {
    expect(parseMyLibraryViewMode('list')).toBe('list')
  })
})

describe('readMyLibraryViewMode', () => {
  it('round-trips the list choice through this browser', () => {
    expect(readMyLibraryViewMode()).toBe('thumbnail')
    writeMyLibraryViewMode('list')
    expect(readMyLibraryViewMode()).toBe('list')
    writeMyLibraryViewMode('thumbnail')
    expect(readMyLibraryViewMode()).toBe('thumbnail')
  })
})
