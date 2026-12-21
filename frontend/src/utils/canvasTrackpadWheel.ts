/**
 * Laptop and board pads send wheel events, not finger TouchEvents.
 * Two-finger swipe pans. Pinch (ctrl/meta + wheel) and a mouse wheel still zoom.
 */

export type CanvasWheelKind = 'pinch-zoom' | 'mouse-zoom' | 'trackpad-pan'

export type CanvasWheelSample = Pick<
  WheelEvent,
  'ctrlKey' | 'metaKey' | 'deltaMode' | 'deltaX' | 'deltaY'
>

export type CanvasWheelStream = {
  kind: CanvasWheelKind
  at: number
}

const STREAM_MS = 90
const MOUSE_TICK_MIN_PX = 80

export function wheelPixels(delta: number, deltaMode: number): number {
  if (deltaMode === 1) return delta * 16
  if (deltaMode === 2) return delta * 400
  return delta
}

export function isPinchWheel(event: Pick<WheelEvent, 'ctrlKey' | 'metaKey'>): boolean {
  return event.ctrlKey || event.metaKey
}

function isMouseWheelTick(event: CanvasWheelSample): boolean {
  if (event.deltaMode !== 0) return true
  if (event.deltaX !== 0) return false
  if (!Number.isInteger(event.deltaX) || !Number.isInteger(event.deltaY)) return false
  return Math.abs(event.deltaY) >= MOUSE_TICK_MIN_PX
}

function freshKind(event: CanvasWheelSample): CanvasWheelKind {
  if (isPinchWheel(event)) return 'pinch-zoom'
  if (isMouseWheelTick(event)) return 'mouse-zoom'
  return 'trackpad-pan'
}

/** Keep a short wheel stream on the same device so a pad swipe does not flip to zoom. */
export function classifyCanvasWheel(
  event: CanvasWheelSample,
  stream: CanvasWheelStream | null,
  now: number
): CanvasWheelKind {
  if (isPinchWheel(event)) return 'pinch-zoom'
  if (stream && now - stream.at <= STREAM_MS && stream.kind === 'trackpad-pan') {
    return 'trackpad-pan'
  }
  return freshKind(event)
}

export function trackpadPanDelta(event: CanvasWheelSample): { dx: number; dy: number } {
  return {
    dx: wheelPixels(event.deltaX, event.deltaMode),
    dy: wheelPixels(event.deltaY, event.deltaMode),
  }
}
