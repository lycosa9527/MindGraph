/**
 * Download a saved library diagram as MG, PNG, SVG, or PDF.
 * Raster formats go through `/api/export_png`, then wrap or place the image.
 */
import {
  CANVAS_STANDARD_EXPORT_MENU_ITEMS,
  type CanvasExportMenuItem,
} from '@/config/canvasExportMenu'
import { specHasSecondaryText } from '@/diagramBilingual/mirror'
import { authFetch } from '@/utils/api'
import { type DeliverExportResult, deliverCanvasExportFile } from '@/utils/deliverExportFile'
import {
  compressRasterDataUrlForA4Pdf,
  fitImageRectOnA4Page,
  loadImageElement,
  resolvePdfOrientationFromCommand,
} from '@/utils/diagramPdfExport'
import { encodeMgFileContents } from '@/utils/mgInterchange'

export const LIBRARY_DIAGRAM_EXPORT_ITEMS: readonly CanvasExportMenuItem[] =
  CANVAS_STANDARD_EXPORT_MENU_ITEMS

export type LibraryDiagramExportFormat = (typeof LIBRARY_DIAGRAM_EXPORT_ITEMS)[number]['command']

function sanitizeFilename(title: string): string {
  return title.replace(/[/\\?%*:|"<>]/g, '-').trim() || 'diagram'
}

export function savedDiagramExportFilename(
  title: string,
  fallback: string,
  extension: string
): string {
  const baseName = sanitizeFilename(title.trim() || fallback)
  const timestamp = new Date().toISOString().slice(0, 10)
  return `${baseName}_${timestamp}.${extension}`
}

export function savedDiagramMgFilename(title: string, fallback: string): string {
  return savedDiagramExportFilename(title, fallback, 'mg')
}

function blobToDataUrl(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result))
    reader.onerror = () => reject(reader.error ?? new Error('Failed to read export image'))
    reader.readAsDataURL(blob)
  })
}

async function fetchSavedDiagramPng(
  spec: Record<string, unknown>,
  diagramType: string
): Promise<Blob> {
  const normalizedType = diagramType === 'mindmap' ? 'mind_map' : diagramType
  const response = await authFetch('/api/export_png', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      diagram_data: spec,
      diagram_type: normalizedType,
      width: 1200,
      height: 800,
      scale: 2,
    }),
  })
  if (!response.ok) {
    throw new Error('PNG export failed')
  }
  const blob = await response.blob()
  if (blob.size < 64) {
    throw new Error('PNG export failed')
  }
  return blob
}

async function pngBlobToSvgBlob(png: Blob): Promise<Blob> {
  const dataUrl = await blobToDataUrl(png)
  const image = await loadImageElement(dataUrl)
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${image.width}" height="${image.height}"><image href="${dataUrl}" width="${image.width}" height="${image.height}"/></svg>`
  return new Blob([svg], { type: 'image/svg+xml' })
}

async function pngBlobToPdfBlob(png: Blob, command: string): Promise<Blob> {
  const dataUrl = await blobToDataUrl(png)
  const image = await loadImageElement(dataUrl)
  const orientation = resolvePdfOrientationFromCommand(command, image.width, image.height)
  const { jsPDF } = await import('jspdf')
  const pdf = new jsPDF({
    orientation,
    unit: 'mm',
    format: 'a4',
  })
  const compressed = await compressRasterDataUrlForA4Pdf(
    dataUrl,
    image.width,
    image.height,
    orientation,
    image
  )
  const rect = fitImageRectOnA4Page(pdf, compressed.width, compressed.height)
  pdf.addImage(compressed.dataUrl, 'PNG', rect.x, rect.y, rect.width, rect.height)
  return pdf.output('blob')
}

async function downloadSavedDiagramMg(
  spec: Record<string, unknown>,
  title: string,
  fallbackTitle: string
): Promise<DeliverExportResult> {
  const json = JSON.stringify(spec)
  const bytes = await encodeMgFileContents(json, specHasSecondaryText(spec) ? '2.0' : '1.1')
  const blob = new Blob([new Uint8Array(bytes)], { type: 'application/octet-stream' })
  return deliverCanvasExportFile(blob, savedDiagramMgFilename(title, fallbackTitle))
}

export function libraryExportSuccessKey(format: string): string {
  if (format === 'png') return 'canvas.export.pngSuccess'
  if (format === 'svg') return 'canvas.export.svgSuccess'
  if (format === 'pdf_landscape' || format === 'pdf_portrait') return 'canvas.export.pdfSuccess'
  return 'canvas.export.jsonSuccess'
}

export function libraryExportErrorKey(format: string): string {
  if (format === 'png') return 'canvas.export.pngError'
  if (format === 'svg') return 'canvas.export.svgError'
  if (format === 'pdf_landscape' || format === 'pdf_portrait') return 'canvas.export.pdfError'
  return 'canvas.export.jsonError'
}

export async function downloadSavedDiagram(
  spec: Record<string, unknown>,
  diagramType: string,
  format: string,
  title: string,
  fallbackTitle: string
): Promise<DeliverExportResult> {
  if (format === 'mg') {
    return downloadSavedDiagramMg(spec, title, fallbackTitle)
  }
  const png = await fetchSavedDiagramPng(spec, diagramType)
  if (format === 'png') {
    return deliverCanvasExportFile(png, savedDiagramExportFilename(title, fallbackTitle, 'png'))
  }
  if (format === 'svg') {
    const svg = await pngBlobToSvgBlob(png)
    return deliverCanvasExportFile(svg, savedDiagramExportFilename(title, fallbackTitle, 'svg'))
  }
  if (format === 'pdf_landscape' || format === 'pdf_portrait') {
    const pdf = await pngBlobToPdfBlob(png, format)
    return deliverCanvasExportFile(pdf, savedDiagramExportFilename(title, fallbackTitle, 'pdf'))
  }
  throw new Error(`Unknown export format: ${format}`)
}
