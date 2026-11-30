/**
 * School-dashboard live seminar list and close.
 */
import { adminFetchJson } from './adminApi'

export interface SchoolSeminarRow {
  session_id: string
  code: string
  title: string
  owner_name: string
  visibility: string
  started_at: string
  participant_count: number
}

export interface SchoolSeminarsResponse {
  seminars: SchoolSeminarRow[]
  live_count: number
  org_live_count: number
  org_live_limit: number
}

function buildQuery(params: Record<string, string | number | undefined>): string {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined) {
      continue
    }
    search.set(key, String(value))
  }
  const qs = search.toString()
  return qs ? `?${qs}` : ''
}

export async function fetchAdminSchoolSeminars(
  organizationId: number,
  signal?: AbortSignal
): Promise<SchoolSeminarsResponse> {
  return adminFetchJson(
    `/api/auth/admin/stats/school/seminars${buildQuery({
      organization_id: organizationId,
    })}`,
    { signal }
  )
}

export async function closeAdminSchoolSeminar(
  organizationId: number,
  sessionId: string
): Promise<void> {
  await adminFetchJson(
    `/api/auth/admin/stats/school/seminars/${encodeURIComponent(sessionId)}/close${buildQuery({
      organization_id: organizationId,
    })}`,
    { method: 'POST' }
  )
}
