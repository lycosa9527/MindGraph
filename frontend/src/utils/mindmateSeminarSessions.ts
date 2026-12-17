/**
 * Local MindMate collab session tracking (sidebar rejoin list).
 *
 * Persisted in localStorage so public (network) rooms survive tab refresh.
 */

export const LOCAL_MINDMATE_COLLAB_SESSIONS_KEY = 'mindmate_seminar_recent_sessions'
export const MINDMATE_COLLAB_ENDED_CODES_KEY = 'mindmate_seminar_recently_ended'
export const MINDMATE_COLLAB_UNJOINABLE_CODES_KEY = 'mindmate_seminar_unjoinable_codes'
export const MINDMATE_COLLAB_SESSIONS_CHANGED_EVENT = 'mindmate-seminar-sessions-changed'
export const MINDMATE_COLLAB_SESSION_REMOVED_EVENT = 'mindmate-seminar-session-removed'

const ENDED_CODE_TTL_MS = 15_000
const UNJOINABLE_CODE_TTL_MS = 24 * 60 * 60 * 1000
const recentlyEndedCodes = new Map<string, number>()
const unjoinableCodes = new Map<string, number>()

function persistEndedCodes(): void {
  if (typeof localStorage === 'undefined') {
    return
  }
  const now = Date.now()
  const payload: Record<string, number> = {}
  for (const [key, markedAt] of recentlyEndedCodes) {
    if (now - markedAt <= ENDED_CODE_TTL_MS) {
      payload[key] = markedAt
    } else {
      recentlyEndedCodes.delete(key)
    }
  }
  try {
    localStorage.setItem(MINDMATE_COLLAB_ENDED_CODES_KEY, JSON.stringify(payload))
  } catch {
    // quota / privacy mode
  }
}

function hydrateEndedCodesFromStorage(): void {
  if (typeof localStorage === 'undefined') {
    return
  }
  try {
    const raw = localStorage.getItem(MINDMATE_COLLAB_ENDED_CODES_KEY)
    if (!raw) {
      return
    }
    const parsed = JSON.parse(raw) as Record<string, number>
    const now = Date.now()
    for (const [key, markedAt] of Object.entries(parsed)) {
      if (typeof markedAt !== 'number' || now - markedAt > ENDED_CODE_TTL_MS) {
        continue
      }
      const existing = recentlyEndedCodes.get(key)
      if (existing == null || markedAt > existing) {
        recentlyEndedCodes.set(key, markedAt)
      }
    }
  } catch {
    // ignore corrupt storage
  }
}

/** Remember a room code so stop/teardown does not immediately rejoin it. */
export function markMindmateSeminarCodeEnded(code: string): void {
  recentlyEndedCodes.set(normalizeMindmateSeminarCode(code), Date.now())
  persistEndedCodes()
}

/** Drop the just-ended mark so the owner can open the same room again. */
export function clearMindmateSeminarCodeEnded(code: string): void {
  hydrateEndedCodesFromStorage()
  if (recentlyEndedCodes.delete(normalizeMindmateSeminarCode(code))) {
    persistEndedCodes()
  }
  clearMindmateSeminarCodeUnjoinable(code)
}

/** True when this invite code was just ended (this tab or another tab on the same origin). */
export function wasMindmateSeminarCodeRecentlyEnded(code: string): boolean {
  hydrateEndedCodesFromStorage()
  const key = normalizeMindmateSeminarCode(code)
  const markedAt = recentlyEndedCodes.get(key)
  if (markedAt == null) {
    return false
  }
  if (Date.now() - markedAt > ENDED_CODE_TTL_MS) {
    recentlyEndedCodes.delete(key)
    persistEndedCodes()
    return false
  }
  return true
}

function persistUnjoinableCodes(): void {
  if (typeof localStorage === 'undefined') {
    return
  }
  const now = Date.now()
  const payload: Record<string, number> = {}
  for (const [key, markedAt] of unjoinableCodes) {
    if (now - markedAt <= UNJOINABLE_CODE_TTL_MS) {
      payload[key] = markedAt
    } else {
      unjoinableCodes.delete(key)
    }
  }
  try {
    localStorage.setItem(MINDMATE_COLLAB_UNJOINABLE_CODES_KEY, JSON.stringify(payload))
  } catch {
    // quota / privacy mode
  }
}

function hydrateUnjoinableCodesFromStorage(): void {
  if (typeof localStorage === 'undefined') {
    return
  }
  try {
    const raw = localStorage.getItem(MINDMATE_COLLAB_UNJOINABLE_CODES_KEY)
    if (!raw) {
      return
    }
    const parsed = JSON.parse(raw) as Record<string, number>
    const now = Date.now()
    for (const [key, markedAt] of Object.entries(parsed)) {
      if (typeof markedAt !== 'number' || now - markedAt > UNJOINABLE_CODE_TTL_MS) {
        continue
      }
      const existing = unjoinableCodes.get(key)
      if (existing == null || markedAt > existing) {
        unjoinableCodes.set(key, markedAt)
      }
    }
  } catch {
    // ignore corrupt storage
  }
}

/**
 * Hide this invite code from the sidebar until a later status check says it is live.
 * A failed join used to fall out of the 15s ended window and the list put the row back.
 */
export function markMindmateSeminarCodeUnjoinable(code: string): void {
  unjoinableCodes.set(normalizeMindmateSeminarCode(code), Date.now())
  persistUnjoinableCodes()
}

/** Allow the sidebar to show this invite code again. */
export function clearMindmateSeminarCodeUnjoinable(code: string): void {
  hydrateUnjoinableCodesFromStorage()
  if (!unjoinableCodes.delete(normalizeMindmateSeminarCode(code))) {
    return
  }
  persistUnjoinableCodes()
}

