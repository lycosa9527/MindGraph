import { describe, expect, it } from 'vitest'

import { formatMyLibraryListTime } from '@/utils/myLibraryListTime'

describe('formatMyLibraryListTime', () => {
  it('returns an empty string when the stamp is missing', () => {
    expect(formatMyLibraryListTime(0, 'zh')).toBe('')
  })

  it('formats a Chinese list stamp as month, day, and clock', () => {
    const stamp = Date.parse('2026-12-12T10:53:00')
    expect(formatMyLibraryListTime(stamp, 'zh')).toMatch(/12月12日/)
    expect(formatMyLibraryListTime(stamp, 'zh')).toMatch(/10:53/)
  })
})
