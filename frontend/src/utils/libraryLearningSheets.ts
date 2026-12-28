/**
 * My library learning-sheet files saved from canvas export.
 */
import { authFetch } from '@/utils/api'
import { apiUpload } from '@/utils/apiClient'
import { deliverCanvasExportFile } from '@/utils/deliverExportFile'
import { beginExportSavePrompt, clearPendingExportSave } from '@/utils/exportSavePicker'
import { notifyCanvasExportDelivered } from '@/utils/notifyCanvasExportDelivered'

export type LibraryLearningSheetFormat = 'pdf' | 'docx'

export interface LibraryLearningSheet {
  id: string
  title: string
  filename: string
  file_format: LibraryLearningSheetFormat
  byte_size: number
  diagram_id: string | null
  created_at: string
  updated_at: string
}

export function isLibraryLearningSheetFormat(value: string): value is LibraryLearningSheetFormat {
  return value === 'pdf' || value === 'docx'
}

export async function listLibraryLearningSheets(): Promise<LibraryLearningSheet[]> {
  const response = await authFetch('/api/my-library/learning-sheets')
  if (!response.ok) {
    throw new Error(`list-failed:${response.status}`)
  }
  const body = (await response.json()) as { sheets?: LibraryLearningSheet[] }
  if (!Array.isArray(body.sheets)) {
    return []
  }
  return body.sheets.filter((sheet) => isLibraryLearningSheetFormat(sheet.file_format))
}

export async function saveLibraryLearningSheet(input: {
  blob: Blob
  filename: string
  title: string
  diagramId?: string | null
}): Promise<string | null> {
  const formData = new FormData()
  formData.append('file', input.blob, input.filename)
  formData.append('title', input.title)
  if (input.diagramId) {
    formData.append('diagram_id', input.diagramId)
  }
  const response = await apiUpload('/api/my-library/learning-sheets', formData)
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

export async function fetchLibraryLearningSheetBlob(sheetId: string): Promise<Blob | null> {
  const response = await authFetch(`/api/my-library/learning-sheets/${sheetId}/file`)
  if (!response.ok) {
    return null
  }
  return response.blob()
}

export async function downloadLibraryLearningSheet(
  sheet: LibraryLearningSheet
): Promise<'ok' | 'cancelled' | 'failed'> {
  const prepared = await beginExportSavePrompt(sheet.filename)
  if (prepared === 'cancelled') {
    return 'cancelled'
  }
  try {
    const blob = await fetchLibraryLearningSheetBlob(sheet.id)
    if (!blob) {
      return 'failed'
    }
    const result = await deliverCanvasExportFile(blob, sheet.filename)
    if (result === 'cancelled') {
      return 'cancelled'
    }
    notifyCanvasExportDelivered(result)
    return 'ok'
  } finally {
    clearPendingExportSave()
  }
}

export async function deleteLibraryLearningSheet(sheetId: string): Promise<boolean> {
  const response = await authFetch(`/api/my-library/learning-sheets/${sheetId}`, {
    method: 'DELETE',
  })
  return response.ok
}
