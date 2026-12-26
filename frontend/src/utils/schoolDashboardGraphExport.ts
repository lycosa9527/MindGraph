/**
 * Capture school-dashboard graph cards on the active analysis tab and pack them as a ZIP.
 */
import { dataUrlToBlob, deliverExportFile } from '@/utils/deliverExportFile'
import { loadHtmlToImageModule } from '@/utils/diagramExportHtmlToImage'
import { loadChartJs } from '@/utils/lazyChartJs'

const GRAPH_CARD_SELECTOR = '[data-school-dashboard-graph]'
const CHART_WAIT_MS = 8000
const CHART_POLL_MS = 80
export const SCHOOL_DASHBOARD_GRAPH_CAPTURE_PIXEL_RATIO = 3

export function collectSchoolDashboardGraphCards(root: ParentNode): HTMLElement[] {
  return [...root.querySelectorAll<HTMLElement>(GRAPH_CARD_SELECTOR)]
}

const UNSAFE_FILENAME_CHARS = new Set(['<', '>', ':', '"', '/', '\\', '|', '?', '*'])

function replaceUnsafeFilenameChars(value: string): string {
  let cleaned = ''
  for (const char of value) {
    const code = char.charCodeAt(0)
    cleaned += code < 32 || UNSAFE_FILENAME_CHARS.has(char) ? ' ' : char
  }
  return cleaned
}

export function sanitizeExportFilenamePart(value: string, fallback: string): string {
  const cleaned = replaceUnsafeFilenameChars(value).replace(/\s+/g, ' ').trim().slice(0, 80)
  return cleaned || fallback
}

export function schoolDashboardGraphPngName(index: number, title: string): string {
  const prefix = String(index + 1).padStart(2, '0')
  return `${prefix}-${sanitizeExportFilenamePart(title, `graph-${prefix}`)}.png`
}

export function schoolDashboardGraphZipName(parts: {
  orgName: string
  tabLabel: string
  year: string
}): string {
  const org = sanitizeExportFilenamePart(parts.orgName, 'school')
  const tab = sanitizeExportFilenamePart(parts.tabLabel, 'graphs')
  const year = sanitizeExportFilenamePart(parts.year, '')
  return year ? `${org}-${tab}-${year}.zip` : `${org}-${tab}.zip`
}

export function graphCardTitle(card: HTMLElement): string {
  const primary = card.querySelector('.swiss-stat-card__title .i18n-label__primary')
  const raw =
    primary?.textContent || card.querySelector('.swiss-stat-card__title')?.textContent || ''
  return raw.replace(/\s+/g, ' ').trim()
}

export function readSchoolDashboardGraphYear(root: ParentNode): string {
  if (root instanceof HTMLElement) {
    const own = (root.dataset.schoolDashboardYear || '').trim()
    if (own) {
      return own
    }
  }
  const host = root.querySelector<HTMLElement>('[data-school-dashboard-year]')
  return (host?.dataset.schoolDashboardYear || '').trim()
}

function canvasesReady(cards: HTMLElement[]): boolean {
  const canvases = cards.flatMap((card) => [...card.querySelectorAll('canvas')])
  if (canvases.length === 0) {
    return true
  }
  return canvases.every((canvas) => canvas.width > 0 && canvas.height > 0)
}

async function waitForSchoolDashboardGraphCharts(
  cards: HTMLElement[],
  timeoutMs = CHART_WAIT_MS
): Promise<void> {
  const started = Date.now()
  while (Date.now() - started < timeoutMs) {
    if (canvasesReady(cards)) {
      return
    }
    await new Promise((resolve) => {
      window.setTimeout(resolve, CHART_POLL_MS)
    })
  }
  throw new Error('school dashboard graphs are not ready')
}

function waitForNextPaint(): Promise<void> {
  return new Promise((resolve) => {
    window.requestAnimationFrame(() => {
      window.requestAnimationFrame(() => {
        resolve()
      })
    })
  })
}

async function waitForGraphExportFonts(): Promise<void> {
  if (document.fonts?.ready) {
    await document.fonts.ready
  }
}

