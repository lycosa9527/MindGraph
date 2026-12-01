/**
 * MindMate composer paperclip: images plus Word (.docx), PDF, and PowerPoint.
 * Legacy `.doc` is rejected with a convert-to-`.docx` warning.
 * Broader Dify types stay behind programmatic `allowDocuments` (Showcase).
 *
 * Chat `files[].type` must match ``services/dify/file_upload_types.py`` /
 * Dify ``file_factory._standardize_file_type`` (extension first, then MIME).
 */
import type { MindMateFile } from '@/stores/mindmateActiveThread'

const MB = 1024 * 1024

const DIFY_IMAGE_EXTENSIONS = new Set(['jpg', 'jpeg', 'png', 'webp', 'gif', 'svg'])
const DIFY_VIDEO_EXTENSIONS = new Set(['mp4', 'mov', 'mpeg', 'webm'])
const DIFY_AUDIO_EXTENSIONS = new Set(['mp3', 'm4a', 'wav', 'amr', 'mpga'])
const DIFY_DOCUMENT_EXTENSIONS = new Set([
  'txt',
  'markdown',
  'md',
  'mdx',
  'pdf',
  'html',
  'htm',
  'xlsx',
  'xls',
  'vtt',
  'properties',
  'doc',
  'docx',
  'csv',
  'eml',
  'msg',
  'ppt',
  'pptx',
  'xml',
  'epub',
  'odt',
])
const DIFY_GATEWAY_EXTRA_EXTENSIONS = new Set(['aac', 'mpg'])

export const DIFY_GATEWAY_UPLOAD_EXTENSIONS = new Set([
  ...DIFY_IMAGE_EXTENSIONS,
  ...DIFY_VIDEO_EXTENSIONS,
  ...DIFY_AUDIO_EXTENSIONS,
  ...DIFY_DOCUMENT_EXTENSIONS,
  ...DIFY_GATEWAY_EXTRA_EXTENSIONS,
])

const DIFY_CHAT_FILE_TYPES = new Set<MindMateFile['type']>([
  'image',
  'document',
  'audio',
  'video',
  'custom',
])

export const MINDMATE_COMPOSER_FILE_ACCEPT = [
  'image/*',
  '.docx',
  '.pdf',
  '.ppt',
  '.pptx',
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
  'application/pdf',
  'application/vnd.ms-powerpoint',
  'application/vnd.openxmlformats-officedocument.presentationml.presentation',
].join(',')

const LEGACY_DOC_MIME = 'application/msword'
const WORD_EXTENSIONS = new Set(['docx'])
const COMPOSER_DOCUMENT_EXTENSIONS = new Set(['docx', 'pdf', 'ppt', 'pptx'])

const WORD_MIME_TYPES = new Set([
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
])

const COMPOSER_DOCUMENT_MIME_TYPES = new Set([
  ...WORD_MIME_TYPES,
  'application/pdf',
  'application/vnd.ms-powerpoint',
  'application/vnd.openxmlformats-officedocument.presentationml.presentation',
])

export function fileExtensionFromName(filename: string): string {
  const trimmed = filename.trim()
  const dot = trimmed.lastIndexOf('.')
  if (dot <= 0 || dot === trimmed.length - 1) {
    return ''
  }
  return trimmed.slice(dot + 1).toLowerCase()
}

/** OLE Compound header shared by classic .doc, .ppt, and .xls. */
const OLE_COMPOUND_MAGIC = [0xd0, 0xcf, 0x11, 0xe0, 0xa1, 0xb1, 0x1a, 0xe1] as const

/** Legacy Word `.doc` (or `application/msword` with no `.docx` name). */
export function isMindmateLegacyDocFile(file: Pick<File, 'name' | 'type'>): boolean {
  const ext = fileExtensionFromName(file.name)
  if (ext === 'doc') {
    return true
  }
  if (ext === 'docx') {
    return false
  }
  return file.type.toLowerCase() === LEGACY_DOC_MIME
}

export async function isOleCompoundFile(file: Blob): Promise<boolean> {
  if (file.size < OLE_COMPOUND_MAGIC.length) {
    return false
  }
  const head = new Uint8Array(await file.slice(0, OLE_COMPOUND_MAGIC.length).arrayBuffer())
  return OLE_COMPOUND_MAGIC.every((byte, index) => head[index] === byte)
}

/**
 * Composer and Showcase uploads: `.doc` by name, or a `.doc` renamed to `.docx`.
 * `.ppt` is OLE too, so the byte check runs only for a `.docx` name.
 */
