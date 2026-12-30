/**
 * Tracks which route opened the diagram canvas so "back" can return there in one step
 * (without relying on browser history depth — prompt-to-diagram often stacks
 * /canvas then /canvas?diagramId=…).
 */
import type { Router } from 'vue-router'

import { discardCanvasTranslatePreview } from '@/composables/canvasPage/discardCanvasTranslatePreview'
import { isTeacherCanvasOnly } from '@/teacher/runtime'

export const CANVAS_ENTRY_PATH_KEY = 'mindgraph_canvas_entry'

export const CANVAS_EDITOR_PATH_DESKTOP = '/canvas'
export const CANVAS_EDITOR_PATH_MOBILE = '/m/canvas'

export function isMindGraphLandingPath(path: string): boolean {
  return path === '/mindgraph' || path === '/m/mindgraph'
}

/** Pathname of a stored canvas entry, which may include a query string. */
export function canvasEntryPathname(entry: string): string {
  const queryAt = entry.indexOf('?')
  const hashAt = entry.indexOf('#')
  const cuts = [queryAt, hashAt].filter((index) => index >= 0)
  if (cuts.length === 0) {
    return entry
  }
  return entry.slice(0, Math.min(...cuts))
}

/** Routes canvas "back" may return to in one step (stored entry path). */
export function isCanvasBackTargetPath(path: string): boolean {
  const pathname = canvasEntryPathname(path)
  return (
    isMindGraphLandingPath(pathname) ||
    pathname === '/mindmate' ||
    pathname === '/m/mindmate' ||
    pathname === '/my-library'
  )
}

/**
 * Editor path for the current route context.
 * Any `/m/*` page (MindMate, MindGraph, canvas) opens `/m/canvas`.
 */
export function canvasEditorPathForRoute(routePath: string): '/canvas' | '/m/canvas' {
  if (routePath === CANVAS_EDITOR_PATH_MOBILE || routePath.startsWith('/m/')) {
    return CANVAS_EDITOR_PATH_MOBILE
  }
  return CANVAS_EDITOR_PATH_DESKTOP
}

/** Landing-page `.mg` import: open editor on desktop or mobile canvas. */
export function canvasPathForImportNavigation(routePath: string): '/canvas' | '/m/canvas' {
  return canvasEditorPathForRoute(routePath)
}

/** Default MindGraph landing when canvas entry path is unknown. */
export function defaultMindGraphLandingPath(routePath: string): '/mindgraph' | '/m/mindgraph' {
  return routePath === CANVAS_EDITOR_PATH_MOBILE || routePath.startsWith('/m/')
    ? '/m/mindgraph'
    : '/mindgraph'
}

/**
 * Leave the canvas editor in one click.
 * Uses replace (not history.back) so extra canvas stack entries from auto-save do not
 * require multiple back clicks.
 */
export function navigateBackFromCanvas(router: Router, currentRoutePath: string): void {
  if (isTeacherCanvasOnly()) {
    return
  }
  discardCanvasTranslatePreview()
  const entry = sessionStorage.getItem(CANVAS_ENTRY_PATH_KEY)
  if (entry && isCanvasBackTargetPath(entry)) {
    void router.replace(entry)
    return
  }
  void router.replace({ path: defaultMindGraphLandingPath(currentRoutePath) })
}
