/**
 * Sizes the diagram frame to the largest rectangle that fits on the slide
 * and returns the viewport that fills that frame. One step, no fit animation.
 */
import {
  DIAGRAM_FRAME_PAD_PX,
  maximizedDiagramFrame,
  viewportFillingBox,
} from '@/config/trainingDiagramFrame'
import type { TrainingBox } from '@/types/training'
import { measureDiagramExportContentBounds } from '@/utils/diagramExportContentBounds'

export function fitDiagramToSlide(host: HTMLElement): {
  box: TrainingBox
  viewport: { x: number; y: number; zoom: number }
} | null {
  const canvas = host.querySelector('.vue-flow')
  const pane = host.querySelector('.vue-flow__viewport')
  if (!(canvas instanceof HTMLElement) || !(pane instanceof HTMLElement)) return null
  const viewport = readViewport(pane)
  const tight = measureDiagramExportContentBounds(host, 0)
  if (!viewport || !tight) return null
  const hostRect = host.getBoundingClientRect()
  const canvasRect = canvas.getBoundingClientRect()
  const originX = canvasRect.left - hostRect.left
  const originY = canvasRect.top - hostRect.top
  const flow = {
    x: (tight.left - originX - viewport.x) / viewport.zoom,
    y: (tight.top - originY - viewport.y) / viewport.zoom,
    width: Math.max(1, tight.width / viewport.zoom),
    height: Math.max(1, tight.height / viewport.zoom),
  }
  const fitted = maximizedDiagramFrame(hostRect.width, hostRect.height, flow, DIAGRAM_FRAME_PAD_PX)
  if (!fitted) return null
  return { box: fitted.box, viewport: viewportFillingBox(flow, fitted.zoom, DIAGRAM_FRAME_PAD_PX) }
}

function readViewport(pane: HTMLElement): { x: number; y: number; zoom: number } | null {
  const raw = getComputedStyle(pane).transform
  if (!raw || raw === 'none') return { x: 0, y: 0, zoom: 1 }
  const match = /matrix\(([^)]+)\)/.exec(raw)
  if (!match) return null
  const parts = match[1].split(',').map((part) => Number(part.trim()))
  const zoom = parts[0]
  const x = parts[4]
  const y = parts[5]
  if (!(zoom > 0) || !Number.isFinite(x) || !Number.isFinite(y)) return null
  return { x, y, zoom }
}
