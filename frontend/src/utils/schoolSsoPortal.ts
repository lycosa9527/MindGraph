/**
 * School SSO portal helpers for the 校外登录 tab.
 */

export type SchoolSsoSchool = {
  slug: string
  name_key: string
  ready: boolean
  jump_path: string
  jump_url?: string
  pick_toast_key?: string | null
  pick_hint_key?: string | null
}

export type SchoolSsoJoin = {
  name_key: string
  hint_key: string
  jump_url_template: string
  wecom_qr_url?: string
  mp_qr_url?: string
}

export type SchoolSsoPortal = {
  origin: string
  schools: SchoolSsoSchool[]
  join: SchoolSsoJoin
}

const EMPTY_JOIN: SchoolSsoJoin = {
  name_key: 'auth.schoolSso.joinUs',
  hint_key: 'auth.schoolSso.joinHint',
  jump_url_template: '',
}

/** Toast key declared by the school's adapter, if that school wants one. */
export function schoolSsoPickToastKey(school: SchoolSsoSchool): string | null {
  const key = (school.pick_toast_key || '').trim()
  return key || null
}

/** Hint shown after the visitor picks a school on the portal. */
export function schoolSsoPickHintKey(school: SchoolSsoSchool): string {
  const key = (school.pick_hint_key || '').trim()
  return key || 'auth.schoolSso.jumpHint'
}

/** Jump URL from the portal API, or built from origin + jump path. */
export function schoolSsoJumpUrl(school: SchoolSsoSchool, origin: string): string {
  const loaded = (school.jump_url || '').trim()
  if (loaded) {
    return loaded
  }
  const base = (origin || '').replace(/\/$/, '')
  const path = (school.jump_path || '').trim()
  if (!base || !path) {
    return ''
  }
  return `${base}${path.startsWith('/') ? path : `/${path}`}?token=`
}

export function schoolSsoJoinJumpUrl(join: SchoolSsoJoin, origin: string): string {
  const loaded = (join.jump_url_template || '').trim()
  if (loaded) {
    return loaded
  }
  const base = (origin || '').replace(/\/$/, '')
  return base ? `${base}/sso/{slug}?token=` : ''
}

function fallbackOrigin(): string {
  if (typeof window === 'undefined') {
    return ''
  }
  return window.location.origin.replace(/\/$/, '')
}

export async function fetchSchoolSsoPortal(): Promise<SchoolSsoPortal> {
  const empty: SchoolSsoPortal = { origin: fallbackOrigin(), schools: [], join: { ...EMPTY_JOIN } }
  try {
    const response = await fetch('/api/auth/school-sso/schools', {
      method: 'GET',
      credentials: 'same-origin',
    })
    if (!response.ok) {
      return empty
    }
    const data = (await response.json()) as Partial<SchoolSsoPortal>
    const origin = (data.origin || '').trim() || fallbackOrigin()
    const join = data.join && typeof data.join === 'object' ? data.join : EMPTY_JOIN
    return {
      origin,
      schools: Array.isArray(data.schools) ? data.schools : [],
      join: {
        name_key: (join.name_key || EMPTY_JOIN.name_key).trim() || EMPTY_JOIN.name_key,
        hint_key: (join.hint_key || EMPTY_JOIN.hint_key).trim() || EMPTY_JOIN.hint_key,
        jump_url_template: schoolSsoJoinJumpUrl(join, origin),
        wecom_qr_url: (join.wecom_qr_url || '').trim(),
        mp_qr_url: (join.mp_qr_url || '').trim(),
      },
    }
  } catch {
    return empty
  }
}

export async function fetchSchoolSsoSchools(): Promise<SchoolSsoSchool[]> {
  const portal = await fetchSchoolSsoPortal()
  return portal.schools
}

export async function resumeSchoolSsoSession(): Promise<boolean> {
  try {
    const response = await fetch('/api/auth/school-sso/resume', {
      method: 'GET',
      credentials: 'same-origin',
    })
    if (!response.ok) {
      return false
    }
    const data = (await response.json()) as { resumed?: boolean; authenticated?: boolean }
    return data.resumed === true || data.authenticated === true
  } catch {
    return false
  }
}
