/**
 * Normalize desktop-wake SSE payloads onto the in-tab Kitty event bus.
 */
import { eventBus } from '@/composables/core/useEventBus'
import type {
  KittyDesktopCanvasActionFanout,
  KittyDesktopDiagramUpdateFanout,
} from '@/composables/kitty/createKittyDesktopWakeStream'
import { traceKittyWorkflow } from '@/composables/kitty/kittyWorkflowTrace'

export function emitKittyDesktopDiagramUpdate(
  payload: KittyDesktopDiagramUpdateFanout,
  lane: 'hub' | 'desktop'
): void {
  const scope = typeof payload.scope === 'string' ? payload.scope : undefined
  const action = typeof payload.action === 'string' ? payload.action : undefined
  traceKittyWorkflow(lane, 'sse_diagram', String(action ?? 'diagram_update'), {
    scope,
    action,
  })
  eventBus.emit('kitty:desktop_diagram_update', {
    scope,
    action,
    updates: payload.updates,
    mutation_id: typeof payload.mutation_id === 'string' ? payload.mutation_id : undefined,
    expected_effect: payload.expected_effect,
    before_fingerprint: payload.before_fingerprint,
  })
}

export function emitKittyDesktopCanvasAction(
  payload: KittyDesktopCanvasActionFanout,
  lane: 'hub' | 'desktop'
): void {
  const scope = typeof payload.scope === 'string' ? payload.scope : undefined
  const action = typeof payload.action === 'string' ? payload.action : undefined
  const paramsRaw = payload.params
  const params =
    paramsRaw && typeof paramsRaw === 'object' && !Array.isArray(paramsRaw)
      ? (paramsRaw as Record<string, unknown>)
      : {}
  traceKittyWorkflow(lane, 'sse_canvas_action', String(action ?? 'canvas_action'), {
    scope,
    action,
  })
  eventBus.emit('kitty:desktop_canvas_action', {
    scope,
    action,
    params,
  })
}
