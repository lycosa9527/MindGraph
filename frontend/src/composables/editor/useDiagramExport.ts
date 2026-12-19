/**
 * useDiagramExport - Composable for exporting MindGraph diagrams
 * Mind maps: vector SVG + svg2pdf PDF + high-DPI SVG raster for DOCX.
 * Other types: PNG/SVG/PDF via html-to-image + jspdf; MG interchange.
 */
import { ref } from 'vue'

import type { jsPDF } from 'jspdf'

import { useNotifications } from '@/composables'
import {
  applyThinkingCoinMutation,
  extractThinkingCoinsFooter,
} from '@/composables/auth/useThinkingCoinSync'
import { useLanguage } from '@/composables/core/useLanguage'
import type { CanvasExportOptions } from '@/config/canvasExportOptions'
import {
  hasActiveWorksheetHeader,
  isWorksheetCompareMode,
  resolveWorksheetTopicText,
  worksheetDiagramCropFromOptions,
} from '@/config/canvasWorksheetText'
import { specHasSecondaryText } from '@/diagramBilingual/mirror'
import { useDiagramStore } from '@/stores/diagram'
import { useUIStore } from '@/stores/ui'
import { apiRequestJson, apiUpload } from '@/utils/apiClient'
import { copyPngBlobWithFallback } from '@/utils/copyPngBlobToClipboard'
import {
  type DeliverExportResult,
  dataUrlToBlob,
  deliverExportDataUrl,
  deliverExportFile,
} from '@/utils/deliverExportFile'
import { loadHtmlToImageModule } from '@/utils/diagramExportHtmlToImage'
import {
  isLearningSheetRasterCapture,
  learningSheetAnswerRowVisible,
  runAsShownRasterCapture,
  runLearningSheetRasterCapture,
  waitForExportCanvasPaint,
} from '@/utils/diagramExportLearningSheet'
import { waitForDiagramExportFonts } from '@/utils/diagramExportPrep'
import {
  type DiagramRasterCapture,
  canvasToPngBlob,
  captureDiagramPngData,
  captureDiagramRasterCanvas,
} from '@/utils/diagramExportRasterCapture'
import {
  getDiagramCanvasHtmlToImageOptions,
  getDiagramCanvasPdfHtmlToImageOptions,
} from '@/utils/diagramHtmlToImage'
import {
  buildMindMapVectorSvgFromStores,
  canUseMindMapVectorExport,
  exportMindMapVectorDocxPng,
  exportMindMapVectorPdfDocument,
} from '@/utils/diagramMindMapVectorExport'
import type { MindMapVectorSvgResult } from '@/utils/diagramMindMapVectorSvg'
import {
  type PdfPageOrientation,
  addRasterImageToA4PdfPage,
  addSheetQrToPdfPage,
  addWorksheetComparePageToPdf,
  addWorksheetPageToPdf,
  compressRasterDataUrlForA4Pdf,
  cropRasterDataUrl,
  isPdfExportCommand,
  loadSheetQrDataUrl,
  loadSheetQrDataUrls,
  resolvePdfOrientationFromExportOptions,
} from '@/utils/diagramPdfExport'
import { type WorksheetHeaderLabels, captureWorksheetHeader } from '@/utils/diagramWorksheetHeader'
import { applyLlmExportWatermarkToCanvas } from '@/utils/llmExportWatermark'
import { mergeCanvasExportOptions } from '@/utils/mergeCanvasExportOptions'
import { encodeMgFileContents } from '@/utils/mgInterchange'
import {
  persistWorksheetLibrarySave,
  worksheetLibrarySaveMode,
} from '@/utils/persistWorksheetLibrarySave'
import {
  ZERO_WORKSHEET_DIAGRAM_CROP,
  worksheetDiagramCropFractions,
  worksheetDiagramCropIsActive,
  worksheetDiagramHasCustomPlacement,
} from '@/utils/worksheetDiagramCrop'

