/**
 * Card meta for a saved learning-sheet PDF or DOCX.
 */
import type { LibraryLearningSheetFormat } from '@/utils/libraryLearningSheets'

function learningSheetFormatLabel(format: LibraryLearningSheetFormat): string {
  return format === 'docx' ? 'DOCX' : 'PDF'
}

export function learningSheetLibraryMeta(
  kindLabel: string,
  format: LibraryLearningSheetFormat,
  time: string
): string {
  const source = `${kindLabel} · ${learningSheetFormatLabel(format)}`
  return time ? `${source} | ${time}` : source
}
