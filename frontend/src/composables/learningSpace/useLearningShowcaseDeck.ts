/**
 * Session-only rules for the teacher work showcase.
 * The deck is not stored on the assignment.
 */

export const SHOWCASE_MIN_PANE_PX = 220
export const SHOWCASE_INTERVAL_MIN = 5
export const SHOWCASE_INTERVAL_MAX = 120
export const SHOWCASE_INTERVAL_STEP = 5
export const SHOWCASE_DEFAULT_INTERVAL = 20
export const SHOWCASE_DEFAULT_RATIO = 0.42
export const SHOWCASE_EDGE_PX = 56

export type ShowcaseMode = 'compare' | 'sequence' | 'carousel'

export function toggleSelected(ids: readonly number[], id: number): number[] {
  if (ids.includes(id)) return ids.filter((item) => item !== id)
  return [...ids, id]
}

export function selectAll(catalogIds: readonly number[]): number[] {
  return [...catalogIds]
}

export function clearSelected(): number[] {
  return []
}

export function compareGrid(count: number): { columns: number; rows: number } {
  if (count <= 1) return { columns: 1, rows: 1 }
  if (count === 2) return { columns: 2, rows: 1 }
  if (count === 3) return { columns: 3, rows: 1 }
  if (count === 4) return { columns: 2, rows: 2 }
  return { columns: 3, rows: Math.ceil(count / 3) }
}

export function clampSplitRatio(ratio: number, paneWidthPx: number): number {
  if (paneWidthPx < SHOWCASE_MIN_PANE_PX * 2) return 0.5
  const minRatio = Math.min(0.4, SHOWCASE_MIN_PANE_PX / paneWidthPx)
  const clamped = Math.min(1 - minRatio, Math.max(minRatio, ratio))
  return Math.round(clamped * 10000) / 10000
}

export function advanceIndex(index: number, count: number, direction: -1 | 1): number {
  if (count <= 1) return 0
  return (index + direction + count) % count
}

export function bumpInterval(seconds: number, direction: -1 | 1): number {
  const next = seconds + direction * SHOWCASE_INTERVAL_STEP
  return Math.min(SHOWCASE_INTERVAL_MAX, Math.max(SHOWCASE_INTERVAL_MIN, next))
}

export function carouselTick(
  elapsedMs: number,
  intervalSeconds: number,
): { advanced: boolean; remainingMs: number } {
  const waitMs = intervalSeconds * 1000
  if (elapsedMs >= waitMs) return { advanced: true, remainingMs: 0 }
  return { advanced: false, remainingMs: waitMs - elapsedMs }
}