function sanitizeFilename(name: string): string {
  return name.replace(/[/\\?%*:|"<>]/g, '-').trim() || 'diagram'
}

function exportFilename(title: string, extension: string): string {
  const baseName = sanitizeFilename(title)
  const timestamp = new Date().toISOString().slice(0, 10)
  return `${baseName}_${timestamp}.${extension}`
}

async function handOffExportFile(blob: Blob, filename: string): Promise<boolean> {
  const result = await deliverExportFile(blob, filename)
  return result !== 'cancelled'
}

function worksheetAnswerOptions(
  exportOptions: CanvasExportOptions | undefined,
  answerMode: CanvasExportOptions['answerMode']
): CanvasExportOptions {
  return {
    colorMode: 'color',
    layout: 'landscape',
    ...exportOptions,
    answerMode,
  }
}

function logDiagramExport(format: string): void {
  apiRequestJson<Record<string, unknown>>('/api/activity/diagram_export', {
    method: 'POST',
    body: JSON.stringify({ format }),
  })
    .then((body) => {
      applyThinkingCoinMutation(extractThinkingCoinsFooter(body))
    })
    .catch(() => {
      /* Fire-and-forget; do not fail export if log fails */
    })
}

export interface UseDiagramExportOptions {
  getContainer: () => HTMLElement | null
  getDiagramSpec: () => Record<string, unknown> | null
  getTitle: () => string
}

type PdfRasterCapture = DiagramRasterCapture

export function useDiagramExport(options: UseDiagramExportOptions) {
  const { getContainer, getDiagramSpec, getTitle } = options
  const { t } = useLanguage()
  const notify = useNotifications()
  const uiStore = useUIStore()
  const diagramStore = useDiagramStore()

  const isExporting = ref(false)

  function resolveExportOptions(exportOptions?: CanvasExportOptions): CanvasExportOptions {
    // Do not inject store worksheet into plain PDF — headers are opt-in on the payload.
    return mergeCanvasExportOptions(exportOptions)
  }

  async function finishWorksheetBlob(
    blob: Blob,
    filename: string,
    exportOptions: CanvasExportOptions | undefined,
    successKey: 'canvas.export.pdfSuccess' | 'canvas.export.docxSuccess'
  ): Promise<boolean> {
    const merged = resolveExportOptions(exportOptions)
    const mode = worksheetLibrarySaveMode(merged)
    let librarySaved = false
    if (mode) {
      const saved = await persistWorksheetLibrarySave(blob, filename, getTitle(), merged)
      if (mode === 'only') {
        if (saved === 'saved') {
          notify.successKey('canvas.worksheetText.librarySaved')
        } else {
          notify.errorKey('canvas.worksheetText.librarySaveFailed')
        }
        return saved === 'saved'
      }
      librarySaved = saved === 'saved'
      if (saved === 'failed') {
        notify.warningKey('canvas.export.librarySaveFailed')
      }
    }
    if (!(await handOffExportFile(blob, filename))) {
      return false
    }
    notify.successKey(successKey)
    if (librarySaved) {
      notify.successKey('canvas.export.librarySaved')
    }
    return true
  }

  async function finishWorksheetPdf(
    pdf: jsPDF,
    filename: string,
    exportOptions: CanvasExportOptions | undefined
  ): Promise<boolean> {
    return finishWorksheetBlob(
      pdf.output('blob'),
      filename,
      exportOptions,
      'canvas.export.pdfSuccess'
    )
  }

  async function waitForExportFonts(): Promise<void> {
    await waitForDiagramExportFonts(uiStore.promptLanguage)
  }

  async function captureContainerForPdfRaw(container: HTMLElement): Promise<PdfRasterCapture> {
    return captureDiagramPngData(container, getDiagramCanvasPdfHtmlToImageOptions())
  }

  async function captureContainerForPdf(
    container: HTMLElement,
    exportOptions?: CanvasExportOptions
  ): Promise<PdfRasterCapture> {
    return runLearningSheetRasterCapture(
      diagramStore,
      exportOptions,
      () => captureContainerForPdfRaw(container),
      'below',
      container
    )
  }

  async function buildCompareWorksheetPdf(
    orientation: PdfPageOrientation,
    headerCapture: PdfRasterCapture | null,
    exportOptions?: CanvasExportOptions
  ): Promise<InstanceType<(typeof import('jspdf'))['jsPDF']> | null> {
    const pair = resolveExportOptions(exportOptions).comparePair
    if (!pair) return null
    const { jsPDF } = await import('jspdf')
    const pdf = new jsPDF({
      orientation,
      unit: 'mm',
      format: 'a4',
    })
    const worksheetText = resolveExportOptions(exportOptions).worksheetText
    const leftCrop = worksheetDiagramCropFromOptions(worksheetText)
    const rightCrop = {
      top: worksheetText?.compareRightCropTop ?? 0,
      right: worksheetText?.compareRightCropRight ?? 0,
      bottom: worksheetText?.compareRightCropBottom ?? 0,
      left: worksheetText?.compareRightCropLeft ?? 0,
    }
    const leftCropped = await cropRasterDataUrl(
      pair.left.dataUrl,
      pair.left.width,
      pair.left.height,
      leftCrop
    )
    const rightCropped = await cropRasterDataUrl(
      pair.right.dataUrl,
      pair.right.width,
      pair.right.height,
      rightCrop
    )
    const leftFrac = worksheetDiagramCropFractions(leftCrop)
    const rightFrac = worksheetDiagramCropFractions(rightCrop)
    const leftW = leftCropped.applied
      ? Math.max(1, Math.round(pair.left.width * leftFrac.cw))
      : pair.left.width
    const leftH = leftCropped.applied
      ? Math.max(1, Math.round(pair.left.height * leftFrac.ch))
      : pair.left.height
    const rightW = rightCropped.applied
      ? Math.max(1, Math.round(pair.right.width * rightFrac.cw))
      : pair.right.width
    const rightH = rightCropped.applied
      ? Math.max(1, Math.round(pair.right.height * rightFrac.ch))
      : pair.right.height
    const left = await compressRasterDataUrlForA4Pdf(leftCropped.dataUrl, leftW, leftH, orientation)
    const right = await compressRasterDataUrlForA4Pdf(
      rightCropped.dataUrl,
      rightW,
      rightH,
      orientation
    )
    addWorksheetComparePageToPdf(
      pdf,
      {
        dataUrl: left.dataUrl,
        widthPx: left.width,
        heightPx: left.height,
        label: pair.left.label,
      },
      {
        dataUrl: right.dataUrl,
        widthPx: right.width,
        heightPx: right.height,
        label: pair.right.label,
      },
      headerCapture?.dataUrl ?? null,
      headerCapture?.width ?? 0,
      headerCapture?.height ?? 0,
      10,
      4,
      worksheetText?.compareLayout ?? 'horizontal',
      {
        offsetX: worksheetText?.diagramOffsetX ?? 0,
        offsetY: worksheetText?.diagramOffsetY ?? 0,
        scale: worksheetText?.diagramScale ?? 1,
      },
      {
        offsetX: worksheetText?.compareRightOffsetX ?? 0,
        offsetY: worksheetText?.compareRightOffsetY ?? 0,
        scale: worksheetText?.compareRightScale ?? 1,
      }
    )
    return pdf
  }

  async function buildA4PdfFromImages(
    images: PdfRasterCapture[],
    orientation: PdfPageOrientation,
    headerCapture: PdfRasterCapture | null = null,
    exportOptions?: CanvasExportOptions
  ): Promise<InstanceType<(typeof import('jspdf'))['jsPDF']>> {
    const { jsPDF } = await import('jspdf')
    const pdf = new jsPDF({
      orientation,
      unit: 'mm',
      format: 'a4',
    })
    const worksheetText = resolveExportOptions(exportOptions).worksheetText
    const sheetQrPayload = worksheetText?.showSheetQr ? worksheetText.sheetQrPayload.trim() : ''
    const copyPayloads = worksheetText?.classPersonalize ? worksheetText.sheetCopyPayloads : []
    const personalized = copyPayloads.length > 1
    const sheetQrDataUrl = sheetQrPayload ? await loadSheetQrDataUrl(sheetQrPayload) : null
    const qrUrls = personalized
      ? await loadSheetQrDataUrls(copyPayloads)
      : sheetQrDataUrl
        ? [sheetQrDataUrl]
        : []
    const pageCount = personalized && images.length > 0 ? qrUrls.length : images.length
    const diagramOffsetX = worksheetText?.diagramOffsetX ?? 0
    const diagramOffsetY = worksheetText?.diagramOffsetY ?? 0
    const diagramScale = worksheetText?.diagramScale ?? 1
    const diagramCrop = worksheetDiagramCropFromOptions(worksheetText)
    const hasCustomPlacement = worksheetDiagramHasCustomPlacement(
      diagramOffsetX,
      diagramOffsetY,
      diagramScale,
      diagramCrop
    )
    for (let index = 0; index < pageCount; index += 1) {
      const image = personalized ? images[0] : images[index]
      if (index > 0) {
        pdf.addPage('a4', orientation)
      }
      const compressed = await compressRasterDataUrlForA4Pdf(
        image.dataUrl,
        image.width,
        image.height,
        orientation,
        image.image
      )
      const includeHeader = headerCapture !== null && (personalized || index === 0)
      const placeDiagram =
        includeHeader || ((personalized || index === 0) && hasCustomPlacement && !headerCapture)
      let diagramDataUrl = compressed.dataUrl
      let placedCrop = diagramCrop
      if (placeDiagram && worksheetDiagramCropIsActive(diagramCrop)) {
        const cropped = await cropRasterDataUrl(
          compressed.dataUrl,
          compressed.width,
          compressed.height,
          diagramCrop
        )
        diagramDataUrl = cropped.dataUrl
        if (!cropped.applied) placedCrop = ZERO_WORKSHEET_DIAGRAM_CROP
      }
      if (includeHeader && headerCapture) {
        addWorksheetPageToPdf(
          pdf,
          diagramDataUrl,
          compressed.width,
          compressed.height,
          headerCapture.dataUrl,
          headerCapture.width,
          headerCapture.height,
          10,
          4,
          diagramOffsetX,
          diagramOffsetY,
          diagramScale,
          placedCrop
        )
      } else if (index === 0 && hasCustomPlacement && !headerCapture) {
        // No header, but user placed, resized, or cropped the diagram — honor it on page 1.
        addWorksheetPageToPdf(
          pdf,
          diagramDataUrl,
          compressed.width,
          compressed.height,
          null,
          0,
          0,
          10,
          4,
          diagramOffsetX,
          diagramOffsetY,
          diagramScale,
          placedCrop
        )
      } else {
        addRasterImageToA4PdfPage(pdf, compressed.dataUrl, compressed.width, compressed.height)
      }
      const qrUrl = personalized ? qrUrls[index] : index === 0 ? (qrUrls[0] ?? '') : ''
      if (qrUrl) {
        addSheetQrToPdfPage(pdf, qrUrl)
      }
    }
    return pdf
  }

  function worksheetHeaderLabels(): WorksheetHeaderLabels {
    return {
      name: t('canvas.worksheetText.fieldName'),
      className: t('canvas.worksheetText.fieldClass'),
      date: t('canvas.worksheetText.fieldDate'),
      instructionPrefix: t('canvas.worksheetText.instructionPrefix'),
      defaultInstruction: t('canvas.worksheetText.defaultInstruction'),
    }
  }

  async function resolveWorksheetHeaderCapture(
    exportOptions?: CanvasExportOptions
  ): Promise<PdfRasterCapture | null> {
    const merged = resolveExportOptions(exportOptions)
    const worksheetText = merged.worksheetText
    if (!worksheetText || !hasActiveWorksheetHeader(worksheetText)) {
      return null
    }
    const topic = resolveWorksheetTopicText(worksheetText, getTitle())
    try {
      return await captureWorksheetHeader(topic, worksheetText, worksheetHeaderLabels())
    } catch (error) {
      console.error('[worksheetHeader] Failed to capture header for PDF:', error)
      notify.warningKey('canvas.worksheetText.headerCaptureFailed')
      return null
    }
  }

  function resolvePdfOrientation(
    format: string,
    container: HTMLElement,
    exportOptions?: CanvasExportOptions,
    capture?: Pick<PdfRasterCapture, 'width' | 'height'>
  ): PdfPageOrientation {
    const width = capture?.width ?? container.clientWidth
    const height = capture?.height ?? container.clientHeight
    return resolvePdfOrientationFromExportOptions(format, width, height, exportOptions?.layout)
  }

  async function capturePngBlob(): Promise<Blob> {
    const container = getContainer()
    if (!container) {
      throw new Error('canvas-not-ready')
    }
    await waitForExportFonts()
    const captureOptions = getDiagramCanvasHtmlToImageOptions()
    const blob = await runAsShownRasterCapture(async () => {
      const canvas = await captureDiagramRasterCanvas(container, captureOptions)
      applyLlmExportWatermarkToCanvas(
        canvas,
        diagramStore.data as Record<string, unknown> | null,
        (key) => t(key),
        uiStore.language
      )
      return canvasToPngBlob(canvas)
    })
    if (!blob || blob.size === 0) {
      throw new Error('PNG export produced empty image')
    }
    return blob
  }

  function downloadPngBlob(blob: Blob): Promise<DeliverExportResult> {
    return deliverExportFile(blob, exportFilename(getTitle(), 'png'))
  }

  function notifyCanvasNotReady(error: unknown): boolean {
    if (error instanceof Error && error.message === 'canvas-not-ready') {
      notify.warningKey('canvas.export.canvasNotReady')
      return true
    }
    return false
  }

  async function exportAsPng(): Promise<void> {
    isExporting.value = true
    try {
      const blob = await capturePngBlob()
      if ((await downloadPngBlob(blob)) === 'cancelled') return
      logDiagramExport('png')
      notify.successKey('canvas.export.pngSuccess')
    } catch (error) {
      if (notifyCanvasNotReady(error)) {
        return
      }
      console.error('PNG export failed:', error)
      notify.errorKey('canvas.export.pngError')
    } finally {
      isExporting.value = false
    }
  }

  async function copyPngToClipboard(blobSource: Promise<Blob>): Promise<void> {
    if (isExporting.value) {
      return
    }
    isExporting.value = true
    try {
      let sharedFile = false
      const outcome = await copyPngBlobWithFallback(blobSource, async (blob) => {
        const delivery = await downloadPngBlob(blob)
        if (delivery === 'cancelled') {
          throw new Error('export-share-cancelled')
        }
        sharedFile = delivery === 'shared'
      })
      if (outcome === 'copied') {
        logDiagramExport('clipboard')
        notify.successKey('notification.copied')
        return
      }
      logDiagramExport('png')
      if (sharedFile) {
        notify.successKey('canvas.export.pngSuccess')
        return
      }
      notify.warningKey('canvas.export.clipboardFallback')
    } catch (error) {
      if (error instanceof Error && error.message === 'export-share-cancelled') {
        return
      }
      if (notifyCanvasNotReady(error)) {
        return
      }
      console.error('Clipboard export failed:', error)
      notify.errorKey('notification.copyFailed')
    } finally {
      isExporting.value = false
    }
  }

  async function exportAsSvg(): Promise<void> {
    const container = getContainer()
    if (!container) {
      notify.warningKey('canvas.export.canvasNotReady')
      return
    }

    isExporting.value = true
    try {
      await waitForExportFonts()

      const filename = exportFilename(getTitle(), 'svg')
      let delivered: DeliverExportResult
      // Vector markup has no answer row. When that row is on the canvas, capture the DOM.
      const useVector =
        canUseMindMapVectorExport(diagramStore) && !learningSheetAnswerRowVisible(diagramStore)
      if (useVector) {
        // Write the markup itself. A data: URL would have to be fetched to become
        // a file, and production connect-src does not allow data:.
        const vector = await runAsShownRasterCapture(() => captureMindMapVectorSvg())
        delivered = await deliverExportFile(
          new Blob([vector.svg], { type: 'image/svg+xml' }),
          filename
        )
      } else {
        const { toSvg } = await loadHtmlToImageModule()
        const captureOptions = getDiagramCanvasHtmlToImageOptions()
        const dataUrl = await runAsShownRasterCapture(() => toSvg(container, captureOptions))
        delivered = await deliverExportDataUrl(dataUrl, filename)
      }

      if (delivered === 'cancelled') return

      logDiagramExport('svg')
      notify.successKey('canvas.export.svgSuccess')
    } catch (error) {
      console.error('SVG export failed:', error)
      notify.errorKey('canvas.export.svgError')
    } finally {
      isExporting.value = false
    }
  }

  async function captureMindMapVectorSvg(): Promise<MindMapVectorSvgResult> {
    const result = buildMindMapVectorSvgFromStores(diagramStore, uiStore)
    if (!result) {
      throw new Error('Mind-map vector snapshot unavailable')
    }
    return result
  }

  async function exportLearningSheetPdf(
    container: HTMLElement,
    orientation: PdfPageOrientation,
    format: string,
    exportOptions?: CanvasExportOptions
  ): Promise<void> {
    // One page, matching the 挖空支架图. Vector markup has no answer row, so a
    // visible row is captured from the canvas instead of a second filled-node page.
    const includeAnswers = diagramStore.learningSheetShowAnswers
    const answerMode: CanvasExportOptions['answerMode'] = includeAnswers ? 'include' : 'exclude'
    const useVector = canUseMindMapVectorExport(diagramStore) && !includeAnswers

    const headerCaptureEarly = await resolveWorksheetHeaderCapture(exportOptions)
    if (isWorksheetCompareMode(resolveExportOptions(exportOptions).worksheetText)) {
      const comparePdf = await buildCompareWorksheetPdf(
        orientation,
        headerCaptureEarly,
        exportOptions
      )
      if (comparePdf) {
        const filename = exportFilename(getTitle(), 'pdf')
        if (!(await finishWorksheetPdf(comparePdf, filename, exportOptions))) return
        logDiagramExport(format)
        return
      }
      notify.errorKey('canvas.worksheetText.compareCaptureFailed')
      return
    }

    if (useVector) {
      const vector = await captureMindMapVectorSvg()
      const headerCapture = headerCaptureEarly
      const pdf = await exportMindMapVectorPdfDocument({
        orientation,
        vectors: [vector],
        headerCapture,
        exportOptions,
      })
      const filename = exportFilename(getTitle(), 'pdf')
      if (!(await finishWorksheetPdf(pdf, filename, exportOptions))) return
      logDiagramExport(format)
      return
    }

    const captures: PdfRasterCapture[] = [
      await runLearningSheetRasterCapture(
        diagramStore,
        worksheetAnswerOptions(exportOptions, answerMode),
        () => captureContainerForPdfRaw(container),
        'below',
        container
      ),
    ]

    const headerCapture = headerCaptureEarly
    const pdf = await buildA4PdfFromImages(captures, orientation, headerCapture, exportOptions)
    const filename = exportFilename(getTitle(), 'pdf')
    if (!(await finishWorksheetPdf(pdf, filename, exportOptions))) return

    logDiagramExport(format)
  }

  async function exportAsPdf(format: string, exportOptions?: CanvasExportOptions): Promise<void> {
    const container = getContainer()
    if (!container) {
      notify.warningKey('canvas.export.canvasNotReady')
      return
    }

    const mergedOptions = resolveExportOptions(exportOptions)

    isExporting.value = true
    try {
      await waitForExportFonts()

      if (isWorksheetCompareMode(mergedOptions.worksheetText)) {
        if (!mergedOptions.comparePair?.left || !mergedOptions.comparePair?.right) {
          notify.errorKey('canvas.worksheetText.compareNeedTwo')
          return
        }
        const orientation = resolvePdfOrientation(format, container, mergedOptions)
        const headerCapture = await resolveWorksheetHeaderCapture(mergedOptions)
        const comparePdf = await buildCompareWorksheetPdf(orientation, headerCapture, mergedOptions)
        if (!comparePdf) {
          notify.errorKey('canvas.worksheetText.compareCaptureFailed')
          return
        }
        const filename = exportFilename(getTitle(), 'pdf')
        if (!(await finishWorksheetPdf(comparePdf, filename, mergedOptions))) return
        logDiagramExport(format)
        return
      }

      if (isLearningSheetRasterCapture(diagramStore)) {
        const orientation = resolvePdfOrientation(format, container, mergedOptions)
        await exportLearningSheetPdf(container, orientation, format, mergedOptions)
        return
      }

      if (canUseMindMapVectorExport(diagramStore)) {
        await waitForExportCanvasPaint()
        const vector = await captureMindMapVectorSvg()
        const orientation = resolvePdfOrientation(format, container, mergedOptions, {
          width: vector.width,
          height: vector.height,
        })
        const headerCapture = await resolveWorksheetHeaderCapture(mergedOptions)
        const pdf = await exportMindMapVectorPdfDocument({
          orientation,
          vectors: [vector],
          headerCapture,
          exportOptions: mergedOptions,
        })
        const filename = exportFilename(getTitle(), 'pdf')
        if (!(await finishWorksheetPdf(pdf, filename, mergedOptions))) return
        logDiagramExport(format)
        return
      }

      const capture = await captureContainerForPdf(container, mergedOptions)
      const orientation = resolvePdfOrientation(format, container, mergedOptions, capture)
      const headerCapture = await resolveWorksheetHeaderCapture(mergedOptions)
      const pdf = await buildA4PdfFromImages([capture], orientation, headerCapture, mergedOptions)
      const filename = exportFilename(getTitle(), 'pdf')
      if (!(await finishWorksheetPdf(pdf, filename, mergedOptions))) return
      logDiagramExport(format)
    } catch (error) {
      console.error('PDF export failed:', error)
      notify.errorKey('canvas.export.pdfError')
    } finally {
      isExporting.value = false
    }
  }

  async function exportAsMgFile(): Promise<void> {
    const spec = getDiagramSpec()
    if (!spec) {
      notify.warningKey('canvas.export.noDiagramData')
      return
    }

    isExporting.value = true
    try {
      const json = JSON.stringify(spec)
      const bytes = await encodeMgFileContents(json, specHasSecondaryText(spec) ? '2.0' : '1.1')
      const blob = new Blob([new Uint8Array(bytes)], { type: 'application/octet-stream' })
      if (!(await handOffExportFile(blob, exportFilename(getTitle(), 'mg')))) return

      logDiagramExport('mg')
      notify.successKey('canvas.export.jsonSuccess')
    } catch (error) {
      console.error('MG export failed:', error)
      notify.errorKey('canvas.export.jsonError')
    } finally {
      isExporting.value = false
    }
  }

  async function exportAsWorksheetDocx(exportOptions?: CanvasExportOptions): Promise<void> {
    const container = getContainer()
    if (!container) {
      notify.warningKey('canvas.export.canvasNotReady')
      return
    }

    const mergedOptions = resolveExportOptions(exportOptions)
    const worksheetText = mergedOptions.worksheetText
    if (!worksheetText) {
      notify.warningKey('canvas.export.docxError')
      return
    }

    isExporting.value = true
    try {
      await waitForExportFonts()
      const includeAnswers =
        isLearningSheetRasterCapture(diagramStore) && diagramStore.learningSheetShowAnswers
      const sheetOptions = worksheetAnswerOptions(
        mergedOptions,
        includeAnswers ? 'include' : 'exclude'
      )
      const comparePair = mergedOptions.comparePair
      if (isWorksheetCompareMode(worksheetText)) {
        if (!comparePair?.left?.blob || !comparePair?.right?.blob) {
          notify.errorKey('canvas.worksheetText.compareNeedTwo')
          return
        }
      }
      const isCompare = Boolean(
        isWorksheetCompareMode(worksheetText) && comparePair?.left?.blob && comparePair?.right?.blob
      )

      let diagramBlob: Blob
      if (isCompare && comparePair) {
        diagramBlob = comparePair.left.blob
      } else if (canUseMindMapVectorExport(diagramStore) && !includeAnswers) {
        const raster = await runLearningSheetRasterCapture(
          diagramStore,
          sheetOptions,
          () => exportMindMapVectorDocxPng(diagramStore, uiStore),
          'in-node'
        )
        if (!raster) {
          throw new Error('Mind-map vector DOCX raster produced empty PNG')
        }
        diagramBlob = raster.blob
      } else {
        const capture = await captureContainerForPdf(container, sheetOptions)
        diagramBlob = dataUrlToBlob(capture.dataUrl)
      }
      const title = getTitle()
      const formData = new FormData()
      formData.append('diagram', diagramBlob, 'diagram.png')
      if (isCompare && comparePair) {
        formData.append('diagram_b', comparePair.right.blob, 'diagram_b.png')
      }
      formData.append(
        'meta',
        JSON.stringify({
          title,
          layout: mergedOptions.layout,
          showTopic: worksheetText.showTopic,
          showName: worksheetText.showName,
          showClass: worksheetText.showClass,
          showDate: worksheetText.showDate,
          showInstruction: worksheetText.showInstruction,
          topicText: resolveWorksheetTopicText(worksheetText, title),
          instructionText: worksheetText.instructionText,
          diagramOffsetX: worksheetText.diagramOffsetX,
          diagramOffsetY: worksheetText.diagramOffsetY,
          diagramScale: worksheetText.diagramScale,
          diagramCropTop: worksheetText.diagramCropTop,
          diagramCropRight: worksheetText.diagramCropRight,
          diagramCropBottom: worksheetText.diagramCropBottom,
          diagramCropLeft: worksheetText.diagramCropLeft,
          compareLayout: worksheetText.compareLayout ?? 'horizontal',
          compareRightOffsetX: worksheetText.compareRightOffsetX ?? 0,
          compareRightOffsetY: worksheetText.compareRightOffsetY ?? 0,
          compareRightScale: worksheetText.compareRightScale ?? 1,
          compareRightCropTop: worksheetText.compareRightCropTop ?? 0,
          compareRightCropRight: worksheetText.compareRightCropRight ?? 0,
          compareRightCropBottom: worksheetText.compareRightCropBottom ?? 0,
          compareRightCropLeft: worksheetText.compareRightCropLeft ?? 0,
          labelA: isCompare && comparePair ? comparePair.left.label : '',
          labelB: isCompare && comparePair ? comparePair.right.label : '',
          labels: {
            name: t('canvas.worksheetText.fieldName'),
            className: t('canvas.worksheetText.fieldClass'),
            date: t('canvas.worksheetText.fieldDate'),
            instructionPrefix: t('canvas.worksheetText.instructionPrefix'),
            defaultInstruction: t('canvas.worksheetText.defaultInstruction'),
          },
        })
      )

      const response = await apiUpload('/api/export_worksheet_docx', formData)
      if (!response.ok) {
        throw new Error(`DOCX export failed (${response.status})`)
      }
      const docxBlob = await response.blob()
      if (
        !(await finishWorksheetBlob(
          docxBlob,
          exportFilename(title, 'docx'),
          mergedOptions,
          'canvas.export.docxSuccess'
        ))
      ) {
        return
      }
      logDiagramExport('worksheet_docx')
    } catch (error) {
      console.error('Worksheet DOCX export failed:', error)
      notify.errorKey('canvas.export.docxError')
    } finally {
      isExporting.value = false
    }
  }

  async function exportByFormat(
    format: string,
    exportOptions?: CanvasExportOptions
  ): Promise<void> {
    if (isExporting.value) {
      return
    }
    switch (format) {
      case 'clipboard':
        await copyPngToClipboard(capturePngBlob())
        break
      case 'png':
        await exportAsPng()
        break
      case 'svg':
        await exportAsSvg()
        break
      case 'pdf':
      case 'pdf_landscape':
      case 'pdf_portrait':
        await exportAsPdf(format, exportOptions)
        break
      case 'worksheet_docx':
        await exportAsWorksheetDocx(exportOptions)
        break
      case 'mg':
        await exportAsMgFile()
        break
      default:
        if (isPdfExportCommand(format)) {
          await exportAsPdf(format, exportOptions)
          break
        }
        notify.warningKey('canvas.export.unknownFormat', { format })
    }
  }

  return {
    capturePngBlob,
    copyPngToClipboard,
    exportAsPng,
    exportAsSvg,
    exportAsPdf,
    exportAsWorksheetDocx,
    exportAsMgFile,
    exportByFormat,
    isExporting,
  }
}
