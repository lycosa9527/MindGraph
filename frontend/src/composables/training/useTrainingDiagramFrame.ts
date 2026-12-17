/**
 * Keeps the slide frame and the diagram on the same rectangle.
 * A wheel zoom or pan moves the frame onto the ink. Dragging the frame
 * scales or moves the diagram so the ink fills that frame.
 */
import { nextTick, onUnmounted, watch } from 'vue'

import {
  DIAGRAM_FRAME_PAD_PX,
  diagramBoxFromContent,
  diagramFramesNear,
  diagramRendersInLayoutCanvas,
  viewportFillingBox,
  viewportHoldingInk,
  zoomFillingBox,
} from '@/config/trainingDiagramFrame'
import { diagramBox } from '@/config/trainingSlideLayouts'
import type { DiagramSession } from '@/stores/diagram'
import type { TrainingCourseStep } from '@/types/training'
import {
  type DiagramExportFlowRect,
  measureDiagramExportContentBounds,
} from '@/utils/diagramExportContentBounds'
import { assignTrainingStepField } from '@/utils/trainingStepPatch'

import { trainingStepKey } from './builderDiagramBridge'
import { diagramFrameDragging, diagramFrameHold, diagramFrameReady } from './diagramFramePlacement'

const FIT_ANIMATION_MS = 320
const FRAME_SYNC_MS = 32

/**
 * How long to wait before the frame hugs ink.
 * Null keeps a fit animation's wait: zoom ticks during that fit must not hug early.
 * `frame` hugs on the next frame, for a wheel gesture.
 */
export function diagramFrameSyncWait(
  animate: boolean,
  settlingFit: boolean,
  gesture: boolean
): number | 'frame' | null {
  if (!animate && settlingFit) return null
  if (!animate && gesture) return 'frame'
  return animate ? FIT_ANIMATION_MS : FRAME_SYNC_MS
}

