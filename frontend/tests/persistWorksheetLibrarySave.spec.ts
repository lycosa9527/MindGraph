import { createPinia, setActivePinia } from 'pinia'

import { beforeEach, describe, expect, it, vi } from 'vitest'

import { DEFAULT_CANVAS_WORKSHEET_TEXT_OPTIONS } from '@/config/canvasWorksheetText'
import {
  persistWorksheetLibrarySave,
  worksheetLibrarySaveMode,
} from '@/utils/persistWorksheetLibrarySave'

const saveLibraryLearningSheet = vi.hoisted(() => vi.fn())
const deleteLibraryLearningSheet = vi.hoisted(() => vi.fn())

vi.mock('@/utils/libraryLearningSheets', () => ({
  saveLibraryLearningSheet,
  deleteLibraryLearningSheet,
}))

vi.mock('@/stores/savedDiagrams', () => ({
  useSavedDiagramsStore: () => ({ activeDiagramId: 'diagram-1' }),
}))

const worksheetOptions = {
  colorMode: 'color' as const,
  layout: 'landscape' as const,
  answerMode: 'exclude' as const,
  worksheetText: DEFAULT_CANVAS_WORKSHEET_TEXT_OPTIONS,
}

describe('worksheetLibrarySaveMode', () => {
  it('saves after a worksheet export and skips a plain PDF', () => {
    expect(worksheetLibrarySaveMode(undefined)).toBeNull()
    expect(
      worksheetLibrarySaveMode({
        colorMode: 'color',
        layout: 'landscape',
        answerMode: 'exclude',
      })
    ).toBeNull()
    expect(worksheetLibrarySaveMode(worksheetOptions)).toBe('also')
    expect(
      worksheetLibrarySaveMode({
        colorMode: 'color',
        layout: 'landscape',
        answerMode: 'exclude',
        librarySave: 'only',
      })
    ).toBe('only')
  })
})

describe('persistWorksheetLibrarySave', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    saveLibraryLearningSheet.mockReset()
    deleteLibraryLearningSheet.mockReset()
    saveLibraryLearningSheet.mockResolvedValue('sheet-1')
    deleteLibraryLearningSheet.mockResolvedValue(true)
  })

  it('stores both the PDF and the DOCX for a worksheet export', async () => {
    saveLibraryLearningSheet.mockResolvedValueOnce('pdf-1').mockResolvedValueOnce('docx-1')
    const pdf = new Blob(['%PDF-1.4'], { type: 'application/pdf' })
    const docx = new Blob(['PK'], {
      type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    })
    const result = await persistWorksheetLibrarySave(
      [
        { blob: pdf, filename: 'sheet.pdf' },
        { blob: docx, filename: 'sheet.docx' },
      ],
      '光合作用',
      worksheetOptions
    )
    expect(result).toBe('saved')
    expect(saveLibraryLearningSheet).toHaveBeenCalledTimes(2)
    expect(deleteLibraryLearningSheet).not.toHaveBeenCalled()
    expect(saveLibraryLearningSheet).toHaveBeenNthCalledWith(1, {
      blob: pdf,
      filename: 'sheet.pdf',
      title: '光合作用',
      diagramId: 'diagram-1',
    })
    expect(saveLibraryLearningSheet).toHaveBeenNthCalledWith(2, {
      blob: docx,
      filename: 'sheet.docx',
      title: '光合作用',
      diagramId: 'diagram-1',
    })
  })

  it('refuses a worksheet save that is missing the companion file', async () => {
    const result = await persistWorksheetLibrarySave(
      [{ blob: new Blob(['%PDF-1.4']), filename: 'sheet.pdf' }],
      '光合作用',
      worksheetOptions
    )
    expect(result).toBe('failed')
    expect(saveLibraryLearningSheet).not.toHaveBeenCalled()
  })

  it('stores only the PDF when saving to the library', async () => {
    const pdf = new Blob(['%PDF-1.4'], { type: 'application/pdf' })
    const result = await persistWorksheetLibrarySave(
      [{ blob: pdf, filename: 'sheet.pdf' }],
      '光合作用',
      { ...worksheetOptions, librarySave: 'only' }
    )
    expect(result).toBe('saved')
    expect(saveLibraryLearningSheet).toHaveBeenCalledTimes(1)
    expect(saveLibraryLearningSheet).toHaveBeenCalledWith({
      blob: pdf,
      filename: 'sheet.pdf',
      title: '光合作用',
      diagramId: 'diagram-1',
    })
  })

  it('rolls back the PDF when the DOCX fails to save', async () => {
    saveLibraryLearningSheet.mockResolvedValueOnce('pdf-1').mockResolvedValueOnce(null)
    const result = await persistWorksheetLibrarySave(
      [
        { blob: new Blob(['%PDF-1.4']), filename: 'sheet.pdf' },
        { blob: new Blob(['PK']), filename: 'sheet.docx' },
      ],
      '光合作用',
      worksheetOptions
    )
    expect(result).toBe('failed')
    expect(deleteLibraryLearningSheet).toHaveBeenCalledWith('pdf-1')
  })
})
