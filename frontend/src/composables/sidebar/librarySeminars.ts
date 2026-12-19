/**
 * Seminars shown in My library and recent records, including live rooms.
 */
import { authFetch } from '@/utils/api'

export interface LibrarySeminarMember {
  user_id: number
  name: string
  avatar?: string | null
}

export interface LibrarySeminarRow {
  session_id: string
  title: string
  pinned?: boolean
  owned?: boolean
  code?: string | null
  live?: boolean
  visibility?: string | null
  cross_school?: boolean
  started_at?: string | null
  ended_at?: string | null
  library_saved_at?: string | null
  last_message_at?: string | null
  members?: LibrarySeminarMember[]
}

/** Load saved and live seminars for the current account. */
export async function fetchLibrarySeminars(): Promise<LibrarySeminarRow[]> {
  const response = await authFetch('/api/mindmate/seminar/my/library')
  if (!response.ok) {
    throw new Error('Failed to fetch saved seminars')
  }
  const data = (await response.json()) as { seminars?: LibrarySeminarRow[] }
  return Array.isArray(data.seminars) ? data.seminars : []
}
