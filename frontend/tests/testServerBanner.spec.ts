import { afterEach, describe, expect, it, vi } from 'vitest'

import {
  TEST_SERVER_BANNER_DAY_KEY,
  hasShownTestServerBannerToday,
  localCalendarDayKey,
  markTestServerBannerShownToday,
  shouldShowTestServerBannerOnVisit,
  shouldShowTestServerWatermark,
} from '@/utils/testServerBanner'

describe('testServerBanner', () => {
  afterEach(() => {
    localStorage.removeItem(TEST_SERVER_BANNER_DAY_KEY)
    vi.useRealTimers()
  })

  it('localCalendarDayKey formats the Beijing calendar day', () => {
    expect(localCalendarDayKey(new Date('2026-07-09T16:00:00Z'))).toBe('2026-07-10')
  })

  it('defaults to not shown today', () => {
    expect(hasShownTestServerBannerToday()).toBe(false)
    expect(shouldShowTestServerBannerOnVisit()).toBe(true)
  })

  it('marks and gates the same calendar day', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-07-10T01:00:00Z'))
    markTestServerBannerShownToday()
    expect(hasShownTestServerBannerToday()).toBe(true)
    expect(shouldShowTestServerBannerOnVisit()).toBe(false)
    expect(shouldShowTestServerBannerOnVisit('/mindmate')).toBe(false)
  })

  it('always shows on /auth and /login even after daily dismiss', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-07-10T01:00:00Z'))
    markTestServerBannerShownToday()
    expect(shouldShowTestServerBannerOnVisit('/auth')).toBe(true)
    expect(shouldShowTestServerBannerOnVisit('/login')).toBe(true)
  })

  it('shows again on the next calendar day', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-07-10T15:00:00Z'))
    markTestServerBannerShownToday()
    expect(shouldShowTestServerBannerOnVisit()).toBe(false)

    vi.setSystemTime(new Date('2026-07-10T16:05:00Z'))
    expect(shouldShowTestServerBannerOnVisit()).toBe(true)
  })

  it('hides the watermark on a local run and keeps it on the test host', () => {
    expect(shouldShowTestServerWatermark(true, 'localhost', true)).toBe(false)
    expect(shouldShowTestServerWatermark(true, '127.0.0.1', false)).toBe(false)
    expect(shouldShowTestServerWatermark(true, 'test.example.com', false)).toBe(true)
    expect(shouldShowTestServerWatermark(false, 'test.example.com', false)).toBe(false)
  })
})
