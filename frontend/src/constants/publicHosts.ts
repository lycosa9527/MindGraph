/** Canonical public site. Legacy mg is the same app. See utils/public_hosts.py. */

export const CANONICAL_PUBLIC_ORIGIN = 'https://www.mindspringedu.com'

export const CANONICAL_PUBLIC_HOST = 'www.mindspringedu.com'

export const LEGACY_PUBLIC_HOST = 'mg.mindspringedu.com'

export const FIRST_PARTY_PUBLIC_HOSTS = new Set<string>([CANONICAL_PUBLIC_HOST, LEGACY_PUBLIC_HOST])

const SCHOOL_PUBLIC_DOMAIN = 'mindspringedu.com'
const SCHOOL_SLUG_RE = /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/
const RESERVED_SCHOOL_SUBDOMAINS = new Set<string>([
  'www',
  'mg',
  'test',
  'bayi',
  'dify',
  'dify-backup',
  'neo',
  'neodify',
  'novdify',
  'media',
  'course',
  'cosbucket',
  'ossbucket',
  'bucket',
  'chashan',
  'zds',
  'mail',
  'send',
  'smtp',
  'imap',
  'pop',
  'ftp',
  'api',
  'admin',
  'npm',
  'ns',
  'mx',
  'localhost',
])

/** True when the hostname is a school label such as ``yannan.mindspringedu.com``. */
export function isSchoolPublicHostname(hostname: string): boolean {
  const host = (hostname || '').trim().toLowerCase().split(':')[0]
  const suffix = `.${SCHOOL_PUBLIC_DOMAIN}`
  if (!host.endsWith(suffix)) {
    return false
  }
  const slug = host.slice(0, -suffix.length)
  if (!slug || slug.includes('.') || RESERVED_SCHOOL_SUBDOMAINS.has(slug)) {
    return false
  }
  return SCHOOL_SLUG_RE.test(slug)
}

/** Production MindGraph hosts that share this process: www, mg, and school labels. */
export function isSameAppPublicHostname(hostname: string): boolean {
  const host = (hostname || '').trim().toLowerCase().split(':')[0]
  return FIRST_PARTY_PUBLIC_HOSTS.has(host) || isSchoolPublicHostname(host)
}

/** Rewrite a legacy mg origin to https://www. Other hosts stay as given. */
export function rewriteLegacyPublicOrigin(raw: string): string {
  const trimmed = (raw || '').trim().replace(/\/$/, '')
  if (!trimmed) {
    return ''
  }
  let parsed: URL
  try {
    parsed = new URL(trimmed)
  } catch {
    return trimmed
  }
  if (parsed.hostname.toLowerCase() !== LEGACY_PUBLIC_HOST) {
    return trimmed
  }
  parsed.protocol = 'https:'
  parsed.hostname = CANONICAL_PUBLIC_HOST
  if (parsed.port === '80' || parsed.port === '443') {
    parsed.port = ''
  }
  const path = parsed.pathname === '/' ? '' : parsed.pathname
  return `${parsed.origin}${path}${parsed.search}${parsed.hash}`
}
