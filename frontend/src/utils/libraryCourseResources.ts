/**
 * My library AI course resources: WorkBuddy zip, folder, or HTML sites.
 */
import { authFetch } from '@/utils/api'
import { apiUpload } from '@/utils/apiClient'
import { type CoursePackEntry, prepareCourseUpload } from '@/utils/courseResourceFolderPack'

export interface LibraryCourseResource {
  id: string
  title: string
  filename: string
  byte_size: number
  share_token: string
  share_path: string
  share_expires_at?: string | null
  share_max_viewers?: number | null
  share_viewer_count?: number
  created_at: string
  updated_at: string
}

/** Backend share documents. Vue must not handle these as SPA routes. */
export function isCourseShareDocumentPath(path: string): boolean {
  return path === '/c' || path.startsWith('/c/')
}

function isLocalShareHost(hostname: string): boolean {
  return (
    hostname === 'localhost' ||
    hostname === '127.0.0.1' ||
    hostname === '::1' ||
    hostname.endsWith('.localhost')
  )
}

export function courseResourceShareUrl(
  sharePath: string,
  origin: string = window.location.origin
): string {
  const path = sharePath.startsWith('/') ? sharePath : `/${sharePath}`
  let cleaned = origin.replace(/\/$/, '')
  try {
    const url = new URL(cleaned)
    if (!isLocalShareHost(url.hostname) && url.port === '9527') {
      url.port = ''
      cleaned = url.origin
    }
  } catch {
    cleaned = origin.replace(/\/$/, '')
  }
  return `${cleaned}${path}`
}

export type CourseShareExpirePreset = '1d' | '7d' | '30d' | 'never'

const COURSE_SHARE_EXPIRE_DAYS: Record<Exclude<CourseShareExpirePreset, 'never'>, number> = {
  '1d': 1,
  '7d': 7,
  '30d': 30,
}

export function courseShareExpiresAt(
  preset: CourseShareExpirePreset,
  now: Date = new Date()
): string | null {
  if (preset === 'never') {
    return null
  }
  const expires = new Date(now.getTime() + COURSE_SHARE_EXPIRE_DAYS[preset] * 24 * 60 * 60 * 1000)
  return expires.toISOString()
}

export function courseShareHasExpired(
  expiresAt: string | null | undefined,
  now: Date = new Date()
): boolean {
  if (!expiresAt) {
    return false
  }
  const remainingMs = new Date(expiresAt).getTime() - now.getTime()
  return !Number.isFinite(remainingMs) || remainingMs <= 0
}

export function courseShareExpirePresetFromSaved(
  expiresAt: string | null | undefined,
  now: Date = new Date()
): CourseShareExpirePreset {
  if (!expiresAt) {
    return 'never'
  }
  if (courseShareHasExpired(expiresAt, now)) {
    return '1d'
  }
  const remainingMs = new Date(expiresAt).getTime() - now.getTime()
  const remainingDays = remainingMs / (24 * 60 * 60 * 1000)
  if (remainingDays <= 2) {
    return '1d'
  }
  if (remainingDays <= 14) {
    return '7d'
  }
  return '30d'
}

export function courseShareExpiresAtForCopy(
  preset: CourseShareExpirePreset,
  savedExpiresAt: string | null | undefined,
  presetUnchanged: boolean,
  now: Date = new Date()
): string | null {
  if (presetUnchanged && !courseShareHasExpired(savedExpiresAt, now)) {
    return savedExpiresAt ?? null
  }
  return courseShareExpiresAt(preset, now)
}

export async function listLibraryCourseResources(): Promise<LibraryCourseResource[]> {
  const response = await authFetch('/api/my-library/course-resources')
  if (!response.ok) {
    throw new Error(`list-failed:${response.status}`)
  }
  const body = (await response.json()) as { items?: LibraryCourseResource[] }
  if (!Array.isArray(body.items)) {
    return []
  }
  return body.items.filter(
    (item) => typeof item.id === 'string' && typeof item.share_path === 'string'
  )
}

export async function saveLibraryCourseResource(input: {
  file: File
  title?: string
  workspace?: boolean
  signal?: AbortSignal
}): Promise<LibraryCourseResource | null> {
  const formData = new FormData()
  formData.append('file', input.file, input.file.name)
  if (input.workspace) formData.append('workspace', 'true')
  if (input.title) {
    formData.append('title', input.title)
  }
  const response = await apiUpload('/api/my-library/course-resources', formData, {
    signal: input.signal,
  })
  if (!response.ok) {
    return null
  }
  return (await response.json()) as LibraryCourseResource
}

export async function saveLibraryCourseUpload(
  source: CoursePackEntry[]
): Promise<LibraryCourseResource | null> {
  const prepared = await prepareCourseUpload(source)
  return saveLibraryCourseResource({ file: prepared.file, title: prepared.title })
}

export async function replaceLibraryCourseResource(
  resourceId: string,
  file: File
): Promise<LibraryCourseResource | null> {
  const formData = new FormData()
  formData.append('file', file, file.name)
  const response = await apiUpload(
    `/api/my-library/course-resources/${resourceId}/replace`,
    formData
  )
  if (!response.ok) {
    return null
  }
  return (await response.json()) as LibraryCourseResource
}

export async function replaceLibraryCourseUpload(
  resourceId: string,
  source: CoursePackEntry[]
): Promise<LibraryCourseResource | null> {
  const prepared = await prepareCourseUpload(source)
  return replaceLibraryCourseResource(resourceId, prepared.file)
}

export async function renameLibraryCourseResource(
  resourceId: string,
  title: string
): Promise<LibraryCourseResource | null> {
  const response = await authFetch(`/api/my-library/course-resources/${resourceId}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title }),
  })
  if (!response.ok) {
    return null
  }
  return (await response.json()) as LibraryCourseResource
}

export async function updateLibraryCourseResourceShare(
  resourceId: string,
  input: { share_expires_at: string | null; share_max_viewers: number | null }
): Promise<LibraryCourseResource | null> {
  const response = await authFetch(`/api/my-library/course-resources/${resourceId}/share`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(input),
  })
  if (!response.ok) {
    return null
  }
  return (await response.json()) as LibraryCourseResource
}

export async function deleteLibraryCourseResource(resourceId: string): Promise<boolean> {
  const response = await authFetch(`/api/my-library/course-resources/${resourceId}`, {
    method: 'DELETE',
  })
  return response.ok
}

export function openLibraryCourseResource(sharePath: string): void {
  window.location.assign(courseResourceShareUrl(sharePath))
}

export async function copyLibraryCourseResourceLink(sharePath: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(courseResourceShareUrl(sharePath))
    return true
  } catch {
    return false
  }
}
