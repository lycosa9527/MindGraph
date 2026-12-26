/**
 * My library conversation excerpts saved from MindMate private chat.
 */
import { apiDelete, apiGet, apiPatch, apiPost } from '@/utils/apiClient'

export interface LibraryConversationClipMessage {
  role: 'user' | 'assistant'
  content: string
}

export interface LibraryConversationClip {
  id: string
  title: string
  message_count: number
  created_at: string
  updated_at: string
}

export interface LibraryConversationClipDetail extends LibraryConversationClip {
  messages: LibraryConversationClipMessage[]
}

export const MINDMATE_LIBRARY_CLIPS_CHANGED_EVENT = 'mindmate-library-clips-changed'

export function notifyMindmateLibraryClipsChanged(): void {
  if (typeof window === 'undefined') {
    return
  }
  window.dispatchEvent(new CustomEvent(MINDMATE_LIBRARY_CLIPS_CHANGED_EVENT))
}

function isClipMessage(value: unknown): value is LibraryConversationClipMessage {
  if (!value || typeof value !== 'object') {
    return false
  }
  const row = value as { role?: unknown; content?: unknown }
  return (row.role === 'user' || row.role === 'assistant') && typeof row.content === 'string'
}

function isClip(value: unknown): value is LibraryConversationClip {
  if (!value || typeof value !== 'object') {
    return false
  }
  const row = value as { id?: unknown; title?: unknown }
  return typeof row.id === 'string' && typeof row.title === 'string'
}

export async function listLibraryConversationClips(): Promise<LibraryConversationClip[]> {
  const response = await apiGet('/api/library-conversation-clips')
  if (!response.ok) {
    throw new Error(`list-failed:${response.status}`)
  }
  const body = (await response.json()) as { clips?: unknown }
  if (!Array.isArray(body.clips)) {
    return []
  }
  return body.clips.filter(isClip)
}

export async function saveLibraryConversationClip(input: {
  title: string
  messages: LibraryConversationClipMessage[]
}): Promise<string | null> {
  const response = await apiPost('/api/library-conversation-clips', input)
  if (!response.ok) {
    return null
  }
  try {
    const body = (await response.json()) as { id?: unknown }
    return typeof body.id === 'string' && body.id.trim() ? body.id : null
  } catch {
    return null
  }
}

export async function fetchLibraryConversationClip(
  clipId: string
): Promise<LibraryConversationClipDetail | null> {
  const response = await apiGet(`/api/library-conversation-clips/${clipId}`)
  if (!response.ok) {
    return null
  }
  const body = (await response.json()) as LibraryConversationClipDetail
  if (!isClip(body) || !Array.isArray(body.messages)) {
    return null
  }
  return {
    ...body,
    messages: body.messages.filter(isClipMessage),
  }
}

export async function renameLibraryConversationClip(
  clipId: string,
  title: string
): Promise<boolean> {
  const response = await apiPatch(`/api/library-conversation-clips/${clipId}`, { title })
  return response.ok
}

export async function deleteLibraryConversationClip(clipId: string): Promise<boolean> {
  const response = await apiDelete(`/api/library-conversation-clips/${clipId}`)
  return response.ok
}
