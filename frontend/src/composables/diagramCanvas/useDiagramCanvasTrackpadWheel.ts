/**
 * Two-finger trackpad swipe pans the diagram on laptop and tablet / board.
 * Pinch and a mouse wheel stay with Vue Flow zoom. The hand tool already pans on wheel.
 */
import { type Ref, onMounted, onUnmounted } from 'vue'

import { canvasInputUsesTrackpadPan } from '@/config/canvasInputMode'
import type { CanvasInputMode } from '@/config/canvasInputMode'
import {
  type CanvasWheelStream,
  classifyCanvasWheel,
  trackpadPanDelta,
} from '@/utils/canvasTrackpadWheel'

type Viewport = { x: number; y: number; zoom: number }

function isTextEntry(target: EventTarget | null): boolean {
  return (
    target instanceof Element &&
    Boolean(target.closest('input, textarea, select, [contenteditable="true"]'))
  )
}

function isNowheel(target: EventTarget | null): boolean {
  return target instanceof Element && Boolean(target.closest('.nowheel'))
}

export function attachCanvasTrackpadWheel(options: {
  canvasContainer: Ref<HTMLElement | null>
  getViewport: () => Viewport
  setViewport: (viewport: Viewport, opts?: { duration?: number }) => void
  inputMode: () => CanvasInputMode
  handToolPan: () => boolean
  canvasFrozen: () => boolean
}): () => void {
  let stream: CanvasWheelStream | null = null

  const onWheel = (event: WheelEvent): void => {
    const root = options.canvasContainer.value
    if (!root || !(event.target instanceof Node) || !root.contains(event.target)) return
    if (!canvasInputUsesTrackpadPan(options.inputMode())) return
    if (options.handToolPan() || options.canvasFrozen()) return
    if (event.buttons & 1) return
    if (isTextEntry(event.target) || isNowheel(event.target)) return

    const now = Date.now()
    const kind = classifyCanvasWheel(event, stream, now)
    stream = { kind, at: now }
    if (kind !== 'trackpad-pan') return

    const delta = trackpadPanDelta(event)
    if (delta.dx === 0 && delta.dy === 0) return
    event.preventDefault()
    event.stopImmediatePropagation()
    const vp = options.getViewport()
    options.setViewport({ x: vp.x - delta.dx, y: vp.y - delta.dy, zoom: vp.zoom }, { duration: 0 })
  }

  window.addEventListener('wheel', onWheel, { capture: true, passive: false })
  return () => {
    window.removeEventListener('wheel', onWheel, { capture: true })
  }
}

export function useDiagramCanvasTrackpadWheel(options: {
  canvasContainer: Ref<HTMLElement | null>
  getViewport: () => Viewport
  setViewport: (viewport: Viewport, opts?: { duration?: number }) => void
  inputMode: () => CanvasInputMode
  handToolPan: () => boolean
  canvasFrozen: () => boolean
}): void {
  let detach: (() => void) | null = null
  onMounted(() => {
    detach = attachCanvasTrackpadWheel(options)
  })
  onUnmounted(() => {
    detach?.()
    detach = null
  })
}
