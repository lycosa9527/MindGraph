/**
 * Single source of truth for mobile client detection.
 * A shell locked on this device wins over viewport and user agent.
 * Otherwise matches router redirects: viewport below mobile breakpoint OR touch-class UA.
 */
import { BREAKPOINTS } from '@/config/uiConfig'
import { isHarmonyOsPhoneUserAgent } from '@/utils/arkWebClient'
import { resolveLockedMobile } from '@/utils/clientShellLock'
import { isOfficeEmbedDesktop } from '@/utils/officeEmbed'

const TOUCH_DEVICE_UA = /Android|webOS|iPhone|iPad|iPod|BlackBerry|IEMobile|Opera Mini/i

/**
 * Tablet, not a phone. An iPad, an Android device without the Mobile token,
 * an iPad pretending to be a Mac, or a HarmonyOS tablet.
 */
export function isTabletClient(userAgent?: string, maxTouchPoints?: number): boolean {
  const ua = userAgent ?? (typeof navigator !== 'undefined' ? navigator.userAgent : '')
  const points = maxTouchPoints ?? (typeof navigator !== 'undefined' ? navigator.maxTouchPoints : 0)
  if (/iPad/i.test(ua)) return true
  if (/Macintosh/i.test(ua) && points > 1) return true
  if (/Android/i.test(ua) && !/Mobile/i.test(ua)) return true
  return /\(Tablet;/i.test(ua)
}

/** True when user agent looks like a phone/tablet touch device. */
export function isTouchDeviceUserAgent(userAgent?: string): boolean {
  const ua = userAgent ?? (typeof navigator !== 'undefined' ? navigator.userAgent : '')
  return TOUCH_DEVICE_UA.test(ua) || isHarmonyOsPhoneUserAgent(ua)
}

/** True when viewport width is below the mobile breakpoint. */
export function isSmallViewportWidth(width: number): boolean {
  return width < BREAKPOINTS.MOBILE
}

/**
 * Imperative mobile check (resize handlers, one-off calls).
 * Uses current window dimensions when width is omitted.
 */
export function computeIsMobileClient(width?: number, userAgent?: string): boolean {
  if (isOfficeEmbedDesktop()) {
    return false
  }
  const resolvedWidth =
    width ?? (typeof window !== 'undefined' ? window.innerWidth : BREAKPOINTS.MOBILE)
  const autoDetected = isSmallViewportWidth(resolvedWidth) || isTouchDeviceUserAgent(userAgent)
  return resolveLockedMobile(autoDetected)
}
