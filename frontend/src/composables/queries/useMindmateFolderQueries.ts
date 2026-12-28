/**
 * MindMate archive folders. Conversations stay in Dify; membership is local.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'

import { useAuthStore } from '@/stores/auth'
import { authFetch } from '@/utils/api'
import {
  DEFAULT_LIBRARY_FOLDER_STYLE,
  type LibraryFolderStyle,
  normalizeFolderStyle,
} from '@/utils/libraryFolderStyle'

import { difyKeys } from './difyKeys'

export interface MindmateFolder {
  id: string
  name: string
  style: LibraryFolderStyle
  sort_order: number
  conversation_count: number
}

export interface MindmateFolderAssignment {
  conversation_id: string
  folder_id: string
}

export interface MindmateFolderSnapshot {
  folders: MindmateFolder[]
  assignments: MindmateFolderAssignment[]
}

export interface MindmateFolderCreatePayload {
  name: string
  style?: LibraryFolderStyle
}

function handle401(message?: string): void {
  const authStore = useAuthStore()
  authStore.handleTokenExpired(message || '您的登录已过期，请重新登录')
}

async function parseJson(response: Response): Promise<Record<string, unknown>> {
  const body: unknown = await response.json()
  if (!body || typeof body !== 'object') return {}
  return body as Record<string, unknown>
}

function asFolder(row: unknown): MindmateFolder | null {
  if (!row || typeof row !== 'object') return null
  const item = row as Record<string, unknown>
  if (typeof item.id !== 'string' || typeof item.name !== 'string') return null
  return {
    id: item.id,
    name: item.name,
    style: normalizeFolderStyle(item.style),
    sort_order: typeof item.sort_order === 'number' ? item.sort_order : 0,
    conversation_count: typeof item.conversation_count === 'number' ? item.conversation_count : 0,
  }
}

function asAssignment(row: unknown): MindmateFolderAssignment | null {
  if (!row || typeof row !== 'object') return null
  const item = row as Record<string, unknown>
  if (typeof item.conversation_id !== 'string' || typeof item.folder_id !== 'string') return null
  return { conversation_id: item.conversation_id, folder_id: item.folder_id }
}

async function fetchMindmateFolders(): Promise<MindmateFolderSnapshot> {
  const response = await authFetch('/api/my-library/folders')
  if (!response.ok) {
    if (response.status === 401) handle401()
    throw new Error('Failed to fetch MindMate folders')
  }
  const result = await parseJson(response)
  const folders = Array.isArray(result.folders)
    ? result.folders.map(asFolder).filter((folder): folder is MindmateFolder => folder !== null)
    : []
  const assignments = Array.isArray(result.assignments)
    ? result.assignments
        .map(asAssignment)
        .filter((row): row is MindmateFolderAssignment => row !== null)
    : []
  return { folders, assignments }
}

async function createMindmateFolder(
  name: string,
  style: LibraryFolderStyle = DEFAULT_LIBRARY_FOLDER_STYLE
): Promise<MindmateFolder> {
  const response = await authFetch('/api/my-library/folders', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name, style: normalizeFolderStyle(style) }),
  })
  if (!response.ok) {
    if (response.status === 401) handle401()
    throw new Error('Failed to create folder')
  }
  const created = asFolder(await parseJson(response))
  if (!created) throw new Error('Failed to create folder')
  return created
}

async function patchMindmateFolder(
  folderId: string,
  patch: { name?: string; style?: LibraryFolderStyle }
): Promise<void> {
  const body: { name?: string; style?: LibraryFolderStyle } = {}
  if (patch.name !== undefined) {
    body.name = patch.name
  }
  if (patch.style !== undefined) {
    body.style = normalizeFolderStyle(patch.style)
  }
  const response = await authFetch(`/api/my-library/folders/${folderId}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!response.ok) {
    if (response.status === 401) handle401()
    throw new Error('Failed to update folder')
  }
}

async function renameMindmateFolder(folderId: string, name: string): Promise<void> {
  await patchMindmateFolder(folderId, { name })
}

async function deleteMindmateFolder(folderId: string): Promise<void> {
  const response = await authFetch(`/api/my-library/folders/${folderId}`, {
    method: 'DELETE',
  })
  if (!response.ok) {
    if (response.status === 401) handle401()
    throw new Error('Failed to delete folder')
  }
}

async function moveMindmateConversation(
  conversationId: string,
  folderId: string | null
): Promise<void> {
  const response = await authFetch(
    `/api/my-library/folders/conversations/${encodeURIComponent(conversationId)}`,
    {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ folder_id: folderId }),
    }
  )
  if (!response.ok) {
    if (response.status === 401) handle401()
    throw new Error('Failed to move conversation')
  }
}

export function useMindmateFolders() {
  const authStore = useAuthStore()
  return useQuery({
    queryKey: difyKeys.mindmateFolders(),
    queryFn: fetchMindmateFolders,
    staleTime: 60 * 1000,
    enabled: !!authStore.user,
  })
}

export function useCreateMindmateFolder() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (payload: string | MindmateFolderCreatePayload) => {
      if (typeof payload === 'string') {
        return createMindmateFolder(payload)
      }
      return createMindmateFolder(payload.name, payload.style)
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: difyKeys.mindmateFolders() })
    },
  })
}

export function useRenameMindmateFolder() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ folderId, name }: { folderId: string; name: string }) =>
      renameMindmateFolder(folderId, name),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: difyKeys.mindmateFolders() })
    },
  })
}

export function useUpdateMindmateFolderStyle() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ folderId, style }: { folderId: string; style: LibraryFolderStyle }) =>
      patchMindmateFolder(folderId, { style }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: difyKeys.mindmateFolders() })
    },
  })
}

export function useDeleteMindmateFolder() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (folderId: string) => deleteMindmateFolder(folderId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: difyKeys.mindmateFolders() })
    },
  })
}

export function useMoveMindmateConversation() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({
      conversationId,
      folderId,
    }: {
      conversationId: string
      folderId: string | null
    }) => moveMindmateConversation(conversationId, folderId),
    onMutate: async ({ conversationId, folderId }) => {
      await queryClient.cancelQueries({ queryKey: difyKeys.mindmateFolders() })
      const previous = queryClient.getQueryData<MindmateFolderSnapshot>(difyKeys.mindmateFolders())
      if (previous) {
        const assignments = previous.assignments.filter(
          (row) => row.conversation_id !== conversationId
        )
        if (folderId) {
          assignments.push({ conversation_id: conversationId, folder_id: folderId })
        }
        queryClient.setQueryData<MindmateFolderSnapshot>(difyKeys.mindmateFolders(), {
          ...previous,
          assignments,
        })
      }
      return { previous }
    },
    onError: (_error, _vars, context) => {
      if (context?.previous) {
        queryClient.setQueryData(difyKeys.mindmateFolders(), context.previous)
      }
    },
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: difyKeys.mindmateFolders() })
    },
  })
}
