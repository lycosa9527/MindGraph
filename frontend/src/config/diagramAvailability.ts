/**
 * Gallery and generation availability. Coming-soon types stay visible, but
 * new blank canvases stay closed. Saved diagrams and file import still open.
 */
import type { LocationQuery } from 'vue-router'

import {
  isNewCanvasTypeQuery,
  resolveDiagramTypeFromQuery,
} from '@/composables/canvasPage/newCanvasBootstrap'
import { isLandingDiagramComingSoon } from '@/config/landingQuickAccess'

export const DIAGRAM_COMING_SOON_HINT_KEY = 'landing.diagramGrid.comingSoon'

export function isDiagramTypeComingSoon(type: string | null | undefined): boolean {
  if (!type) return false
  const normalized = type === 'mind_map' ? 'mindmap' : type
  return isLandingDiagramComingSoon(normalized)
}

/** Blank `?type=` entry for a closed diagram. `diagramId` and import stay open. */
export function isComingSoonNewCanvasQuery(query: LocationQuery): boolean {
  if (!isNewCanvasTypeQuery(query)) return false
  return isDiagramTypeComingSoon(resolveDiagramTypeFromQuery(query))
}

/**
 * In-place reset of an already open coming-soon canvas stays allowed.
 * A fresh blank entry does not.
 */
export function canLoadComingSoonBlankCanvas(
  targetType: string,
  currentType: string | null | undefined
): boolean {
  if (!isDiagramTypeComingSoon(targetType)) return true
  return currentType === targetType
}

export function shouldRejectComingSoonBlankCanvas(
  query: LocationQuery,
  currentType: string | null | undefined
): boolean {
  const targetType = resolveDiagramTypeFromQuery(query)
  if (!targetType || !isComingSoonNewCanvasQuery(query)) return false
  return !canLoadComingSoonBlankCanvas(targetType, currentType)
}

export function galleryPathForCanvasRoute(path: string): '/m/mindgraph' | '/mindgraph' {
  return path.startsWith('/m/') ? '/m/mindgraph' : '/mindgraph'
}
