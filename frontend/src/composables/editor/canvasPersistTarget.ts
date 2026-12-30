/**
 * Autosave must persist the diagram currently on the canvas.
 *
 * A sidebar switch writes the destination id into `?diagramId=` before the
 * previous canvas is flushed. Falling back to that query id would PUT the
 * live spec onto the diagram the user is opening.
 */
export function resolveCanvasPersistTargetId(options: {
  activeId: string | null | undefined
  homeworkActive?: boolean
  homeworkHydrated?: boolean
  homeworkSubmitted?: boolean
  homeworkDiagramId?: string | null
}): string | null {
  const activeId = trimDiagramId(options.activeId)
  if (options.homeworkActive) {
    if (!options.homeworkHydrated || options.homeworkSubmitted) {
      return null
    }
    return activeId ?? trimDiagramId(options.homeworkDiagramId)
  }
  return activeId
}

function trimDiagramId(value: string | null | undefined): string | null {
  if (typeof value !== 'string') {
    return null
  }
  const trimmed = value.trim()
  return trimmed ? trimmed : null
}
