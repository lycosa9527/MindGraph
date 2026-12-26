/**
 * Type/size gate for canvas image / hand-drawn / PDF import.
 * Kitty conversation photos stay on prepareConversationImageCapture (images only).
 */
import { CONVERSATION_IMAGE_MAX_UPLOAD_BYTES } from '@/config/conversationImageApi'

const ALLOWED_IMAGE_TYPES = new Set(['image/jpeg', 'image/jpg', 'image/png', 'image/webp'])
const ALLOWED_IMAGE_EXTENSIONS = new Set(['.jpg', '.jpeg', '.png', '.webp'])
const ALLOWED_PDF_TYPES = new Set(['application/pdf'])
const ALLOWED_PDF_EXTENSIONS = new Set(['.pdf'])

export type HanddrawnImportFileResult =
  { ok: true; file: File } | { ok: false; reason: 'no_file' | 'invalid_type' | 'too_large' }

function extensionOf(fileName: string): string {
  const i = fileName.lastIndexOf('.')
  return i >= 0 ? fileName.slice(i).toLowerCase() : ''
}

/**
 * Validate a photo or student-drawing PDF before POST /api/kitty/conversation_image.
 */
export function prepareHanddrawnImportFile(
  file: File | null | undefined
): HanddrawnImportFileResult {
  if (!file) {
    return { ok: false, reason: 'no_file' }
  }
  const mime = (file.type || '').toLowerCase()
  const ext = extensionOf(file.name)
  const imageOk = ALLOWED_IMAGE_TYPES.has(mime) || ALLOWED_IMAGE_EXTENSIONS.has(ext)
  const pdfOk = ALLOWED_PDF_TYPES.has(mime) || ALLOWED_PDF_EXTENSIONS.has(ext)
  if (!imageOk && !pdfOk) {
    return { ok: false, reason: 'invalid_type' }
  }
  if (file.size > CONVERSATION_IMAGE_MAX_UPLOAD_BYTES) {
    return { ok: false, reason: 'too_large' }
  }
  return { ok: true, file }
}
