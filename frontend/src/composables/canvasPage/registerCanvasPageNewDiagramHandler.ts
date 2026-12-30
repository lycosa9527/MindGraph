/**
 * Canvas sidebar "New diagram" asks CanvasPage to persist, then open a blank type.
 * Torn down with other `CanvasPage` bus owners.
 */
import type { RouteLocationNormalizedLoaded, Router } from 'vue-router'

import { VALID_DIAGRAM_TYPES } from '@/composables/canvasPage/diagramTypeMaps'
import {
  type StartNewCanvasDiagramAutoSave,
  startNewCanvasDiagram,
} from '@/composables/canvasPage/startNewCanvasDiagram'
import { eventBus } from '@/composables/core/useEventBus'
import type { DiagramType } from '@/types'

export function registerCanvasPageNewDiagramHandler(options: {
  route: RouteLocationNormalizedLoaded
  router: Router
  diagramAutoSave: StartNewCanvasDiagramAutoSave
  clearSnapshots: () => void
  afterBlankLoad?: (diagramType: DiagramType) => void
  notifySaveFailed: () => void
  notifyComingSoon: () => void
}): void {
  eventBus.onWithOwner(
    'canvas:new_diagram_requested',
    (payload) => {
      const diagramType = payload.diagramType
      if (!VALID_DIAGRAM_TYPES.includes(diagramType as DiagramType)) {
        return
      }
      void startNewCanvasDiagram({
        diagramType: diagramType as DiagramType,
        route: options.route,
        router: options.router,
        diagramAutoSave: options.diagramAutoSave,
        clearSnapshots: options.clearSnapshots,
        afterBlankLoad: options.afterBlankLoad,
        notifySaveFailed: options.notifySaveFailed,
        notifyComingSoon: options.notifyComingSoon,
      })
    },
    'CanvasPage'
  )
}