export async function isMindmateBlockedDocUpload(file: File): Promise<boolean> {
  if (isMindmateLegacyDocFile(file)) {
    return true
  }
  if (fileExtensionFromName(file.name) !== 'docx') {
    return false
  }
  return isOleCompoundFile(file)
}

export function isMindmateComposerWordFile(file: Pick<File, 'name' | 'type'>): boolean {
  if (WORD_EXTENSIONS.has(fileExtensionFromName(file.name))) {
    return true
  }
  return WORD_MIME_TYPES.has(file.type.toLowerCase())
}

export function isMindmateComposerDocumentFile(file: Pick<File, 'name' | 'type'>): boolean {
  if (COMPOSER_DOCUMENT_EXTENSIONS.has(fileExtensionFromName(file.name))) {
    return true
  }
  return COMPOSER_DOCUMENT_MIME_TYPES.has(file.type.toLowerCase())
}

export function isMindmateComposerImageFile(file: Pick<File, 'name' | 'type'>): boolean {
  if (DIFY_IMAGE_EXTENSIONS.has(fileExtensionFromName(file.name))) {
    return true
  }
  return file.type.toLowerCase().startsWith('image/')
}

export function isMindmateComposerUploadableFile(file: Pick<File, 'name' | 'type'>): boolean {
  return isMindmateComposerImageFile(file) || isMindmateComposerDocumentFile(file)
}

export function isDifyGatewayUploadableFile(file: Pick<File, 'name' | 'type'>): boolean {
  const ext = fileExtensionFromName(file.name)
  if (DIFY_GATEWAY_UPLOAD_EXTENSIONS.has(ext)) {
    return true
  }
  const mime = file.type.toLowerCase()
  return mime.startsWith('image/') || mime.startsWith('audio/') || mime.startsWith('video/')
}

export function difyUploadMaxBytes(filename: string): number {
  const ext = fileExtensionFromName(filename)
  if (DIFY_IMAGE_EXTENSIONS.has(ext)) {
    return 10 * MB
  }
  if (DIFY_VIDEO_EXTENSIONS.has(ext)) {
    return 100 * MB
  }
  if (DIFY_AUDIO_EXTENSIONS.has(ext)) {
    return 50 * MB
  }
  return 15 * MB
}

export function parseDifyUploadErrorDetail(payload: unknown): string {
  if (!payload || typeof payload !== 'object' || !('detail' in payload)) {
    return 'Upload failed'
  }
  const detail = (payload as { detail: unknown }).detail
  if (typeof detail === 'string' && detail.trim()) {
    return detail
  }
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0]
    if (first && typeof first === 'object' && 'msg' in first) {
      const msg = (first as { msg: unknown }).msg
      if (typeof msg === 'string' && msg.trim()) {
        return msg
      }
    }
  }
  return 'Upload failed'
}

/**
 * Dify chat-messages ``files[].type``. Extension first, then MIME
 * (image / video / audio / text|pdf → document).
 */
export function mindMateFileTypeFromMimeAndName(
  mimeType: string,
  filename = ''
): MindMateFile['type'] {
  const ext = fileExtensionFromName(filename)
  if (DIFY_IMAGE_EXTENSIONS.has(ext)) {
    return 'image'
  }
  if (DIFY_VIDEO_EXTENSIONS.has(ext)) {
    return 'video'
  }
  if (DIFY_AUDIO_EXTENSIONS.has(ext)) {
    return 'audio'
  }
  if (DIFY_DOCUMENT_EXTENSIONS.has(ext)) {
    return 'document'
  }
  const mime = mimeType.toLowerCase()
  if (mime.includes('image')) {
    return 'image'
  }
  if (mime.includes('video')) {
    return 'video'
  }
  if (mime.includes('audio')) {
    return 'audio'
  }
  if (mime.includes('text') || mime.includes('pdf')) {
    return 'document'
  }
  return 'custom'
}

export function resolveDifyChatFileType(
  apiType: unknown,
  mimeType: string,
  filename: string
): MindMateFile['type'] {
  if (typeof apiType === 'string') {
    const normalized = apiType.toLowerCase() as MindMateFile['type']
    if (DIFY_CHAT_FILE_TYPES.has(normalized)) {
      return normalized
    }
  }
  return mindMateFileTypeFromMimeAndName(mimeType, filename)
}

