/** Ordered, merged spans in milliseconds. An empty list is not a legacy frontier. */
export type WatchedRanges = [number, number][]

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

/** Extend one continuous run without changing the last server snapshot. */
export function addWatchedSpan(ranges: WatchedRanges, from: number, to: number): WatchedRanges {
  if (to <= from) return ranges
  const first = ranges.findIndex(([, end]) => end >= from)
  if (first < 0) return [...ranges, [from, to]]
  if (ranges[first][0] <= from && ranges[first][1] >= to) return ranges

  let next = first
  while (next < ranges.length && ranges[next][0] <= to) {
    from = Math.min(from, ranges[next][0])
    to = Math.max(to, ranges[next][1])
    next++
  }
  return [...ranges.slice(0, first), [from, to], ...ranges.slice(next)]
}

export function seekWithinWatched(
  targetMs: number,
  furthestMs: number,
  ranges?: WatchedRanges
): number | null {
  if (!Number.isFinite(targetMs)) return null
  const target = Math.max(0, targetMs)
  if (!ranges) return target <= Math.max(0, furthestMs) ? target : null
  // Zero and inclusive right edges let learners start filling the next gap.
  return target === 0 || ranges.some(([start, end]) => start <= target && target <= end)
    ? target
    : null
}

export function replayKey(
  key: string,
  currentMs: number,
  furthestMs: number,
  ranges?: WatchedRanges
): number | null {
  const last = ranges ? (ranges[ranges.length - 1]?.[1] ?? 0) : furthestMs
  switch (key) {
    case 'Home':
      return 0
    case 'End':
      return last
    case 'ArrowLeft':
      return seekWithinWatched(currentMs - 5_000, furthestMs, ranges)
    case 'ArrowRight':
      if (currentMs > last) return null
      return seekWithinWatched(Math.min(last, currentMs + 5_000), furthestMs, ranges)
    default:
      return null
  }
}
