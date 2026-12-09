/**
 * Drag a box on the empty slide to pick every object inside it.
 * Shift or Ctrl adds them to what is already picked, as in PowerPoint.
 */
import { type Ref, ref } from 'vue'

import {
  type MarkBounds,
  canArrangeOverlay,
  markBounds,
  withGroupMates,
} from '@/composables/training/trainingMarkArrange'
import { overlayClientPercent } from '@/composables/training/trainingOverlayDrag'
import type { TrainingStepOverlay } from '@/types/training'

const MIN_SPAN = 0.5

export function useStepMarkMarquee(options: {
  rootRef: Ref<HTMLElement | null>
  overlays: () => TrainingStepOverlay[]
  picked: () => TrainingStepOverlay[]
  setPicks: (rows: TrainingStepOverlay[]) => void
}) {
  const marquee = ref<MarkBounds | null>(null)
  let from: { x: number; y: number } | null = null
  let adds = false

  function onMove(event: PointerEvent): void {
    const root = options.rootRef.value
    if (!from || !root) return
    const at = overlayClientPercent(root, event.clientX, event.clientY)
    marquee.value = {
      left: Math.min(from.x, at.x),
      top: Math.min(from.y, at.y),
      right: Math.max(from.x, at.x),
      bottom: Math.max(from.y, at.y),
    }
  }

  function stopMarquee(): void {
    window.removeEventListener('pointermove', onMove)
    window.removeEventListener('pointerup', onUp)
    from = null
    marquee.value = null
  }

  function onUp(): void {
    const area = marquee.value
    stopMarquee()
    if (!area || area.right - area.left < MIN_SPAN || area.bottom - area.top < MIN_SPAN) return
    const overlays = options.overlays()
    const inside = overlays.filter((row) => {
      if (!canArrangeOverlay(row)) return false
      const box = markBounds(row)
      return (
        box.left >= area.left &&
        box.right <= area.right &&
        box.top >= area.top &&
        box.bottom <= area.bottom
      )
    })
    if (!inside.length) return
    const rows = withGroupMates(overlays, inside)
    const kept = adds ? options.picked().filter((row) => !rows.includes(row)) : []
    options.setPicks([...kept, ...rows])
  }

  function startMarquee(event: PointerEvent, additive: boolean): void {
    const root = options.rootRef.value
    if (!root) return
    adds = additive
    from = overlayClientPercent(root, event.clientX, event.clientY)
    window.addEventListener('pointermove', onMove)
    window.addEventListener('pointerup', onUp)
  }

  return { marquee, startMarquee, stopMarquee }
}
