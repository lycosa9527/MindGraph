/**
 * Refit an embedded preview when its box changes size.
 * Kept beside the canvas fit module so that file stays under 800 lines.
 *
 * A course-builder frame sizes the canvas inside the preview that carries
 * `data-diagram-frame`. Hugging the ink, or dragging that frame, changes the
 * box. Fitting that canvas again zooms out to re-add padding, the next hug is
 * smaller, and the diagram shrinks until the minimum box. Other previews
 * still refit when their own box changes.
 */
import type { Ref } from 'vue'
import { onBeforeUnmount, onMounted, watch } from 'vue'

/** Present on a preview whose slide frame sizes the canvas inside it. */
export const DIAGRAM_FRAME_SIZED_ATTR = 'data-diagram-frame'

export function tightFitResizeIsFrame(node: HTMLElement): boolean {
  return node.closest(`[${DIAGRAM_FRAME_SIZED_ATTR}]`) !== null
}

export function bindTightFitBoxResize(
  tightFit: Ref<boolean>,
  canvasContainer: Ref<HTMLElement | null>,
  ready: () => boolean,
  hasNodes: () => boolean,
  onResize: () => void
): void {
  let observer: ResizeObserver | null = null
  let timer: ReturnType<typeof setTimeout> | null = null
  let boxW = 0
  let boxH = 0

  function disconnect(): void {
    observer?.disconnect()
    observer = null
    if (timer) {
      clearTimeout(timer)
      timer = null
    }
  }

  function bind(el: HTMLElement): void {
    disconnect()
    if (!tightFit.value || typeof ResizeObserver === 'undefined') return
    boxW = el.clientWidth
    boxH = el.clientHeight
    observer = new ResizeObserver(() => {
      const node = canvasContainer.value
      if (!node || !tightFit.value || !ready()) return
      if (!hasNodes()) return
      const width = node.clientWidth
      const height = node.clientHeight
      if (width < 8 || height < 8) return
      if (Math.abs(width - boxW) < 12 && Math.abs(height - boxH) < 12) return
      boxW = width
      boxH = height
      if (timer) clearTimeout(timer)
      if (tightFitResizeIsFrame(node)) {
        timer = null
        return
      }
      timer = setTimeout(() => {
        timer = null
        if (tightFitResizeIsFrame(node)) return
        onResize()
      }, 60)
    })
    observer.observe(el)
  }

  onMounted(() => {
    if (canvasContainer.value) bind(canvasContainer.value)
  })

  watch(canvasContainer, (el) => {
    if (el) bind(el)
  })

  onBeforeUnmount(disconnect)
}
