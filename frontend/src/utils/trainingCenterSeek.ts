/**
 * Local playhead rule, matching the server: playback may creep forward,
 * a jump past the watched range snaps back, and a click cannot skip ahead.
 */

export const CONTINUOUS_MS = 2000

export function notePlayback(
  currentMs: number,
  furthestMs: number
): { furthestMs: number; snapToMs: number | null } {
  const current = Math.max(0, currentMs)
  const furthest = Math.max(0, furthestMs)
  if (current <= furthest + CONTINUOUS_MS) {
    return { furthestMs: Math.max(furthest, current), snapToMs: null }
  }
  return { furthestMs: furthest, snapToMs: furthest }
}

export function seekWithinWatched(targetMs: number, furthestMs: number): number | null {
  const target = Math.max(0, targetMs)
  if (target <= Math.max(0, furthestMs)) return target
  return null
}
