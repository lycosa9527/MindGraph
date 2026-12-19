/**
 * My library learning-sheet files saved from canvas export.
 */
import { authFetch } from '@/utils/api'
import { apiUpload } from '@/utils/apiClient'
import { deliverExportFile } from '@/utils/deliverExportFile'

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
  const response = await authFetch('/api/library-learning-sheets')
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
}): Promise<boolean> {
  const formData = new FormData()
  formData.append('file', input.blob, input.filename)
  formData.append('title', input.title)
  if (input.diagramId) {
    formData.append('diagram_id', input.diagramId)
  }
  const response = await apiUpload('/api/library-learning-sheets', formData)
  return response.ok
}

export async function fetchLibraryLearningSheetBlob(sheetId: string): Promise<Blob | null> {
  const response = await authFetch(`/api/library-learning-sheets/${sheetId}/file`)
  if (!response.ok) {
    return null
  }
  return response.blob()
}

export async function downloadLibraryLearningSheet(sheet: LibraryLearningSheet): Promise<boolean> {
  const blob = await fetchLibraryLearningSheetBlob(sheet.id)
  if (!blob) {
    return false
  }
  const result = await deliverExportFile(blob, sheet.filename)
  return result !== 'cancelled'
}

export async function deleteLibraryLearningSheet(sheetId: string): Promise<boolean> {
  const response = await authFetch(`/api/library-learning-sheets/${sheetId}`, {
    method: 'DELETE',
  })
  return response.ok
}
