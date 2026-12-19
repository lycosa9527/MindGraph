/**
 * Persistence helpers for SwissWarningModal cadence (test-server banner).
 *
 * Show when:
 * - once per calendar day on normal visits
 * - every interactive login
 * - every visit to /auth (and /login) — always, ignoring the daily gate
 *
 * Modal: @/components/common/SwissWarningModal.vue
 */
import { isGuestAuthPath } from '@/utils/authRedirect'
import { beijingDateKey } from '@/utils/beijingClock'

export const TEST_SERVER_BANNER_DAY_KEY = 'mg_test_server_banner_day'

/** Beijing calendar day. The banner resets at 00:00 Asia/Shanghai. */
export function localCalendarDayKey(date: Date = new Date()): string {
  return beijingDateKey(date)
}

export function hasShownTestServerBannerToday(): boolean {
  try {
    return localStorage.getItem(TEST_SERVER_BANNER_DAY_KEY) === localCalendarDayKey()
  } catch {
    return false
  }
}

export function markTestServerBannerShownToday(): void {
  try {
    localStorage.setItem(TEST_SERVER_BANNER_DAY_KEY, localCalendarDayKey())
  } catch {
    // Ignore quota / private-mode failures; modal may reappear.
  }
}

export function shouldShowTestServerBannerOnVisit(pathname?: string): boolean {
  if (pathname !== undefined && isGuestAuthPath(pathname)) {
    return true
  }
  return !hasShownTestServerBannerToday()
}

/** Vite dev, or a page opened on this machine. */
export function isLocalAppRuntime(hostname: string, isDev: boolean): boolean {
  if (isDev) {
    return true
  }
  return (
    hostname === 'localhost' ||
    hostname === '127.0.0.1' ||
    hostname === '::1' ||
    hostname === '[::1]'
  )
}

export function shouldShowTestServerWatermark(
  bannerEnabled: boolean,
  hostname: string,
  isDev: boolean
): boolean {
  return bannerEnabled && !isLocalAppRuntime(hostname, isDev)
}
