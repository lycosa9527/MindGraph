/**
 * A course slide can show its diagram as the live canvas: full page, top toolbar,
 * and bottom toolbar. The boxed diagram stays the default.
 */
import { type EventTypes, eventBus } from '@/composables/core/useEventBus'
import type { DiagramSession } from '@/stores/diagram'
import type { DiagramViewEventKey } from '@/stores/diagram/diagramViewBus'
import type { TrainingCourseStep } from '@/types/training'

function forwardViewEvent<K extends DiagramViewEventKey>(
  session: DiagramSession,
  event: K,
  owner: string
): void {
  eventBus.onWithOwner(
    event,
    (data: EventTypes[K]) => {
      session.viewBus.emit(event, data)
    },
    owner
  )
}

export function stepOffersFullCanvas(step: TrainingCourseStep | null | undefined): boolean {
  if (!step) return false
  return step.page_key === 'canvas' || step.type === 'canvas' || Boolean(step.diagram_type)
}

export function stepUsesFullCanvas(step: TrainingCourseStep | null | undefined): boolean {
  return Boolean(step?.full_canvas) && stepOffersFullCanvas(step)
}

/**
 * The live toolbars speak on the app bus. A course canvas listens on its own bus.
 * Forward view commands only while this slide is the full canvas.
 */
export function bindFullCanvasViewBridge(session: DiagramSession): () => void {
  const owner = `full-canvas:${Math.random().toString(36).slice(2, 8)}`
  forwardViewEvent(session, 'view:zoom_in_requested', owner)
  forwardViewEvent(session, 'view:zoom_out_requested', owner)
  forwardViewEvent(session, 'view:zoom_set_requested', owner)
  forwardViewEvent(session, 'view:fit_to_canvas_requested', owner)
  forwardViewEvent(session, 'view:fit_to_window_requested', owner)
  forwardViewEvent(session, 'view:fit_diagram_requested', owner)
  return () => {
    eventBus.removeAllListenersForOwner(owner)
  }
}
