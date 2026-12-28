import { apiRequestJson } from '@/utils/apiClient'
import { validRange } from '@/utils/clipEditor'
import type { ClipLessonDetail, ClipSlice } from '@/utils/clipTeachingApi'

/** Store only the user's cut list. A replacement recording invalidates the old time ranges. */
export function clipDraftKey(userId: string | undefined, lesson: ClipLessonDetail): string {
  if (!userId || lesson.can_manage) return ''
  return `mg:clip-draft:${userId}:${lesson.organization_id}:${lesson.id}`
}

function validSlices(slices: unknown, duration: number): slices is ClipSlice[] {
  if (!Array.isArray(slices) || !slices.length || slices.length > 500) return false
  const ids = new Set<string>()
  for (const slice of slices) {
    if (
      typeof slice?.id !== 'string' ||
      !slice.id ||
      ids.has(slice.id) ||
      typeof slice.title !== 'string' ||
      !slice.title.trim() ||
      !validRange(slice.start_ms, slice.end_ms, duration)
    )
      return false
    ids.add(slice.id)
  }
  return true
}

export function readClipDraft(key: string, lesson: ClipLessonDetail): ClipSlice[] | undefined {
  if (!key) return
  try {
    const raw = localStorage.getItem(key)
    if (!raw) return
    const stored = JSON.parse(raw)
    if (stored?.sourceVersion !== lesson.source_version) return
    if (validSlices(stored.slices, lesson.duration_ms ?? 0)) return stored.slices
  } catch {
    // A restricted browser or corrupted draft must not block the shared lesson.
    return
  }
}

export function saveClipDraft(key: string, sourceVersion: number, slices: ClipSlice[]): boolean {
  if (!key) return false
  try {
    localStorage.setItem(key, JSON.stringify({ sourceVersion, slices }))
    return true
  } catch {
    return false
  }
}

interface CloudDraft {
  source_version: number
  slices: ClipSlice[]
}

export async function fetchCloudDraft(
  lesson: ClipLessonDetail,
  signal: AbortSignal
): Promise<ClipSlice[] | undefined> {
  const { id, source_version: version, duration_ms: duration } = lesson
  const result = await apiRequestJson<CloudDraft>(
    `/api/clip-teaching/${id}/draft?source_version=${version}`,
    { signal, cache: 'no-store' }
  )
  if (result.source_version !== version) throw new Error('source_changed')
  if (Array.isArray(result.slices) && !result.slices.length) return
  if (!validSlices(result.slices, duration ?? 0)) throw new Error('draft_invalid')
  return result.slices
}

export async function saveCloudDraft(
  lesson: ClipLessonDetail,
  slices: ClipSlice[],
  signal: AbortSignal
): Promise<ClipSlice[]> {
  const { id, source_version: version, duration_ms: duration } = lesson
  const result = await apiRequestJson<CloudDraft>(`/api/clip-teaching/${id}/draft`, {
    method: 'PUT',
    body: JSON.stringify({ source_version: version, slices }),
    signal,
  })
  if (result.source_version !== version) throw new Error('source_changed')
  if (!validSlices(result.slices, duration ?? 0)) throw new Error('draft_invalid')
  return result.slices
}
