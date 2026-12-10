/**
 * A few mice report the wheel click as Browser Back or Forward. Chrome holds
 * that history step until the drag ends, so the canvas returns to the gallery
 * on the drop. While the left button is down, and for a short moment after a
 * real drag, those two buttons are cancelled. A back click with the left
 * button up still leaves the page.
 *
 * The plain middle button keeps panning. Its mousedown default (autoscroll)
 * is cancelled on the diagram only, and a wheel click does not end a drag
 * that the left button is still holding. A trackpad scroll while that button
 * is down does not zoom the diagram out from under the drag.
 */
import { onMounted, onUnmounted } from 'vue'

const HISTORY_AFTER_DRAG_MS = 400
const DRAG_MOVE_PX = 4

function isHistoryMouseButton(button: number): boolean {
  return button === 3 || button === 4
}

function leftButtonDown(event: MouseEvent): boolean {
  return (event.buttons & 1) !== 0
}

function isInsideDiagramCanvas(target: EventTarget | null): boolean {
  return target instanceof Element && Boolean(target.closest('.diagram-canvas'))
}

function isTextEntry(target: EventTarget | null): boolean {
  return (
    target instanceof Element &&
    Boolean(target.closest('input, textarea, select, [contenteditable="true"]'))
  )
}

export function attachCanvasMouseButtonGuard(): () => void {
  let originX = 0
  let originY = 0
  let dragged = false
  let historyQuietUntil = 0

  function holdHistory(event: MouseEvent): void {
    event.preventDefault()
    event.stopImmediatePropagation()
  }

  function historyFollowsDrag(event: MouseEvent): boolean {
    if (!isHistoryMouseButton(event.button)) return false
    if (leftButtonDown(event)) return true
    return Date.now() < historyQuietUntil
  }

  const onPointerDown = (event: PointerEvent): void => {
    if (event.pointerType && event.pointerType !== 'mouse') return
    if (!historyFollowsDrag(event)) return
    event.stopImmediatePropagation()
  }

  const onMouseDown = (event: MouseEvent): void => {
    if (event.button === 0) {
      originX = event.clientX
      originY = event.clientY
      dragged = false
      return
    }
    if (historyFollowsDrag(event)) {
      holdHistory(event)
      return
    }
    if (event.button === 1 && isInsideDiagramCanvas(event.target) && !isTextEntry(event.target)) {
      event.preventDefault()
    }
  }

  const onMouseMove = (event: MouseEvent): void => {
    if (dragged || !leftButtonDown(event)) return
    const dx = event.clientX - originX
    const dy = event.clientY - originY
    if (dx * dx + dy * dy > DRAG_MOVE_PX * DRAG_MOVE_PX) dragged = true
  }

  function releaseAuxButton(event: MouseEvent): void {
    if (historyFollowsDrag(event)) {
      holdHistory(event)
      return
    }
    if (event.button === 1 && leftButtonDown(event) && isInsideDiagramCanvas(event.target)) {
      event.preventDefault()
      event.stopImmediatePropagation()
    }
  }

  const onMouseUp = (event: MouseEvent): void => {
    if (event.button === 0) {
      if (dragged) historyQuietUntil = Date.now() + HISTORY_AFTER_DRAG_MS
      dragged = false
      return
    }
    releaseAuxButton(event)
  }

  const onPointerUp = (event: PointerEvent): void => {
    if (event.pointerType && event.pointerType !== 'mouse') return
    if (event.button === 0) return
    releaseAuxButton(event)
  }

  const onWheel = (event: WheelEvent): void => {
    if (!leftButtonDown(event)) return
    if (!isInsideDiagramCanvas(event.target) || isTextEntry(event.target)) return
    event.preventDefault()
    event.stopImmediatePropagation()
  }

  const onAuxClick = (event: MouseEvent): void => {
    if (historyFollowsDrag(event)) {
      holdHistory(event)
      return
    }
    if (event.button === 1 && isInsideDiagramCanvas(event.target) && !isTextEntry(event.target)) {
      event.preventDefault()
    }
  }

  window.addEventListener('pointerdown', onPointerDown, true)
  window.addEventListener('mousedown', onMouseDown, true)
  window.addEventListener('mousemove', onMouseMove, true)
  window.addEventListener('mouseup', onMouseUp, true)
  window.addEventListener('pointerup', onPointerUp, true)
  window.addEventListener('wheel', onWheel, { capture: true, passive: false })
  window.addEventListener('auxclick', onAuxClick, true)

  return () => {
    window.removeEventListener('pointerdown', onPointerDown, true)
    window.removeEventListener('mousedown', onMouseDown, true)
    window.removeEventListener('mousemove', onMouseMove, true)
    window.removeEventListener('mouseup', onMouseUp, true)
    window.removeEventListener('pointerup', onPointerUp, true)
    window.removeEventListener('wheel', onWheel, { capture: true })
    window.removeEventListener('auxclick', onAuxClick, true)
  }
}

export function useCanvasMouseButtonGuard(): void {
  let detach: (() => void) | null = null
  onMounted(() => {
    detach = attachCanvasMouseButtonGuard()
  })
  onUnmounted(() => {
    detach?.()
    detach = null
  })
}
