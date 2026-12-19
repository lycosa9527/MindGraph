/**
 * After a learning-sheet export, keep a copy in My library.
 */
import type { CanvasExportOptions } from '@/config/canvasExportOptions'
import { useSavedDiagramsStore } from '@/stores/savedDiagrams'
import { saveLibraryLearningSheet } from '@/utils/libraryLearningSheets'

export type WorksheetLibrarySaveResult = 'skipped' | 'saved' | 'failed'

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

export async function persistWorksheetLibrarySave(
  blob: Blob,
  filename: string,
  title: string,
  options: CanvasExportOptions | undefined
): Promise<WorksheetLibrarySaveResult> {
  if (!worksheetLibrarySaveMode(options)) {
    return 'skipped'
  }
  const savedDiagramsStore = useSavedDiagramsStore()
  try {
    const ok = await saveLibraryLearningSheet({
      blob,
      filename,
      title,
      diagramId: savedDiagramsStore.activeDiagramId,
    })
    return ok ? 'saved' : 'failed'
  } catch {
    return 'failed'
  }
}
