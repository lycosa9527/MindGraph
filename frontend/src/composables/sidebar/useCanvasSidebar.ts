/**
 * The diagram canvas wants the remaining width: collapse the app sidebar to
 * the icon rail on entry, and restore the previous state when the user leaves.
 * Query changes stay on `/canvas`, so this lives on the layout that outlives
 * the editor page.
 */
import { onBeforeUnmount, watch } from 'vue'
import { useRoute } from 'vue-router'

import { useUIStore } from '@/stores/ui'
import { CANVAS_EDITOR_PATH_DESKTOP } from '@/utils/canvasBackNavigation'

export function isCanvasEditorPath(path: string): boolean {
  return path === CANVAS_EDITOR_PATH_DESKTOP
}

export function useCanvasSidebar(): void {
  const route = useRoute()
  const uiStore = useUIStore()
  let sidebarBeforeEntry: boolean | null = null

  function enter(): void {
    if (sidebarBeforeEntry !== null) return
    sidebarBeforeEntry = uiStore.sidebarCollapsed
    uiStore.setSidebarCollapsed(true)
  }

  function leave(): void {
    if (sidebarBeforeEntry === null) return
    uiStore.setSidebarCollapsed(sidebarBeforeEntry)
    sidebarBeforeEntry = null
  }

  watch(
    () => isCanvasEditorPath(route.path),
    (active) => {
      if (active) enter()
      else leave()
    },
    { immediate: true }
  )

  onBeforeUnmount(leave)
}
