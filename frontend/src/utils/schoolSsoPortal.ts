/**
 * School SSO portal helpers for the 校外登录 tab.
 */
import type { RouteLocationNormalizedLoaded } from 'vue-router'

import { getSafePostAuthPath, isGuestAuthPath } from '@/utils/authRedirect'

export type SchoolSsoSchool = {
  slug: string
  name?: string
  name_key: string
  ready: boolean
  jump_path: string
  jump_url?: string
  callback_url?: string
  pick_toast_key?: string | null
  pick_hint_key?: string | null
  login_mode?: 'oauth' | 'token' | string
}

export type SchoolSsoJoin = {
  name_key: string
  hint_key: string
  jump_url_template: string
  callback_url_template?: string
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
  callback_url_template: '',
}

/** Organization display name from the portal API, if this school has one. */
export function schoolSsoSchoolName(school: SchoolSsoSchool): string {
  return (school.name || '').trim()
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

/** True when this school starts OAuth 2.0 authorization-code login. */
export function schoolSsoStartsOAuth(school: SchoolSsoSchool): boolean {
  return (school.login_mode || '').trim() === 'oauth'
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
  const start = `${base}${path.startsWith('/') ? path : `/${path}`}`
  return schoolSsoStartsOAuth(school) ? start : `${start}?token=`
}

/** Keep the registered URLs unchanged. Only the actual login start carries the destination. */
export function schoolSsoStartUrl(
  startUrl: string,
  route: Pick<RouteLocationNormalizedLoaded, 'path' | 'query' | 'fullPath'>
): string {
  const target = getSafePostAuthPath(
    isGuestAuthPath(route.path) ? route.query.redirect : route.fullPath,
    '/'
  )
  if (target === '/' || target.includes('\\')) {
    return startUrl
  }
  const url = new URL(startUrl, window.location.origin)
  url.searchParams.set('redirect', target)
  return url.href
}

export function schoolSsoJoinJumpUrl(join: SchoolSsoJoin, origin: string): string {
  const loaded = (join.jump_url_template || '').trim()
  if (loaded) {
    return loaded
  }
  const base = (origin || '').replace(/\/$/, '')
  return base ? `${base}/sso/{slug}` : ''
}

/** OAuth callback URL from the portal API, or built from the start URL. */
export function schoolSsoCallbackUrl(school: SchoolSsoSchool, origin: string): string {
  const loaded = (school.callback_url || '').trim()
  if (loaded) {
    return loaded
  }
  if (!schoolSsoStartsOAuth(school)) {
    return ''
  }
  const start = schoolSsoJumpUrl(school, origin)
  return start ? `${start.replace(/\/$/, '')}/callback` : ''
}

export function schoolSsoJoinCallbackUrl(join: SchoolSsoJoin, origin: string): string {
  const loaded = (join.callback_url_template || '').trim()
  if (loaded) {
    return loaded
  }
  const start = schoolSsoJoinJumpUrl(join, origin)
  return start ? `${start.replace(/\/$/, '')}/callback` : ''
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
        callback_url_template: schoolSsoJoinCallbackUrl(join, origin),
        wecom_qr_url: (join.wecom_qr_url || '').trim(),
        mp_qr_url: (join.mp_qr_url || '').trim(),
      },
    }
  } catch {
    return empty
  }
}

export async function resumeSchoolSsoSession(): Promise<boolean> {
  try {
    const response = await fetch('/api/auth/school-sso/resume', {
      method: 'POST',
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
