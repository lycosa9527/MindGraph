/**
 * My library AI course resources: WorkBuddy zip or HTML sites.
 */
import { authFetch } from '@/utils/api'
import { apiUpload } from '@/utils/apiClient'

export interface LibraryCourseResource {
  id: string
  title: string
  filename: string
  byte_size: number
  share_token: string
  share_path: string
  created_at: string
  updated_at: string
}

export function courseResourceShareUrl(
  sharePath: string,
  origin: string = window.location.origin
): string {
  const path = sharePath.startsWith('/') ? sharePath : `/${sharePath}`
  return `${origin.replace(/\/$/, '')}${path}`
}

export async function listLibraryCourseResources(): Promise<LibraryCourseResource[]> {
  const response = await authFetch('/api/library-course-resources')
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
}): Promise<LibraryCourseResource | null> {
  const formData = new FormData()
  formData.append('file', input.file, input.file.name)
  if (input.title) {
    formData.append('title', input.title)
  }
  const response = await apiUpload('/api/library-course-resources', formData)
  if (!response.ok) {
    return null
  }
  return (await response.json()) as LibraryCourseResource
}

export async function replaceLibraryCourseResource(
  resourceId: string,
  file: File
): Promise<LibraryCourseResource | null> {
  const formData = new FormData()
  formData.append('file', file, file.name)
  const response = await apiUpload(`/api/library-course-resources/${resourceId}/replace`, formData)
  if (!response.ok) {
    return null
  }
  return (await response.json()) as LibraryCourseResource
}

export async function renameLibraryCourseResource(
  resourceId: string,
  title: string
): Promise<LibraryCourseResource | null> {
  const response = await authFetch(`/api/library-course-resources/${resourceId}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title }),
  })
  if (!response.ok) {
    return null
  }
  return (await response.json()) as LibraryCourseResource
}

export async function deleteLibraryCourseResource(resourceId: string): Promise<boolean> {
  const response = await authFetch(`/api/library-course-resources/${resourceId}`, {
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
