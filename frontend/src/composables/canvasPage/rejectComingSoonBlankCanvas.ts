/**
 * Send a closed blank-canvas entry back to the MindGraph gallery.
 */
import type { Router } from 'vue-router'

import {
  DIAGRAM_COMING_SOON_HINT_KEY,
  galleryPathForCanvasRoute,
} from '@/config/diagramAvailability'

export async function redirectComingSoonBlankCanvas(options: {
  router: Router
  routePath: string
  notifyWarningKey: (key: string) => void
}): Promise<void> {
  options.notifyWarningKey(DIAGRAM_COMING_SOON_HINT_KEY)
  await options.router.replace(galleryPathForCanvasRoute(options.routePath)).catch(() => undefined)
}