/** True when opening this code recently failed and it must not be listed again yet. */
export function isMindmateSeminarCodeUnjoinable(code: string): boolean {
  hydrateUnjoinableCodesFromStorage()
  const key = normalizeMindmateSeminarCode(code)
  const markedAt = unjoinableCodes.get(key)
  if (markedAt == null) {
    return false
  }
  if (Date.now() - markedAt > UNJOINABLE_CODE_TTL_MS) {
    unjoinableCodes.delete(key)
    persistUnjoinableCodes()
    return false
  }
  return true
}

export interface LocalMindmateSeminarSession {
  session_id: string
  code: string
  title: string
  owner_name?: string | null
  owner_user_id?: number
  participant_count?: number
  visibility?: string
  /** Display-only: network room or multi-org roster. */
  cross_school?: boolean
  expires_at?: string | null
  live?: boolean
}

/** Effective chrome label: cross-school when network or multi-org members. */
export function seminarRowIsCrossSchool(session: {
  visibility?: string
  cross_school?: boolean
}): boolean {
  return session.visibility === 'network' || Boolean(session.cross_school)
}

function notifySessionsChanged(): void {
  if (typeof window === 'undefined') {
    return
  }
  window.dispatchEvent(new CustomEvent(MINDMATE_COLLAB_SESSIONS_CHANGED_EVENT))
}

function migrateLegacySessionStorage(): void {
  if (typeof window === 'undefined') {
    return
  }
  try {
    const legacy = sessionStorage.getItem(LOCAL_MINDMATE_COLLAB_SESSIONS_KEY)
    if (!legacy || localStorage.getItem(LOCAL_MINDMATE_COLLAB_SESSIONS_KEY)) {
      return
    }
    localStorage.setItem(LOCAL_MINDMATE_COLLAB_SESSIONS_KEY, legacy)
    sessionStorage.removeItem(LOCAL_MINDMATE_COLLAB_SESSIONS_KEY)
  } catch {
    // ignore quota / privacy mode
  }
}

export function normalizeMindmateSeminarCode(code: string): string {
  return code.replace(/-/g, '').toUpperCase()
}

export function formatMindmateSeminarCode(code: string): string {
  const raw = normalizeMindmateSeminarCode(code)
  if (raw.length !== 6) {
    return code
  }
  return `${raw.slice(0, 3)}-${raw.slice(3, 6)}`
}

export function loadLocalMindmateSeminarSessions(): LocalMindmateSeminarSession[] {
  migrateLegacySessionStorage()
  try {
    const raw = localStorage.getItem(LOCAL_MINDMATE_COLLAB_SESSIONS_KEY)
    if (!raw) {
      return []
    }
    return JSON.parse(raw) as LocalMindmateSeminarSession[]
  } catch {
    return []
  }
}

export function persistLocalMindmateSeminarSessions(rows: LocalMindmateSeminarSession[]): void {
  try {
    const next = JSON.stringify(rows)
    const prev = localStorage.getItem(LOCAL_MINDMATE_COLLAB_SESSIONS_KEY)
    if (prev === next) {
      return
    }
    localStorage.setItem(LOCAL_MINDMATE_COLLAB_SESSIONS_KEY, next)
    notifySessionsChanged()
  } catch {
    // quota exceeded or private browsing — skip persist
  }
}

export function mergeMindmateSeminarSessionLists<T extends { code: string }>(
  orgSessions: T[],
  localSessions: T[]
): T[] {
  const byCode = new Map<string, T>()
  for (const row of orgSessions) {
    byCode.set(normalizeMindmateSeminarCode(row.code), row)
  }
  for (const row of localSessions) {
    const key = normalizeMindmateSeminarCode(row.code)
    if (!byCode.has(key)) {
      byCode.set(key, row)
    }
  }
  return Array.from(byCode.values())
}

function isSameTrackedSession(
  current: LocalMindmateSeminarSession,
  incoming: LocalMindmateSeminarSession
): boolean {
  return (
    normalizeMindmateSeminarCode(current.code) === normalizeMindmateSeminarCode(incoming.code) &&
    (current.session_id || '') === (incoming.session_id || '')
  )
}

export function trackLocalMindmateSeminarSession(row: LocalMindmateSeminarSession): void {
  if (wasMindmateSeminarCodeRecentlyEnded(row.code) || isMindmateSeminarCodeUnjoinable(row.code)) {
    return
  }
  const key = normalizeMindmateSeminarCode(row.code)
  const existing = loadLocalMindmateSeminarSessions()
  const current = existing.find((item) => normalizeMindmateSeminarCode(item.code) === key)
  if (current && isSameTrackedSession(current, row)) {
    const liveChanged = row.live !== undefined && row.live !== current.live
    const expiryChanged = row.expires_at !== undefined && row.expires_at !== current.expires_at
    if (!liveChanged && !expiryChanged) {
      return
    }
    const next = existing.map((item) => {
      if (normalizeMindmateSeminarCode(item.code) !== key) {
        return item
      }
      return {
        ...item,
        ...(liveChanged ? { live: row.live } : {}),
        ...(expiryChanged ? { expires_at: row.expires_at } : {}),
      }
    })
    persistLocalMindmateSeminarSessions(next)
    return
  }
  const next = [row, ...existing.filter((item) => normalizeMindmateSeminarCode(item.code) !== key)]
  persistLocalMindmateSeminarSessions(next.slice(0, 10))
}

export function shouldReconnectMindmateSeminar(code: number): boolean {
  if (
    code === 4010 ||
    code === 4011 ||
    code === 4012 ||
    code === 4003 ||
    code === 1008 ||
    code === 4029
  ) {
    return false
  }
  return code !== 1000
}
