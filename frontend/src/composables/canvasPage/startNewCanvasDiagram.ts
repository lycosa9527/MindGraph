/**
 * Start a blank canvas of the chosen type from the canvas sidebar picker.
 * Persist the live diagram first so leaving a saved canvas does not drop edits.
 */
import type { RouteLocationNormalizedLoaded, Router } from 'vue-router'

import { leaveDiagramShareSession } from '@/composables/canvas/diagramShareSession'
import { flushCanvasBeforeLibrarySwitch } from '@/composables/canvasPage/shouldFlushBeforeLibrarySwitch'
import { switchCanvasDiagramType } from '@/composables/canvasPage/switchCanvasDiagramType'
import { canLoadComingSoonBlankCanvas } from '@/config/diagramAvailability'
import { useDiagramStore, useLLMResultsStore } from '@/stores'
import type { DiagramType } from '@/types'

export type StartNewCanvasDiagramAutoSave = {
  isDirty: { value: boolean }
  drainPersistQueue: () => Promise<void>
  flushOnLeave: () => Promise<{ saved: boolean; reason?: string }>
  cancelTimer: () => void
  setSuppressFromLibrary: () => void
}

export type StartNewCanvasDiagramOptions = {
  diagramType: DiagramType
  route: RouteLocationNormalizedLoaded
  router: Router
  diagramAutoSave: StartNewCanvasDiagramAutoSave
  clearSnapshots: () => void
  afterBlankLoad?: (diagramType: DiagramType) => void
  notifySaveFailed: () => void
  notifyComingSoon: () => void
}

export async function startNewCanvasDiagram(
  options: StartNewCanvasDiagramOptions
): Promise<boolean> {
  const diagramStore = useDiagramStore()
  const llmResultsStore = useLLMResultsStore()

  if (!canLoadComingSoonBlankCanvas(options.diagramType, diagramStore.type)) {
    options.notifyComingSoon()
    return false
  }

  const flushBeforeSwitch = await flushCanvasBeforeLibrarySwitch({
    isDirty: options.diagramAutoSave.isDirty.value,
    isGenerating: llmResultsStore.isGenerating,
    drainPersistQueue: () => options.diagramAutoSave.drainPersistQueue(),
    flushOnLeave: () => options.diagramAutoSave.flushOnLeave(),
    collabOwnsPersist: diagramStore.collabSessionActive,
    hasPersistableCanvas: Boolean(diagramStore.type && diagramStore.data),
  })
  if (flushBeforeSwitch === 'failed') {
    options.notifySaveFailed()
    return false
  }

  await leaveDiagramShareSession()
  options.diagramAutoSave.cancelTimer()
  options.diagramAutoSave.setSuppressFromLibrary()
  options.clearSnapshots()

  const switched = switchCanvasDiagramType(options.diagramType, {
    router: options.router,
    route: options.route,
  })
  if (!switched) {
    return false
  }
  options.afterBlankLoad?.(options.diagramType)
  return true
}
