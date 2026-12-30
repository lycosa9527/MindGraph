/**
 * My library teaching-design files archived from MindMate replies.
 */
import { authFetch } from '@/utils/api'
import { deliverCanvasExportFile } from '@/utils/deliverExportFile'
import { beginExportSavePrompt, clearPendingExportSave } from '@/utils/exportSavePicker'
import { notifyCanvasExportDelivered } from '@/utils/notifyCanvasExportDelivered'

export const MINDMATE_LIBRARY_TEACHING_DESIGNS_CHANGED_EVENT =
  'mindmate-library-teaching-designs-changed'

export interface LibraryTeachingDesign {
  id: string
  title: string
  filename: string
  file_format: 'docx'
  byte_size: number
  conversation_id: string | null
  message_id: string | null
  created_at: string
  updated_at: string
}

export function notifyMindmateLibraryTeachingDesignsChanged(): void {
  window.dispatchEvent(new Event(MINDMATE_LIBRARY_TEACHING_DESIGNS_CHANGED_EVENT))
}

export async function listLibraryTeachingDesigns(): Promise<LibraryTeachingDesign[]> {
  const response = await authFetch('/api/library-teaching-designs')
  if (!response.ok) {
    throw new Error(`list-failed:${response.status}`)
  }
  const body = (await response.json()) as { designs?: LibraryTeachingDesign[] }
  if (!Array.isArray(body.designs)) {
    return []
  }
  return body.designs.filter((design) => design.file_format === 'docx')
}

export async function archiveLibraryTeachingDesign(input: {
  assistantMarkdown: string
  replyKind?: string
  userPrompt?: string
  conversationId?: string | null
  messageId?: string | null
}): Promise<LibraryTeachingDesign | null> {
  const response = await authFetch('/api/library-teaching-designs', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      assistant_markdown: input.assistantMarkdown,
      reply_kind: input.replyKind || undefined,
      user_prompt: input.userPrompt || undefined,
      conversation_id: input.conversationId || undefined,
      message_id: input.messageId || undefined,
    }),
  })
  if (!response.ok) {
    return null
  }
  try {
    const body = (await response.json()) as LibraryTeachingDesign
    return typeof body.id === 'string' && body.id.trim() ? body : null
  } catch {
    return null
  }
}

export async function fetchLibraryTeachingDesignBlob(designId: string): Promise<Blob | null> {
  const response = await authFetch(`/api/library-teaching-designs/${designId}/file`)
  if (!response.ok) {
    return null
  }
  return response.blob()
}

export async function downloadLibraryTeachingDesign(
  design: LibraryTeachingDesign
): Promise<'ok' | 'cancelled' | 'failed'> {
  const prepared = await beginExportSavePrompt(design.filename)
  if (prepared === 'cancelled') {
    return 'cancelled'
  }
  try {
    const blob = await fetchLibraryTeachingDesignBlob(design.id)
    if (!blob) {
      return 'failed'
    }
    const result = await deliverCanvasExportFile(blob, design.filename)
    if (result === 'cancelled') {
      return 'cancelled'
    }
    notifyCanvasExportDelivered(result)
    return 'ok'
  } finally {
    clearPendingExportSave()
  }
}

export async function renameLibraryTeachingDesign(
  designId: string,
  title: string
): Promise<boolean> {
  const response = await authFetch(`/api/library-teaching-designs/${designId}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title }),
  })
  return response.ok
}

export async function deleteLibraryTeachingDesign(designId: string): Promise<boolean> {
  const response = await authFetch(`/api/library-teaching-designs/${designId}`, {
    method: 'DELETE',
  })
  return response.ok
}
