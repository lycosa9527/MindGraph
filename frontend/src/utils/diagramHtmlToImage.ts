/**
 * Shared html-to-image settings for diagram canvas export (PNG/SVG/PDF thumbnails).
 * Keeps rasterization consistent and excludes UI chrome that should not appear in files.
 *
 * Diagram nodes may show Markdown + KaTeX; KaTeX fonts load via global CSS. Export uses
 * waitForExportFonts() + document.fonts.ready so formulas rasterize reliably.
 */
/** Options shape shared by html-to-image export helpers (avoids static import). */
export interface HtmlToImageOptions {
  backgroundColor?: string
  pixelRatio?: number
  style?: Record<string, string>
  filter?: (node: Node) => boolean
  cacheBust?: boolean
  includeQueryParams?: boolean
  fontEmbedCSS?: string
  skipFonts?: boolean
}

export type DiagramCanvasCaptureOptions = Partial<HtmlToImageOptions>

/** Wait until after the next two animation frames (layout + paint after Vue/DOM updates). */
export function waitForNextPaint(): Promise<void> {
  return new Promise((resolve) => {
    requestAnimationFrame(() => {
      requestAnimationFrame(() => resolve())
    })
  })
}

function isInsideVueFlowMinimap(node: Node): boolean {
  return node instanceof HTMLElement && Boolean(node.closest('.vue-flow__minimap'))
}

function isVueFlowBackgroundNode(node: Node): boolean {
  return node instanceof HTMLElement && Boolean(node.closest('.vue-flow__background'))
}

/**
 * Invisible interactive chrome (0×0 connection handles, transparent SVG hit paths,
 * hidden drag handles) that adds 1,200+ redundant DOM/SVG clones on concept maps
 * without painting any visible pixels in exported images or learning sheets.
 */
const EXPORT_IGNORED_INTERACTIVE_SELECTOR = [
  '.vue-flow__handle',
  '.curved-edge-segment-hit',
  '.curved-edge-tab-rec-overlay',
  '[data-mg-concept-link-handle]',
  '[data-mg-concept-curve-handle]',
].join(', ')

export function isExportIgnoredInteractiveChrome(node: Node): boolean {
  if (!(node instanceof Element)) return false
  return node.matches(EXPORT_IGNORED_INTERACTIVE_SELECTOR)
}

export function getDiagramCanvasHtmlToImageOptions(
  overrides?: DiagramCanvasCaptureOptions
): HtmlToImageOptions {
  const { style: styleOverride, ...restOverrides } = overrides ?? {}
  return {
    backgroundColor: '#ffffff',
    pixelRatio: 2,
    style: {
      transform: 'none',
      ...styleOverride,
    },
    filter: (node: Node) =>
      !isInsideVueFlowMinimap(node) && !isExportIgnoredInteractiveChrome(node),
    ...restOverrides,
  }
}

/**
 * PDF capture — transparent canvas, no dot grid.
 * Same sharp ratio as PNG; ``compressRasterDataUrlForA4Pdf`` caps the embedded size.
 * Pass ``pixelRatio: 1`` for a lightweight on-screen preview.
 */
export function getDiagramCanvasPdfHtmlToImageOptions(
  overrides?: DiagramCanvasCaptureOptions
): HtmlToImageOptions {
  const { style: styleOverride, ...restOverrides } = overrides ?? {}
  return {
    backgroundColor: undefined,
    pixelRatio: 2,
    style: {
      transform: 'none',
      ...styleOverride,
    },
    filter: (node: Node) =>
      !isInsideVueFlowMinimap(node) &&
      !isVueFlowBackgroundNode(node) &&
      !isExportIgnoredInteractiveChrome(node),
    ...restOverrides,
  }
}
