/**
 * First autosave writes `?diagramId=` onto an unsaved canvas.
 * Later saves must not rewrite the query: a library switch already moved the
 * URL to the destination id while the previous diagram is still flushing.
 */
export function shouldSyncSavedDiagramIdIntoCanvasQuery(
  routeDiagramId: unknown,
  savedDiagramId: string | null | undefined
): boolean {
  if (typeof savedDiagramId !== 'string' || !savedDiagramId.trim()) {
    return false
  }
  if (typeof routeDiagramId !== 'string') {
    return true
  }
  return routeDiagramId.trim().length === 0
}
