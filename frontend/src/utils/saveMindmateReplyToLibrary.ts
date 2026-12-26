/**
 * Save one MindMate private-chat reply into My library as a PDF.
 */
import { ensureMarkdownRenderer, renderRichMarkdownHtml } from '@/composables/core/lazyMarkdown'
import { loadHtmlToImageModule } from '@/utils/diagramExportHtmlToImage'
import { saveLibraryLearningSheet } from '@/utils/libraryLearningSheets'
import { stripMindmateDiagramIdComments } from '@/utils/mindmateDiagramMeta'
import { stripTeachingDesignFlags } from '@/utils/mindmateTeachingDesignFlag'
import { stripMindmateThinkingBlocks } from '@/utils/stripMindmateThinking'

const PAGE_WIDTH_MM = 210
const PAGE_HEIGHT_MM = 297
const PAGE_MARGIN_MM = 12
const CAPTURE_WIDTH_PX = 720

export function mindmateReplyLibraryTitle(content: string): string {
  const visible = stripTeachingDesignFlags(
    stripMindmateThinkingBlocks(stripMindmateDiagramIdComments(content))
  )
    .replace(/!\[[^\]]*]\([^)]*\)/g, ' ')
    .replace(/[#>*_`~-]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
  if (!visible) {
    return 'MindMate'
  }
  return visible.slice(0, 40)
}

export function mindmateReplyLibraryFilename(title: string): string {
  const stem =
    title
      .replace(/[\\/:*?"<>|]+/g, ' ')
      .replace(/\s+/g, ' ')
      .trim() || 'MindMate'
  return `${stem}.pdf`
}

async function waitForImages(root: HTMLElement): Promise<void> {
  const images = [...root.querySelectorAll('img')]
  await Promise.all(
    images.map((image) => {
      if (image.complete) {
        return Promise.resolve()
      }
      return new Promise<void>((resolve) => {
        image.addEventListener('load', () => resolve(), { once: true })
        image.addEventListener('error', () => resolve(), { once: true })
      })
    })
  )
}

async function renderReplyPdfBlob(content: string): Promise<Blob> {
  await ensureMarkdownRenderer()
  const visible = stripTeachingDesignFlags(
    stripMindmateThinkingBlocks(stripMindmateDiagramIdComments(content))
  )
  const host = document.createElement('div')
  host.setAttribute('data-mindmate-library-pdf', '1')
  host.style.cssText = [
    'position:fixed',
    'left:-10000px',
    'top:0',
    `width:${CAPTURE_WIDTH_PX}px`,
    'padding:24px',
    'background:#ffffff',
    'color:#1c1917',
    'font-size:14px',
    'line-height:1.6',
  ].join(';')
  host.innerHTML = renderRichMarkdownHtml(visible)
  document.body.appendChild(host)
  try {
    await waitForImages(host)
    const { toCanvas } = await loadHtmlToImageModule()
    const canvas = await toCanvas(host, {
      pixelRatio: 2,
      backgroundColor: '#ffffff',
      cacheBust: true,
    })
    const { jsPDF } = await import('jspdf')
    const pdf = new jsPDF({ orientation: 'portrait', unit: 'mm', format: 'a4' })
    const usableWidth = PAGE_WIDTH_MM - PAGE_MARGIN_MM * 2
    const usableHeight = PAGE_HEIGHT_MM - PAGE_MARGIN_MM * 2
    const pageHeightPx = Math.max(1, Math.floor((canvas.width * usableHeight) / usableWidth))
    let offsetY = 0
    let page = 0
    while (offsetY < canvas.height) {
      const sliceHeight = Math.min(pageHeightPx, canvas.height - offsetY)
      const slice = document.createElement('canvas')
      slice.width = canvas.width
      slice.height = sliceHeight
      const context = slice.getContext('2d')
      if (!context) {
        throw new Error('pdf-canvas')
      }
      context.fillStyle = '#ffffff'
      context.fillRect(0, 0, slice.width, slice.height)
      context.drawImage(
        canvas,
        0,
        offsetY,
        canvas.width,
        sliceHeight,
        0,
        0,
        canvas.width,
        sliceHeight
      )
      const image = slice.toDataURL('image/jpeg', 0.92)
      const drawHeight = (sliceHeight * usableWidth) / canvas.width
      if (page > 0) {
        pdf.addPage()
      }
      pdf.addImage(image, 'JPEG', PAGE_MARGIN_MM, PAGE_MARGIN_MM, usableWidth, drawHeight)
      offsetY += sliceHeight
      page += 1
    }
    return pdf.output('blob')
  } finally {
    host.remove()
  }
}

export async function saveMindmateReplyToLibrary(content: string): Promise<boolean> {
  const title = mindmateReplyLibraryTitle(content)
  const blob = await renderReplyPdfBlob(content)
  const sheetId = await saveLibraryLearningSheet({
    blob,
    filename: mindmateReplyLibraryFilename(title),
    title,
  })
  return Boolean(sheetId)
}