function flattenCardCorners(card: HTMLElement): () => void {
  const previousRadius = card.style.borderRadius
  const previousShadow = card.style.boxShadow
  card.style.borderRadius = '0px'
  card.style.boxShadow = 'none'
  return () => {
    card.style.borderRadius = previousRadius
    card.style.boxShadow = previousShadow
  }
}

async function sharpenCardCharts(card: HTMLElement, pixelRatio: number): Promise<() => void> {
  const Chart = await loadChartJs()
  const restorers: Array<() => void> = []
  for (const canvas of card.querySelectorAll('canvas')) {
    const chart = Chart.getChart(canvas)
    if (!chart) {
      continue
    }
    const previousRatio = chart.options.devicePixelRatio
    chart.options.devicePixelRatio = pixelRatio
    chart.resize()
    restorers.push(() => {
      chart.options.devicePixelRatio = previousRatio
      chart.resize()
    })
  }
  if (restorers.length > 0) {
    await waitForNextPaint()
  }
  return () => {
    for (const restore of restorers) {
      restore()
    }
  }
}

function replaceCardCanvasesWithImages(card: HTMLElement): () => void {
  const restorers: Array<() => void> = []
  for (const canvas of card.querySelectorAll('canvas')) {
    const parent = canvas.parentElement
    if (!parent) {
      continue
    }
    const image = document.createElement('img')
    image.src = canvas.toDataURL('image/png')
    image.alt = ''
    image.width = canvas.width
    image.height = canvas.height
    image.style.width = `${canvas.clientWidth || canvas.width}px`
    image.style.height = `${canvas.clientHeight || canvas.height}px`
    image.style.display = 'block'
    canvas.style.display = 'none'
    parent.appendChild(image)
    restorers.push(() => {
      image.remove()
      canvas.style.display = ''
    })
  }
  return () => {
    for (const restore of restorers) {
      restore()
    }
  }
}

async function captureGraphCardPng(card: HTMLElement): Promise<Uint8Array> {
  const restoreCorners = flattenCardCorners(card)
  let restoreCharts = (): void => undefined
  let restoreImages = (): void => undefined
  try {
    restoreCharts = await sharpenCardCharts(card, SCHOOL_DASHBOARD_GRAPH_CAPTURE_PIXEL_RATIO)
    restoreImages = replaceCardCanvasesWithImages(card)
    const { toPng } = await loadHtmlToImageModule()
    const dataUrl = await toPng(card, {
      backgroundColor: '#ffffff',
      pixelRatio: SCHOOL_DASHBOARD_GRAPH_CAPTURE_PIXEL_RATIO,
      cacheBust: false,
      style: {
        borderRadius: '0px',
        boxShadow: 'none',
      },
    })
    const blob = dataUrlToBlob(dataUrl)
    return new Uint8Array(await blob.arrayBuffer())
  } finally {
    restoreImages()
    restoreCharts()
    restoreCorners()
  }
}

export async function packSchoolDashboardGraphZip(cards: HTMLElement[]): Promise<Uint8Array> {
  await waitForSchoolDashboardGraphCharts(cards)
  await waitForGraphExportFonts()
  const packed: Record<string, Uint8Array> = {}
  for (const [index, card] of cards.entries()) {
    packed[schoolDashboardGraphPngName(index, graphCardTitle(card))] =
      await captureGraphCardPng(card)
  }
  const { zipSync } = await import('fflate')
  return zipSync(packed)
}

export async function exportSchoolDashboardGraphsZip(options: {
  orgName: string
  tabLabel: string
}): Promise<'exported' | 'empty' | 'cancelled'> {
  const root = document.querySelector('.school-activity-tab')
  if (!root) {
    return 'empty'
  }
  const cards = collectSchoolDashboardGraphCards(root)
  if (cards.length === 0) {
    return 'empty'
  }
  const zipped = await packSchoolDashboardGraphZip(cards)
  const filename = schoolDashboardGraphZipName({
    orgName: options.orgName,
    tabLabel: options.tabLabel,
    year: readSchoolDashboardGraphYear(root),
  })
  const zipBytes = new Uint8Array(zipped.byteLength)
  zipBytes.set(zipped)
  const delivered = await deliverExportFile(
    new Blob([zipBytes], { type: 'application/zip' }),
    filename
  )
  return delivered === 'cancelled' ? 'cancelled' : 'exported'
}
