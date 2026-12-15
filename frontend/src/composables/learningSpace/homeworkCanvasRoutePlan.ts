/**
 * Pure homework canvas route planning (no Vue / Pinia).
 */

export type HomeworkRoutePlan =
  | { action: 'activate'; assignmentId: number; returnPath: string }
  | { action: 'clear' }
  | { action: 'idle' }

/** Parse `?assignmentId=` from a route query value. */
export function parseHomeworkAssignmentId(raw: unknown): number | null {
  const value = Array.isArray(raw) ? raw[0] : raw
  if (typeof value !== 'string' && typeof value !== 'number') return null
  const n = Number(value)
  return Number.isFinite(n) && n > 0 ? Math.trunc(n) : null
}

/**
 * Decide whether the homework canvas session should activate, clear, or stay.
 * `returnPath` is the live route path; the store narrows `/m/*` to `/m/learning-space`.
 */
export function planHomeworkRouteSync(
  query: { assignmentId?: unknown },
  path: string,
  isActive: boolean
): HomeworkRoutePlan {
  const id = parseHomeworkAssignmentId(query.assignmentId)
  if (id != null) {
    return { action: 'activate', assignmentId: id, returnPath: path }
  }
  if (isActive) return { action: 'clear' }
  return { action: 'idle' }
}
