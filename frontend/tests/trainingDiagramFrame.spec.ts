import { describe, expect, it } from 'vitest'

import {
  DIAGRAM_FRAME_SIZED_ATTR,
  tightFitResizeIsFrame,
} from '@/composables/diagramCanvas/tightFitResize'
import { resizeDiagramBox } from '@/composables/training/useDiagramBoxPointer'
import { diagramFrameSyncWait } from '@/composables/training/useTrainingDiagramFrame'
import {
  diagramBoxFromContent,
  diagramFramesNear,
  maximizedDiagramFrame,
  viewportFillingBox,
  viewportHoldingInk,
  zoomFillingBox,
} from '@/config/trainingDiagramFrame'

describe('diagram frame', () => {
  it('turns screen ink into a page box around the nodes', () => {
    const box = diagramBoxFromContent(1000, 500, {
      left: 200,
      top: 50,
      width: 400,
      height: 400,
    })
    expect(box).toEqual({ x: 40, y: 50, w: 40, h: 80 })
  })

  it('keeps a fitted frame on the page', () => {
    const box = diagramBoxFromContent(100, 100, {
      left: -10,
      top: 0,
      width: 130,
      height: 40,
    })
    expect(box?.x).toBeGreaterThanOrEqual((box?.w ?? 0) / 2)
    expect(box?.w).toBeLessThanOrEqual(100)
  })

  it('treats nearly equal frames as the same rectangle', () => {
    expect(
      diagramFramesNear({ x: 10, y: 10, w: 20, h: 20 }, { x: 10.2, y: 10.1, w: 20, h: 20 })
    ).toBe(true)
  })

  it('keeps ink still when the frame moves', () => {
    expect(
      viewportHoldingInk({ x: 10, y: 20, zoom: 1.5 }, { x: 100, y: 80 }, { x: 40, y: 30 })
    ).toEqual({ x: 70, y: 70, zoom: 1.5 })
  })

  it('pins flow ink inside the frame at the current zoom', () => {
    expect(viewportFillingBox({ x: 40, y: 20, width: 200, height: 100 }, 2, 8)).toEqual({
      x: -72,
      y: -32,
      zoom: 2,
    })
  })

  it('maximizes the ink on the slide without stretching it', () => {
    const fitted = maximizedDiagramFrame(1000, 500, { x: 10, y: 20, width: 200, height: 100 }, 8)
    expect(fitted?.zoom).toBe(4)
    expect(fitted?.box.x).toBe(50)
    expect(fitted?.box.y).toBe(50)
    expect(fitted?.box.w).toBe(81.6)
    expect(fitted?.box.h).toBe(83.2)
  })

  it('scales the diagram to fill a resized frame', () => {
    const zoom = zoomFillingBox({ x: 0, y: 0, width: 200, height: 100 }, 416, 216, 8)
    expect(zoom).toBe(2)
  })

  it('lets a fit animation finish before the frame hugs the ink', () => {
    expect(diagramFrameSyncWait(true, false, false)).toBe(320)
    expect(diagramFrameSyncWait(false, true, true)).toBeNull()
    expect(diagramFrameSyncWait(false, false, true)).toBe('frame')
    expect(diagramFrameSyncWait(false, false, false)).toBe(32)
  })

  it('treats only a canvas inside a slide frame as frame-sized', () => {
    const frame = document.createElement('div')
    frame.setAttribute(DIAGRAM_FRAME_SIZED_ATTR, '')
    const canvas = document.createElement('div')
    frame.appendChild(canvas)
    const other = document.createElement('div')
    expect(tightFitResizeIsFrame(canvas)).toBe(true)
    expect(tightFitResizeIsFrame(other)).toBe(false)
  })

  it('keeps the diagram center when Ctrl resizes the frame', () => {
    const box = { x: 40, y: 50, w: 40, h: 20 }
    expect(resizeDiagramBox(box, 40, 20, false)).toEqual({ x: 60, y: 60, w: 80, h: 40 })
    expect(resizeDiagramBox(box, 40, 20, true)).toEqual({ x: 40, y: 50, w: 80, h: 40 })
  })
})
