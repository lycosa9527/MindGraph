import { describe, expect, it } from 'vitest'

import {
  libraryExportErrorKey,
  libraryExportSuccessKey,
  savedDiagramExportFilename,
  savedDiagramMgFilename,
} from '@/utils/exportSavedDiagram'

describe('savedDiagramMgFilename', () => {
  it('uses the diagram title and a date stamp', () => {
    const filename = savedDiagramMgFilename('光合作用', '未命名')
    expect(filename.startsWith('光合作用_')).toBe(true)
    expect(filename.endsWith('.mg')).toBe(true)
  })

  it('falls back when the title is blank and strips path characters', () => {
    expect(savedDiagramMgFilename('   ', '未命名').startsWith('未命名_')).toBe(true)
    expect(savedDiagramMgFilename('a/b:c', '未命名').startsWith('a-b-c_')).toBe(true)
  })
})

describe('savedDiagramExportFilename', () => {
  it('keeps the requested extension', () => {
    expect(savedDiagramExportFilename('光合作用', '未命名', 'png').endsWith('.png')).toBe(true)
    expect(savedDiagramExportFilename('光合作用', '未命名', 'pdf').endsWith('.pdf')).toBe(true)
  })
})

describe('library export notify keys', () => {
  it('maps each library format to the canvas export messages', () => {
    expect(libraryExportSuccessKey('png')).toBe('canvas.export.pngSuccess')
    expect(libraryExportErrorKey('svg')).toBe('canvas.export.svgError')
    expect(libraryExportSuccessKey('pdf_landscape')).toBe('canvas.export.pdfSuccess')
    expect(libraryExportErrorKey('mg')).toBe('canvas.export.jsonError')
  })
})
