/**
 * The slide frame around a diagram. It tracks painted ink, not the 16:9 page.
 * Circle, bubble, and double-bubble frames are the outer circles.
 * Multi-flow includes the arrows past the topic. Flow and bridge include the
 * turn that steps outside the node row. Brace and tree include the bracket
 * and the footer. Mind maps include branches, underlines, summaries, and
 * association curves. Concept maps include relationship labels.
 */
import { clampDiagramBox } from '@/config/trainingSlideLayouts'
import { FIT_PADDING, ZOOM } from '@/config/uiConfig'
import type { TrainingBox } from '@/types/training'
import type {
  DiagramExportContentBounds,
  DiagramExportFlowRect,
} from '@/utils/diagramExportContentBounds'

/** Matches the embed fit inset, so the frame lands on the fitted ink. */
export const DIAGRAM_FRAME_PAD_PX = FIT_PADDING.EMBED_PREVIEW_PX

/**
 * Thinking maps and mind maps open in the layout canvas, then the dashed box
 * hugs their ink. Concept maps stay on the ink frame from the first paint.
 */
const LAYOUT_CANVAS_TYPES = new Set([
  'circle_map',
  'bubble_map',
  'double_bubble_map',
  'tree_map',
  'brace_map',
  'flow_map',
  'multi_flow_map',
  'bridge_map',
  'mindmap',
  'mind_map',
])

export function diagramRendersInLayoutCanvas(type: string | null | undefined): boolean {
  return Boolean(type && LAYOUT_CANVAS_TYPES.has(type))
}

const FRAME_EPSILON = 0.25

export function diagramBoxFromContent(
  hostWidth: number,
  hostHeight: number,
  bounds: DiagramExportContentBounds
): TrainingBox | null {
  if (hostWidth < 1 || hostHeight < 1) return null
  const w = (bounds.width / hostWidth) * 100
  const h = (bounds.height / hostHeight) * 100
  if (!(w > 0) || !(h > 0)) return null
  const x = (bounds.left / hostWidth) * 100 + w / 2
  const y = (bounds.top / hostHeight) * 100 + h / 2
  return clampDiagramBox({ x, y, w, h })
}

export function diagramFramesNear(a: TrainingBox, b: TrainingBox): boolean {
  return (
    Math.abs(a.x - b.x) <= FRAME_EPSILON &&
    Math.abs(a.y - b.y) <= FRAME_EPSILON &&
    Math.abs(a.w - b.w) <= FRAME_EPSILON &&
    Math.abs(a.h - b.h) <= FRAME_EPSILON
  )
}

/**
 * Keeps ink on the same screen pixels when the frame moves.
 * `canvasOrigin` and `boxOrigin` are the current canvas and the next frame,
 * both measured from the page's top-left.
 */
export function viewportHoldingInk(
  viewport: { x: number; y: number; zoom: number },
  canvasOrigin: { x: number; y: number },
  boxOrigin: { x: number; y: number }
): { x: number; y: number; zoom: number } {
  return {
    x: viewport.x + canvasOrigin.x - boxOrigin.x,
    y: viewport.y + canvasOrigin.y - boxOrigin.y,
    zoom: viewport.zoom,
  }
}

/** Places flow ink `pad` pixels inside the frame at a uniform zoom. */
export function viewportFillingBox(
  flow: DiagramExportFlowRect,
  zoom: number,
  pad: number
): { x: number; y: number; zoom: number } {
  return {
    x: pad - flow.x * zoom,
    y: pad - flow.y * zoom,
    zoom,
  }
}

/**
 * Largest frame that keeps the ink's shape and still sits on the slide.
 * The frame is centered. `zoom` fills that frame, leaving `pad` inside it.
 */
export function maximizedDiagramFrame(
  hostWidth: number,
  hostHeight: number,
  flow: DiagramExportFlowRect,
  pad: number
): { box: TrainingBox; zoom: number } | null {
  if (!(flow.width > 0) || !(flow.height > 0)) return null
  const zoom = zoomFillingBox(flow, hostWidth, hostHeight, pad)
  const width = flow.width * zoom + pad * 2
  const height = flow.height * zoom + pad * 2
  const box = diagramBoxFromContent(hostWidth, hostHeight, {
    left: (hostWidth - width) / 2,
    top: (hostHeight - height) / 2,
    width,
    height,
  })
  if (!box) return null
  return { box, zoom }
}

/** Zoom that fits flow ink inside a frame, leaving `pad` on every side. */
export function zoomFillingBox(
  flow: DiagramExportFlowRect,
  boxWidth: number,
  boxHeight: number,
  pad: number
): number {
  const innerW = Math.max(1, boxWidth - pad * 2)
  const innerH = Math.max(1, boxHeight - pad * 2)
  const zoom = Math.min(innerW / Math.max(1, flow.width), innerH / Math.max(1, flow.height))
  return Math.min(ZOOM.MAX, Math.max(ZOOM.MIN, zoom))
}
