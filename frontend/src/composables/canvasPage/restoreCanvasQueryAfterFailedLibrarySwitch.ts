import type { LocationQuery, LocationQueryValue } from 'vue-router'

function asDiagramId(
  value: LocationQueryValue | LocationQueryValue[] | string | null | undefined
): string | undefined {
  if (typeof value === 'string') {
    const trimmed = value.trim()
    return trimmed ? trimmed : undefined
  }
  if (Array.isArray(value)) {
    return asDiagramId(value[0])
  }
  return undefined
}

/** True when the failed load is still the navigation the URL is showing. */
export function shouldRestoreCanvasQueryAfterFailedLibrarySwitch(
  routeDiagramId: LocationQueryValue | LocationQueryValue[] | string | null | undefined,
  attemptedDiagramId: string
): boolean {
  const currentId = asDiagramId(routeDiagramId)
  return !currentId || currentId === attemptedDiagramId
}

/** Put the previous library id back so the canvas and URL stay on the same diagram. */
export function canvasQueryAfterFailedLibrarySwitch(
  currentQuery: LocationQuery,
  previousDiagramId: LocationQueryValue | LocationQueryValue[] | string | null | undefined
): LocationQuery {
  const nextQuery: LocationQuery = { ...currentQuery }
  delete nextQuery.diagram_id
  const previousId = asDiagramId(previousDiagramId)
  if (previousId) {
    nextQuery.diagramId = previousId
  } else {
    delete nextQuery.diagramId
  }
  return nextQuery
}
