import { gzipSync, strToU8, zipSync } from 'fflate'
import { describe, expect, it } from 'vitest'

import {
  learningSheetPdfBytesLookValid,
  maybeGunzipLearningSheetBytes,
  previewLearningSheetDocx,
} from '@/utils/libraryLearningSheetPreview'

const PNG_1X1 = Uint8Array.from(
  atob(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=='
  ),
  (char) => char.charCodeAt(0)
)

function packDocx(documentXml: string, media?: Record<string, Uint8Array>): Uint8Array {
  const entries: Record<string, Uint8Array> = {
    'word/document.xml': strToU8(documentXml),
  }
  if (media) {
    for (const [name, bytes] of Object.entries(media)) {
      entries[name] = bytes
    }
  }
  return zipSync(entries)
}

describe('learningSheetPdfBytesLookValid', () => {
  it('accepts PDF magic bytes', () => {
    expect(learningSheetPdfBytesLookValid(new TextEncoder().encode('%PDF-1.4'))).toBe(true)
    expect(learningSheetPdfBytesLookValid(new TextEncoder().encode('not-pdf'))).toBe(false)
  })
})

describe('maybeGunzipLearningSheetBytes', () => {
  it('restores a gzip-wrapped PDF payload', () => {
    const pdf = new TextEncoder().encode('%PDF-1.4 learning-sheet')
    const compressed = gzipSync(pdf)
    expect(learningSheetPdfBytesLookValid(compressed)).toBe(false)
    expect(learningSheetPdfBytesLookValid(maybeGunzipLearningSheetBytes(compressed))).toBe(true)
  })
})

describe('previewLearningSheetDocx', () => {
  it('extracts document text and embedded diagram images', () => {
    const bytes = packDocx(
      '<w:document><w:p><w:r><w:t>呼吸 &amp; 作用</w:t></w:r></w:p></w:document>',
      { 'word/media/image1.png': PNG_1X1 }
    )
    const preview = previewLearningSheetDocx(bytes)
    expect(preview.lines).toEqual(['呼吸 & 作用'])
    expect(preview.images).toHaveLength(1)
    expect(preview.images[0]?.type).toBe('image/png')
  })
})
