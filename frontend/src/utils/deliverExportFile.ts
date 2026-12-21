/**
 * Hand an exported file to the user.
 * Phones open the system share sheet (WeChat and other apps).
 * Desktop, or a phone that cannot share that file type, downloads it.
 * Canvas exports claim a pending save handle when the account toggle asked for one.
 */
import { takePendingExportSaveHandle, writeBlobToFileHandle } from '@/utils/exportSavePicker'
import { computeIsMobileClient } from '@/utils/isMobileClient'

export type DeliverExportResult = 'shared' | 'downloaded' | 'saved' | 'cancelled'

const MIME_BY_EXTENSION: Record<string, string> = {
  png: 'image/png',
  svg: 'image/svg+xml',
  pdf: 'application/pdf',
  docx: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
  mg: 'application/octet-stream',
}

function mimeForFile(filename: string, blobType: string): string {
  if (blobType && blobType !== 'application/octet-stream') {
    return blobType
  }
  const extension = filename.split('.').pop()?.toLowerCase() ?? ''
  return MIME_BY_EXTENSION[extension] ?? (blobType || 'application/octet-stream')
}

function triggerDownloadBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.download = filename
  link.href = url
  link.click()
  URL.revokeObjectURL(url)
}

function canShareFile(file: File): boolean {
  if (typeof navigator.share !== 'function') {
    return false
  }
  if (typeof navigator.canShare !== 'function') {
    return true
  }
  try {
    return navigator.canShare({ files: [file] })
  } catch {
    return false
  }
}

export async function deliverExportFile(
  blob: Blob,
  filename: string
): Promise<DeliverExportResult> {
  if (computeIsMobileClient()) {
    const file = new File([blob], filename, { type: mimeForFile(filename, blob.type) })
    if (canShareFile(file)) {
      try {
        await navigator.share({ files: [file], title: filename })
        return 'shared'
      } catch (error) {
        if (error instanceof DOMException && error.name === 'AbortError') {
          return 'cancelled'
        }
      }
    }
  }
  triggerDownloadBlob(blob, filename)
  return 'downloaded'
}

const DATA_URL_MIME = /^data:([^;,]+)/i

/**
 * Decode a data URL locally.
 * fetch() of data: is a connect-src request, and production CSP does not allow data: there.
 */
export function dataUrlToBlob(dataUrl: string): Blob {
  const comma = dataUrl.indexOf(',')
  if (!dataUrl.startsWith('data:') || comma < 0) {
    throw new Error('invalid data url')
  }
  const header = dataUrl.slice(0, comma)
  const payload = dataUrl.slice(comma + 1)
  const mime = DATA_URL_MIME.exec(header)?.[1]?.trim() || 'application/octet-stream'
  if (/;base64/i.test(header)) {
    const binary = atob(payload)
    const bytes = new Uint8Array(binary.length)
    for (let index = 0; index < binary.length; index += 1) {
      bytes[index] = binary.charCodeAt(index)
    }
    return new Blob([bytes], { type: mime })
  }
  return new Blob([decodeURIComponent(payload)], { type: mime })
}

/** Write a canvas export to the chosen save location, or hand it off as usual. */
export async function deliverCanvasExportFile(
  blob: Blob,
  filename: string
): Promise<DeliverExportResult> {
  const saveHandle = takePendingExportSaveHandle()
  if (saveHandle) {
    try {
      await writeBlobToFileHandle(saveHandle, blob)
      return 'saved'
    } catch {
      /* Fall through to the browser download if the chosen file cannot be written. */
    }
  }
  return deliverExportFile(blob, filename)
}

export async function deliverCanvasExportDataUrl(
  dataUrl: string,
  filename: string
): Promise<DeliverExportResult> {
  return deliverCanvasExportFile(dataUrlToBlob(dataUrl), filename)
}