/** Dify upload may return percent-encoded names; keep plain Unicode for the UI. */
export function decodeMindMateFilename(raw: string | null | undefined): string {
  const value = (raw || '').trim()
  if (!value) {
    return ''
  }
  if (!/%[0-9A-Fa-f]{2}/.test(value)) {
    return value
  }
  try {
    return decodeURIComponent(value)
  } catch {
    try {
      return decodeURIComponent(value.replace(/%(?![0-9A-Fa-f]{2})/g, '%25'))
    } catch {
      return value
    }
  }
}

export function resolveMindMateUploadFilename(
  apiName: string | null | undefined,
  localName: string
): string {
  const local = localName.trim()
  const decodedApi = decodeMindMateFilename(apiName)
  if (local) {
    return local
  }
  return decodedApi
}

export type MindMateFileChipTone = 'pdf' | 'pptx' | 'docx' | 'mg' | 'image' | 'file'

export type MindMateFileChipToneHints = {
  contentType?: string
  fileId?: string
  diagramId?: string | null
}

/** MindGraph interchange / seminar diagram citations (title often has no .mg). */
export function isMindMateMgChipSource(
  filename: string,
  hints: MindMateFileChipToneHints = {}
): boolean {
  const name = decodeMindMateFilename(filename)
  if (fileExtensionFromName(name) === 'mg') {
    return true
  }
  if (hints.diagramId) {
    return true
  }
  const fileId = (hints.fileId || '').toLowerCase()
  if (fileId.startsWith('diagram:') || fileId.startsWith('canvas:')) {
    return true
  }
  const contentType = (hints.contentType || '').toLowerCase()
  return (
    contentType.includes('mindgraph') ||
    contentType.includes('x-mindgraph') ||
    contentType === 'application/x-mg' ||
    contentType.endsWith('+mg')
  )
}

export function mindMateFileChipTone(
  filename: string,
  fileType?: MindMateFile['type'],
  hints: MindMateFileChipToneHints = {}
): MindMateFileChipTone {
  if (isMindMateMgChipSource(filename, hints)) {
    return 'mg'
  }
  if (fileType === 'image') {
    return 'image'
  }
  const ext = fileExtensionFromName(decodeMindMateFilename(filename))
  if (ext === 'pdf') {
    return 'pdf'
  }
  if (ext === 'ppt' || ext === 'pptx') {
    return 'pptx'
  }
  if (ext === 'doc' || ext === 'docx') {
    return 'docx'
  }
  if (DIFY_IMAGE_EXTENSIONS.has(ext)) {
    return 'image'
  }
  return 'file'
}

/** Category label shown under the filename (PDF · 3.4 MB). */
export function mindMateFileCategoryLabel(
  filename: string,
  fileType?: MindMateFile['type'],
  hints: MindMateFileChipToneHints = {}
): string {
  switch (mindMateFileChipTone(filename, fileType, hints)) {
    case 'pdf':
      return 'PDF'
    case 'pptx':
      return 'PPTX'
    case 'docx':
      return 'Word'
    case 'mg':
      return 'MG'
    case 'image':
      return 'Image'
    default: {
      const ext = fileExtensionFromName(decodeMindMateFilename(filename)).toUpperCase()
      return ext || 'File'
    }
  }
}

export function mindMateFileBadgeLabel(
  filename: string,
  fileType?: MindMateFile['type'],
  hints: MindMateFileChipToneHints = {}
): string {
  switch (mindMateFileChipTone(filename, fileType, hints)) {
    case 'pdf':
      return 'PDF'
    case 'pptx':
      return 'PPTX'
    case 'docx':
      return 'DOCX'
    case 'mg':
      return 'MG'
    case 'image':
      return 'IMG'
    default: {
      const ext = fileExtensionFromName(decodeMindMateFilename(filename)).toUpperCase()
      return ext.slice(0, 4) || 'FILE'
    }
  }
}

export function formatMindMateFileSize(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) {
    return ''
  }
  if (bytes < 1024) {
    return `${bytes} B`
  }
  if (bytes < 1024 * 1024) {
    const kb = bytes / 1024
    return `${Number.isInteger(kb) ? String(kb) : kb.toFixed(1)} KB`
  }
  const mb = bytes / (1024 * 1024)
  return `${Number.isInteger(mb) ? String(mb) : mb.toFixed(1)} MB`
}

export function mindMateFileMetaLine(
  filename: string,
  size: number,
  fileType?: MindMateFile['type'],
  hints: MindMateFileChipToneHints = {}
): string {
  const category = mindMateFileCategoryLabel(filename, fileType, hints)
  const sizeText = formatMindMateFileSize(size)
  return sizeText ? `${category} · ${sizeText}` : category
}
