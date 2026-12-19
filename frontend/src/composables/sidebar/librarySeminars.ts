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

interface HostedSeminarRow {
  session_id?: string
  title?: string
  code?: string
  started_at?: string | null
  owner_user_id?: number
  visibility?: string | null
  cross_school?: boolean
}

interface TranscriptMessage {
  role?: string
  sender_user_id?: number | null
  username?: string | null
  created_at?: string | null
}

interface GroupMemberItem {
  id?: number
  name?: string
  pending?: boolean
}

function seminarIsLive(row: LibrarySeminarRow): boolean {
  return row.live === true || !row.ended_at
}

function hasMembers(row: LibrarySeminarRow): boolean {
  return Array.isArray(row.members) && row.members.length > 0
}

/** Unique speakers from a saved transcript, host first when that person spoke. */
export function membersFromTranscript(
  ownerUserId: number,
  messages: TranscriptMessage[]
): LibrarySeminarMember[] {
  const byId = new Map<number, LibrarySeminarMember>()
  for (const message of messages) {
    if (message.role !== 'user') {
      continue
    }
    const userId = Number(message.sender_user_id)
    if (!Number.isFinite(userId) || userId <= 0 || byId.has(userId)) {
      continue
    }
    const name = String(message.username || '').trim() || `User ${userId}`
    byId.set(userId, { user_id: userId, name })
  }
  const members = [...byId.values()]
  if (ownerUserId <= 0) {
    return members
  }
  const ownerIndex = members.findIndex((member) => member.user_id === ownerUserId)
  if (ownerIndex <= 0) {
    return members
  }
  const owner = members[ownerIndex]
  if (!owner) {
    return members
  }
  return [owner, ...members.filter((member) => member.user_id !== ownerUserId)]
}

function lastTranscriptTime(messages: TranscriptMessage[]): string | null {
  for (let index = messages.length - 1; index >= 0; index -= 1) {
    const stamp = messages[index]?.created_at
    if (typeof stamp === 'string' && stamp.trim()) {
      return stamp
    }
  }
  return null
}

async function loadGroupMembers(sessionId: string): Promise<LibrarySeminarMember[] | null> {
  try {
    const params = new URLSearchParams({ session_id: sessionId, limit: '200', offset: '0' })
    const response = await authFetch(`/api/mindmate/seminar/group-members?${params}`)
    if (!response.ok) {
      return null
    }
    const data = (await response.json()) as { items?: GroupMemberItem[] }
    const members = (data.items ?? [])
      .filter((item) => item.pending !== true)
      .map((item) => {
        const userId = Number(item.id)
        if (!Number.isFinite(userId) || userId <= 0) {
          return null
        }
        return {
          user_id: userId,
          name: String(item.name || '').trim() || `User ${userId}`,
        }
      })
      .filter((row): row is LibrarySeminarMember => row != null)
    return members.length > 0 ? members : null
  } catch {
    return null
  }
}

async function loadLibraryDetail(sessionId: string): Promise<{
  members: LibrarySeminarMember[]
  lastMessageAt: string | null
} | null> {
  try {
    const response = await authFetch(
      `/api/mindmate/seminar/my/library/${encodeURIComponent(sessionId)}`
    )
    if (!response.ok) {
      return null
    }
    const data = (await response.json()) as {
      messages?: TranscriptMessage[]
      owner_user_id?: number
    }
    const messages = Array.isArray(data.messages) ? data.messages : []
    return {
      members: membersFromTranscript(Number(data.owner_user_id) || 0, messages),
      lastMessageAt: lastTranscriptTime(messages),
    }
  } catch {
    return null
  }
}

async function fillSeminarCard(row: LibrarySeminarRow): Promise<LibrarySeminarRow> {
  if (hasMembers(row) && row.last_message_at) {
    return row
  }
  let members = hasMembers(row) ? row.members : undefined
  let lastMessageAt = row.last_message_at ?? null
  if (!members && seminarIsLive(row)) {
    members = (await loadGroupMembers(row.session_id)) ?? undefined
  }
  if (!members || !lastMessageAt) {
    const detail = await loadLibraryDetail(row.session_id)
    if (detail) {
      if (!members && detail.members.length > 0) {
        members = detail.members
      }
      if (!lastMessageAt && detail.lastMessageAt) {
        lastMessageAt = detail.lastMessageAt
      }
    }
  }
  return {
    ...row,
    members,
    last_message_at: lastMessageAt,
  }
}

async function mergeHostedSeminars(
  listed: LibrarySeminarRow[],
  currentUserId: number
): Promise<LibrarySeminarRow[]> {
  const byId = new Map(listed.map((row) => [row.session_id, row]))
  try {
    const response = await authFetch('/api/mindmate/seminar/my/hosted')
    if (!response.ok) {
      return listed
    }
    const data = (await response.json()) as {
      sessions?: HostedSeminarRow[]
      session?: HostedSeminarRow | null
    }
    const hosted = Array.isArray(data.sessions) ? data.sessions : data.session ? [data.session] : []
    for (const row of hosted) {
      const sessionId = (row.session_id || '').trim()
      if (!sessionId || byId.has(sessionId)) {
        continue
      }
      byId.set(sessionId, {
        session_id: sessionId,
        title: row.title || '',
        code: row.code,
        live: true,
        started_at: row.started_at,
        ended_at: null,
        owned: row.owner_user_id == null || row.owner_user_id === currentUserId,
        visibility: row.visibility,
        cross_school: row.cross_school === true || row.visibility === 'network',
      })
    }
  } catch {
    return listed
  }
  return [...byId.values()]
}

/** Load saved and live seminars for the current account. */
export async function fetchLibrarySeminars(currentUserId: number): Promise<LibrarySeminarRow[]> {
  let listed: LibrarySeminarRow[] = []
  let libraryFailed = false
  try {
    const response = await authFetch('/api/mindmate/seminar/my/library')
    if (!response.ok) {
      libraryFailed = true
    } else {
      const data = (await response.json()) as { seminars?: LibrarySeminarRow[] }
      listed = Array.isArray(data.seminars) ? data.seminars : []
    }
  } catch {
    libraryFailed = true
  }
  const merged = await mergeHostedSeminars(listed, currentUserId)
  if (libraryFailed && merged.length === 0) {
    throw new Error('Failed to fetch saved seminars')
  }
  return Promise.all(merged.map((row) => fillSeminarCard(row)))
}