export function useTrainingDiagramFrame(options: {
  active: () => boolean
  step: () => TrainingCourseStep | null | undefined
  host: () => HTMLElement | null
  session: () => DiagramSession | null
  refit: () => void
}): void {
  let timer = 0
  let raf = 0
  let attempts = 0
  let echo = false
  let gesture = false
  let settlingFit = false
  let gestureTimer = 0
  let viewportKnown = false
  let viewport = { x: 0, y: 0, zoom: 1 }
  let dragFlow: DiagramExportFlowRect | null = null
  let dragSize = ''
  /** Thinking maps and mind maps hug ink only after the whole diagram has fitted. */
  let fittedCanvas = ''

  if (options.active()) diagramFrameReady.value = false

  function canvasOf(host: HTMLElement): HTMLElement | null {
    const canvas = host.querySelector('.vue-flow')
    return canvas instanceof HTMLElement ? canvas : null
  }

  function inkBox(host: HTMLElement): {
    box: NonNullable<ReturnType<typeof diagramBoxFromContent>>
    flow: DiagramExportFlowRect
  } | null {
    const canvas = canvasOf(host)
    if (!canvas || !(viewport.zoom > 0)) return null
    const tight = measureDiagramExportContentBounds(host, 0)
    if (!tight) return null
    const canvasRect = canvas.getBoundingClientRect()
    const hostRect = host.getBoundingClientRect()
    const pad = DIAGRAM_FRAME_PAD_PX
    const rawLeft = tight.left - pad
    const rawTop = tight.top - pad
    const left = Math.max(0, rawLeft)
    const top = Math.max(0, rawTop)
    const right = Math.min(hostRect.width, rawLeft + tight.width + pad * 2)
    const bottom = Math.min(hostRect.height, rawTop + tight.height + pad * 2)
    const box = diagramBoxFromContent(hostRect.width, hostRect.height, {
      left,
      top,
      width: Math.max(1, right - left),
      height: Math.max(1, bottom - top),
    })
    if (!box) return null
    const originX = canvasRect.left - hostRect.left
    const originY = canvasRect.top - hostRect.top
    return {
      box,
      flow: {
        x: (tight.left - originX - viewport.x) / viewport.zoom,
        y: (tight.top - originY - viewport.y) / viewport.zoom,
        width: Math.max(1, tight.width / viewport.zoom),
        height: Math.max(1, tight.height / viewport.zoom),
      },
    }
  }

  function pinViewport(next: { x: number; y: number; zoom: number }): void {
    const session = options.session()
    if (!session) return
    echo = true
    viewport = { x: next.x, y: next.y, zoom: next.zoom }
    viewportKnown = true
    session.viewBus.emit('view:viewport_apply_requested', next)
    window.setTimeout(() => {
      echo = false
    }, 80)
  }

  function holdViewport(
    host: HTMLElement,
    box: NonNullable<ReturnType<typeof diagramBoxFromContent>>
  ): { x: number; y: number; zoom: number } | null {
    const canvas = canvasOf(host)
    if (!canvas) return null
    const hostRect = host.getBoundingClientRect()
    const canvasRect = canvas.getBoundingClientRect()
    return viewportHoldingInk(
      viewport,
      {
        x: canvasRect.left - hostRect.left,
        y: canvasRect.top - hostRect.top,
      },
      {
        x: ((box.x - box.w / 2) / 100) * hostRect.width,
        y: ((box.y - box.h / 2) / 100) * hostRect.height,
      }
    )
  }

  function framing(): boolean {
    return options.active() && !options.step()?.full_canvas
  }

  function syncFrame(): void {
    if (!framing() || diagramFrameDragging.value || diagramFrameHold.value || !viewportKnown) {
      return
    }
    const step = options.step()
    const host = options.host()
    if (!step || !host) return
    const frame = inkBox(host)
    if (!frame) {
      if (attempts < 8) {
        attempts += 1
        window.requestAnimationFrame(syncFrame)
      }
      return
    }
    attempts = 0
    diagramFrameReady.value = true
    if (diagramFramesNear(diagramBox(step), frame.box)) return
    const hold = holdViewport(host, frame.box)
    const stamp = { x: viewport.x, y: viewport.y, zoom: viewport.zoom }
    assignTrainingStepField(step, 'diagram_box', frame.box)
    if (!hold) return
    void nextTick().then(() => {
      if (!framing() || diagramFrameDragging.value) return
      if (viewport.x !== stamp.x || viewport.y !== stamp.y || viewport.zoom !== stamp.zoom) return
      pinViewport(hold)
    })
  }

  function schedule(animate: boolean): void {
    if (!framing()) {
      window.clearTimeout(timer)
      settlingFit = false
      if (raf) {
        window.cancelAnimationFrame(raf)
        raf = 0
      }
      return
    }
    attempts = 0
    const wait = diagramFrameSyncWait(animate, settlingFit, gesture)
    if (wait === null) return
    if (wait === 'frame') {
      window.clearTimeout(timer)
      if (raf) return
      raf = window.requestAnimationFrame(() => {
        raf = 0
        syncFrame()
      })
      return
    }
    window.clearTimeout(timer)
    if (raf) {
      window.cancelAnimationFrame(raf)
      raf = 0
    }
    settlingFit = animate
    timer = window.setTimeout(() => {
      settlingFit = false
      window.requestAnimationFrame(syncFrame)
    }, wait)
  }

  function armGesture(): void {
    gesture = true
    window.clearTimeout(gestureTimer)
    gestureTimer = window.setTimeout(() => {
      gesture = false
    }, 180)
  }

  function watchGestures(host: HTMLElement): () => void {
    const onWheel = (): void => {
      armGesture()
    }
    const onPointerDown = (event: PointerEvent): void => {
      if (event.button === 0 || event.button === 1) armGesture()
    }
    host.addEventListener('wheel', onWheel, { capture: true, passive: true })
    host.addEventListener('pointerdown', onPointerDown, { capture: true })
    return () => {
      host.removeEventListener('wheel', onWheel, { capture: true })
      host.removeEventListener('pointerdown', onPointerDown, { capture: true })
    }
  }

  function applyDragZoom(box: { w: number; h: number }): void {
    const host = options.host()
    if (!host || !dragFlow) return
    const rect = host.getBoundingClientRect()
    const zoom = zoomFillingBox(
      dragFlow,
      (box.w / 100) * rect.width,
      (box.h / 100) * rect.height,
      DIAGRAM_FRAME_PAD_PX
    )
    const next = viewportFillingBox(dragFlow, zoom, DIAGRAM_FRAME_PAD_PX)
    void nextTick().then(() => {
      if (diagramFrameDragging.value && dragFlow) pinViewport(next)
    })
  }

  watch(
    () => options.host(),
    (host, _previous, onCleanup) => {
      if (!host) return
      onCleanup(watchGestures(host))
    }
  )

  watch(diagramFrameHold, (held, was) => {
    if (was && !held) schedule(false)
  })

  watch(diagramFrameDragging, (on) => {
    if (on) {
      const host = options.host()
      dragFlow = host ? (inkBox(host)?.flow ?? null) : null
      dragSize = ''
      return
    }
    dragFlow = null
    schedule(false)
  })

  watch(
    () => options.step()?.diagram_box,
    (box) => {
      if (!diagramFrameDragging.value || !box || !dragFlow) return
      const size = `${box.w}:${box.h}`
      if (size === dragSize) return
      dragSize = size
      applyDragZoom(box)
    }
  )

  watch(
    () => Boolean(options.step()?.full_canvas),
    (on) => {
      if (!on) return
      window.clearTimeout(timer)
      if (raf) {
        window.cancelAnimationFrame(raf)
        raf = 0
      }
      diagramFrameReady.value = false
    }
  )

  watch(
    () =>
      `${trainingStepKey(options.step())}|${options.step()?.layout ?? ''}|${
        options.step()?.diagram_type ?? ''
      }`,
    (next, prev) => {
      if (!prev) return
      const step = options.step()
      diagramFrameReady.value = false
      if (!step) return
      const prevParts = prev.split('|')
      const nextParts = next.split('|')
      if (prevParts[0] !== nextParts[0]) {
        window.clearTimeout(timer)
        settlingFit = false
        if (raf) {
          window.cancelAnimationFrame(raf)
          raf = 0
        }
        return
      }
      if (prevParts[1] === nextParts[1] && prevParts[2] === nextParts[2]) return
      options.refit()
    }
  )

  watch(
    () => options.session(),
    (session, _previous, onCleanup) => {
      if (!session) return
      const stopFit = session.viewBus.on('view:fit_completed', (payload) => {
        if (diagramFrameHold.value) return
        const step = options.step()
        if (step && diagramRendersInLayoutCanvas(step.diagram_type)) {
          fittedCanvas = `${trainingStepKey(step)}|${step.layout ?? ''}|${step.diagram_type ?? ''}`
        }
        schedule(Boolean(payload.animate))
      })
      const stopZoom = session.viewBus.on('view:zoom_changed', (payload) => {
        if (typeof payload.zoom === 'number') {
          viewportKnown = true
          viewport = {
            x: payload.x ?? viewport.x,
            y: payload.y ?? viewport.y,
            zoom: payload.zoom,
          }
        }
        if (diagramFrameDragging.value || diagramFrameHold.value) return
        if (echo) {
          echo = false
          return
        }
        const step = options.step()
        if (step && diagramRendersInLayoutCanvas(step.diagram_type)) {
          const key = `${trainingStepKey(step)}|${step.layout ?? ''}|${step.diagram_type ?? ''}`
          if (fittedCanvas !== key) return
        }
        schedule(false)
      })
      onCleanup(() => {
        stopFit()
        stopZoom()
        window.clearTimeout(timer)
        if (raf) window.cancelAnimationFrame(raf)
        raf = 0
      })
    }
  )

  onUnmounted(() => {
    window.clearTimeout(timer)
    window.clearTimeout(gestureTimer)
    settlingFit = false
    if (raf) window.cancelAnimationFrame(raf)
  })
}
