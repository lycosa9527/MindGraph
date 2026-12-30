/**
 * MindMate conversation membership in 我的作品库.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'

import { useAuthStore } from '@/stores/auth'
import { authFetch } from '@/utils/api'

import { difyKeys } from './difyKeys'

export interface LibraryConversationSnapshot {
  ids: Set<string>
  backfilled: boolean
}

function parseSnapshot(payload: unknown): LibraryConversationSnapshot {
  const body = payload && typeof payload === 'object' ? (payload as Record<string, unknown>) : {}
  const ids = new Set<string>()
  if (Array.isArray(body.ids)) {
    for (const row of body.ids) {
      if (typeof row === 'string' && row.trim()) {
        ids.add(row.trim())
      }
    }
  }
  return { ids, backfilled: body.backfilled === true }
}

export async function fetchLibraryConversations(): Promise<LibraryConversationSnapshot> {
  const response = await authFetch('/api/my-library/conversations')
  if (!response.ok) {
    throw new Error('Failed to fetch library conversations')
  }
  return parseSnapshot(await response.json())
}

export async function saveLibraryConversation(conversationId: string): Promise<void> {
  const response = await authFetch(
    `/api/my-library/conversations/${encodeURIComponent(conversationId)}`,
    { method: 'PUT' }
  )
  if (!response.ok) {
    throw new Error('Failed to save conversation to library')
  }
}

export async function removeLibraryConversation(conversationId: string): Promise<void> {
  const response = await authFetch(
    `/api/my-library/conversations/${encodeURIComponent(conversationId)}`,
    { method: 'DELETE' }
  )
  if (!response.ok) {
    throw new Error('Failed to remove conversation from library')
  }
}

export function useLibraryConversations() {
  const authStore = useAuthStore()
  return useQuery({
    queryKey: difyKeys.libraryConversations(),
    queryFn: fetchLibraryConversations,
    staleTime: 60 * 1000,
    enabled: !!authStore.user,
  })
}

export function useSaveLibraryConversation() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: saveLibraryConversation,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: difyKeys.libraryConversations() })
    },
  })
}
