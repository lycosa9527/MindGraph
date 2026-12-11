import type { LocationQueryValue } from 'vue-router'

/** Guest sign-in routes where UI locale should follow the browser, not stored prefs. */
export function isGuestAuthPath(pathname: string): boolean {
  return pathname === '/auth' || pathname === '/login'
}

/** Desktop module opened when the visitor had no specific page. */
export const DEFAULT_APP_HOME = '/mindgraph'

const STUDENT_HOME = '/learning-space'
const MOBILE_HUB = '/m'

/**
 * Paths that mean "open the app", not a page the user asked for.
 * Students leave these for learning space. `/mindgraph` is not in the set:
 * a student who was on the gallery returns there.
 */
const STUDENT_GENERIC_ENTRY_PATHS = new Set(['/', '/mindmate', '/m', '/m/mindmate'])

/**
 * Home after sign-in when there is no deeper target.
 * Phones open the gallery itself. The mobile hub is only for `/`.
 */
export function signedInHomePath(role: string | null | undefined, isMobile: boolean): string {
  if (role === 'student') {
    return isMobile ? '/m/learning-space' : STUDENT_HOME
  }
  return isMobile ? '/m/mindgraph' : DEFAULT_APP_HOME
}

/** Already-authenticated `/`. Phones keep the module hub. */
export function siteRootPath(role: string | null | undefined, isMobile: boolean): string {
  if (isMobile) {
    return MOBILE_HUB
  }
  return signedInHomePath(role, false)
}

/** Signed-in user opened `/auth`. Students skip the hub and go to learning space. */
export function authPageBypassPath(role: string | null | undefined, isMobile: boolean): string {
  if (role === 'student') {
    return signedInHomePath(role, isMobile)
  }
  return siteRootPath(role, isMobile)
}

function requestPath(target: string): string {
  const stop = target.search(/[?#]/)
  return stop === -1 ? target : target.slice(0, stop)
}

/**
 * Post-login redirect from `/auth?redirect=…` (and quick-reg success).
 * Only same-origin path-style targets are allowed to avoid open redirects.
 */
export function getSafePostAuthPath(
  queryRedirect: LocationQueryValue | LocationQueryValue[] | undefined,
  fallback = DEFAULT_APP_HOME
): string {
  if (queryRedirect == null) {
    return fallback
  }
  const raw = Array.isArray(queryRedirect) ? queryRedirect[0] : queryRedirect
  if (raw == null || typeof raw !== 'string') {
    return fallback
  }
  const t = raw.trim()
  if (!t) {
    return fallback
  }
  if (t.length > 2048) {
    return fallback
  }
  if (!t.startsWith('/')) {
    return fallback
  }
  if (t.startsWith('//') || t.includes('://')) {
    return fallback
  }
  if (/[\0\r\n]/.test(t)) {
    return fallback
  }
  return t
}

/** Where sign-in goes: the requested page, or the role's home when the target is generic. */
export function resolvePostAuthPath(
  role: string | null | undefined,
  queryRedirect: LocationQueryValue | LocationQueryValue[] | undefined,
  isMobile: boolean
): string {
  const fallback = signedInHomePath(role, isMobile)
  const safe = getSafePostAuthPath(queryRedirect, fallback)
  if (role === 'student' && STUDENT_GENERIC_ENTRY_PATHS.has(requestPath(safe))) {
    return signedInHomePath(role, isMobile)
  }
  return safe
}
