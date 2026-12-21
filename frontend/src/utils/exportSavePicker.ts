/**
 * Open the save-location picker in the export click turn.
 * Later awaits lose the user gesture, so the handle is kept until the file is ready.
 */
import { readAskDownloadLocation } from '@/utils/askDownloadLocationPref'
import { computeIsMobileClient } from '@/utils/isMobileClient'

const ACCEPT_BY_EXTENSION: Record<string, { mime: string; extension: string }> = {
  png: { mime: 'image/png', extension: '.png' },
  svg: { mime: 'image/svg+xml', extension: '.svg' },
  pdf: { mime: 'application/pdf', extension: '.pdf' },
  docx: {
    mime: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    extension: '.docx',
  },
  mg: { mime: 'application/octet-stream', extension: '.mg' },
}

let pendingHandle: FileSystemFileHandle | null = null
let pendingPrepared = false

function sanitizeFilename(name: string): string {
  return name.replace(/[/\\?%*:|"<>]/g, '-').trim() || 'diagram'
}

function canvasExportExtension(format: string): string {
  if (format === 'png' || format === 'svg' || format === 'mg' || format === 'pdf') {
    return format
  }
  if (format === 'docx' || format === 'worksheet_docx') {
    return 'docx'
  }
  return 'pdf'
}

export function canvasExportSuggestedFilename(title: string, format: string): string {
  const timestamp = new Date().toISOString().slice(0, 10)
  return `${sanitizeFilename(title)}_${timestamp}.${canvasExportExtension(format)}`
}

export function canAskDownloadLocation(): boolean {
  if (typeof window === 'undefined' || computeIsMobileClient()) {
    return false
  }
  return typeof window.showSaveFilePicker === 'function'
}

export function clearPendingExportSave(): void {
  pendingHandle = null
  pendingPrepared = false
}

function pickerTypes(
  filename: string
): Array<{ description?: string; accept: Record<string, string[]> }> | undefined {
  const extension = filename.split('.').pop()?.toLowerCase() ?? ''
  const mapped = ACCEPT_BY_EXTENSION[extension]
  if (!mapped) {
    return undefined
  }
  return [{ accept: { [mapped.mime]: [mapped.extension] } }]
}

/**
 * Ask for a save location when the account toggle is on.
 * Call this before any export await so the browser still sees the click.
 */
export async function beginExportSavePrompt(filename: string): Promise<'proceed' | 'cancelled'> {
  if (pendingPrepared) {
    return 'proceed'
  }
  pendingPrepared = true
  pendingHandle = null
  if (!readAskDownloadLocation() || !canAskDownloadLocation()) {
    return 'proceed'
  }
  const picker = window.showSaveFilePicker
  if (!picker) {
    return 'proceed'
  }
  try {
    pendingHandle = await picker.call(window, {
      suggestedName: filename,
      types: pickerTypes(filename),
    })
    return 'proceed'
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') {
      clearPendingExportSave()
      return 'cancelled'
    }
    pendingHandle = null
    return 'proceed'
  }
}

export function takePendingExportSaveHandle(): FileSystemFileHandle | null {
  const handle = pendingHandle
  pendingHandle = null
  pendingPrepared = false
  return handle
}

export async function writeBlobToFileHandle(
  handle: FileSystemFileHandle,
  blob: Blob
): Promise<void> {
  const writable = await handle.createWritable()
  await writable.write(blob)
  await writable.close()
}
