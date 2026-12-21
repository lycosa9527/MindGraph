/**
 * After a learning-sheet export, keep the PDF and DOCX copies in My library.
 */
import type { CanvasExportOptions } from '@/config/canvasExportOptions'
import { useSavedDiagramsStore } from '@/stores/savedDiagrams'
import { deleteLibraryLearningSheet, saveLibraryLearningSheet } from '@/utils/libraryLearningSheets'

export type WorksheetLibrarySaveResult = 'skipped' | 'saved' | 'failed'

export interface WorksheetLibraryFile {
  blob: Blob
  filename: string
}

export function worksheetLibrarySaveMode(
  options: CanvasExportOptions | undefined
): 'also' | 'only' | null {
  if (options?.librarySave === 'only') {
    return 'only'
  }
  if (options?.worksheetText) {
    return 'also'
  }
  return null
}

function hasPdfAndDocx(files: WorksheetLibraryFile[]): boolean {
  const names = files.map((file) => file.filename.toLowerCase())
  return names.some((name) => name.endsWith('.pdf')) && names.some((name) => name.endsWith('.docx'))
}

async function rollbackLibraryLearningSheets(sheetIds: string[]): Promise<void> {
  for (const sheetId of sheetIds) {
    await deleteLibraryLearningSheet(sheetId)
  }
}

export async function persistWorksheetLibrarySave(
  files: WorksheetLibraryFile[],
  title: string,
  options: CanvasExportOptions | undefined
): Promise<WorksheetLibrarySaveResult> {
  if (!worksheetLibrarySaveMode(options)) {
    return 'skipped'
  }
  if (files.length === 0) {
    return 'failed'
  }
  if (options?.worksheetText && !hasPdfAndDocx(files)) {
    return 'failed'
  }
  const savedDiagramsStore = useSavedDiagramsStore()
  const savedIds: string[] = []
  try {
    for (const file of files) {
      const sheetId = await saveLibraryLearningSheet({
        blob: file.blob,
        filename: file.filename,
        title,
        diagramId: savedDiagramsStore.activeDiagramId,
      })
      if (!sheetId) {
        await rollbackLibraryLearningSheets(savedIds)
        return 'failed'
      }
      savedIds.push(sheetId)
    }
    return 'saved'
  } catch {
    await rollbackLibraryLearningSheets(savedIds)
    return 'failed'
  }
}
