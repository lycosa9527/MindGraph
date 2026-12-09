/**
 * Pointer drag for the slide diagram frame.
 * Move keeps the diagram's size. Resize scales width and height together.
 */
import { onUnmounted } from 'vue'

import { diagramFrameDragging } from '@/composables/training/diagramFramePlacement'
import { clampDiagramBox, diagramBox } from '@/config/trainingSlideLayouts'
import type { TrainingBox, TrainingCourseStep } from '@/types/training'
import { assignTrainingStepField } from '@/utils/trainingStepPatch'

/** Scales the frame. Ctrl keeps the center put, the same as PowerPoint. */
export function resizeDiagramBox(
  box: TrainingBox,
  dx: number,
  dy: number,
  fromCenter: boolean
): TrainingBox {
  const left = box.x - box.w / 2
  const top = box.y - box.h / 2
  const sx = (box.w + dx) / box.w
  const sy = (box.h + dy) / box.h
  const minScale = Math.max(12 / box.w, 12 / box.h)
  const scale = Math.max(minScale, (sx + sy) / 2)
  const w = box.w * scale
  const h = box.h * scale
  if (fromCenter) return { x: box.x, y: box.y, w, h }
  return { x: left + w / 2, y: top + h / 2, w, h }
}

export function useDiagramBoxPointer(
  step: () => TrainingCourseStep | null | undefined,
  host: () => HTMLElement | null
): {
  begin: (mode: 'move' | 'size', event: PointerEvent) => void
  move: (event: PointerEvent) => void
  end: (event: PointerEvent) => void
} {
  let drag: {
    mode: 'move' | 'size'
    id: number
    x: number
    y: number
    box: TrainingBox
  } | null = null

  function begin(mode: 'move' | 'size', event: PointerEvent): void {
    const current = step()
    if (!current || !host()) return
    event.preventDefault()
    event.stopPropagation()
    diagramFrameDragging.value = true
    drag = {
      mode,
      id: event.pointerId,
      x: event.clientX,
      y: event.clientY,
      box: diagramBox(current),
    }
    if (event.currentTarget instanceof HTMLElement) {
      event.currentTarget.setPointerCapture(event.pointerId)
    }
  }

  function resized(box: TrainingBox, dx: number, dy: number, fromCenter: boolean): TrainingBox {
    return resizeDiagramBox(box, dx, dy, fromCenter)
  }

  function move(event: PointerEvent): void {
    const current = step()
    const area = host()
    if (!drag || !current || event.pointerId !== drag.id || !area) return
    const rect = area.getBoundingClientRect()
    const dx = ((event.clientX - drag.x) / (rect.width || 1)) * 100
    const dy = ((event.clientY - drag.y) / (rect.height || 1)) * 100
    const { box } = drag
    const fromCenter = event.ctrlKey || event.metaKey
    const next =
      drag.mode === 'move'
        ? { ...box, x: box.x + dx, y: box.y + dy }
        : resized(box, dx, dy, fromCenter)
    assignTrainingStepField(current, 'diagram_box', clampDiagramBox(next))
  }

  function end(event: PointerEvent): void {
    if (!drag || event.pointerId !== drag.id) return
    diagramFrameDragging.value = false
    drag = null
  }

  onUnmounted(() => {
    diagramFrameDragging.value = false
  })

  return { begin, move, end }
}
