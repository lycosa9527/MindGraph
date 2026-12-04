/**
 * Live link between the diagram frame and the canvas viewport.
 * Wheel zoom moves the frame. Dragging the frame scales or moves the diagram.
 */
import { ref } from 'vue'

/** True while the teacher is dragging the frame, so a zoom cannot overwrite it. */
export const diagramFrameDragging = ref(false)

/** The dashed frame stays hidden until the first ink measurement lands. */
export const diagramFrameReady = ref(false)

/**
 * True while Fit is growing the frame to the slide.
 * Ink measurement waits until that zoom finishes, so it cannot shrink the frame early.
 */
export const diagramFrameHold = ref(false)

let holdTimer = 0

export function holdDiagramFrame(ms: number): void {
  diagramFrameHold.value = true
  window.clearTimeout(holdTimer)
  holdTimer = window.setTimeout(() => {
    diagramFrameHold.value = false
  }, ms)
}
