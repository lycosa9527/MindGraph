/**
 * Extract readable text and diagram images from a saved Word learning sheet.
 */
import { gunzipSync, unzipSync } from 'fflate'

import { officePlainTextFromBytes } from '@/utils/officePlainText'

const MEDIA_MIME: Record<string, string> = {
  png: 'image/png',
  jpg: 'image/jpeg',
  jpeg: 'image/jpeg',
  gif: 'image/gif',
  webp: 'image/webp',
  bmp: 'image/bmp',
}

export type LearningSheetDocxPreview = {
  lines: string[]
  images: Blob[]
}

function mimeFromImageBytes(name: string, bytes: Uint8Array): string | null {
  if (bytes.length >= 8 && bytes[0] === 0x89 && bytes[1] === 0x50 && bytes[2] === 0x4e) {
    return 'image/png'
  }
  if (bytes.length >= 3 && bytes[0] === 0xff && bytes[1] === 0xd8 && bytes[2] === 0xff) {
    return 'image/jpeg'
  }
  if (bytes.length >= 6 && bytes[0] === 0x47 && bytes[1] === 0x49 && bytes[2] === 0x46) {
    return 'image/gif'
  }
  if (
    bytes.length >= 12 &&
    bytes[0] === 0x52 &&
    bytes[1] === 0x49 &&
    bytes[8] === 0x57 &&
    bytes[9] === 0x45
  ) {
    return 'image/webp'
  }
  const extension = name.split('.').pop()?.toLowerCase() ?? ''
  return MEDIA_MIME[extension] ?? null
}

export function previewLearningSheetDocx(bytes: Uint8Array): LearningSheetDocxPreview {
  const lines = officePlainTextFromBytes('sheet.docx', bytes)
    .split('\n')
    .map((line) => line.trim())
    .filter((line) => line.length > 0)
  if (bytes.byteLength < 4 || bytes[0] !== 0x50 || bytes[1] !== 0x4b) {
    return { lines, images: [] }
  }
  let files: Record<string, Uint8Array>
  try {
    files = unzipSync(bytes)
  } catch {
    return { lines, images: [] }
  }
  const images: Blob[] = []
  const names = Object.keys(files)
    .filter((name) => name.startsWith('word/media/'))
    .sort()
  for (const name of names) {
    const payload = files[name]
    if (!payload) {
      continue
    }
    const mime = mimeFromImageBytes(name, payload)
    if (!mime) {
      continue
    }
    images.push(new Blob([payload.slice()], { type: mime }))
  }
  return { lines, images }
}

export function maybeGunzipLearningSheetBytes(bytes: Uint8Array): Uint8Array {
  if (bytes.byteLength >= 2 && bytes[0] === 0x1f && bytes[1] === 0x8b) {
    return gunzipSync(bytes)
  }
  return bytes
}

export function learningSheetPdfBytesLookValid(bytes: Uint8Array): boolean {
  if (bytes.byteLength < 5) {
    return false
  }
  return String.fromCharCode(...bytes.subarray(0, 5)) === '%PDF-'
}
