/**
 * 我的成果库 shows the first batch of cards, then the next batch on scroll.
 */

export const LIBRARY_VISIBLE_BATCH = 30

export function nextLibraryVisibleCount(
  current: number,
  total: number,
  batch: number = LIBRARY_VISIBLE_BATCH
): number {
  if (total <= 0) {
    return 0
  }
  if (current >= total) {
    return total
  }
  return Math.min(total, Math.max(current, 0) + batch)
}

export function sliceLibraryVisible<T>(items: readonly T[], count: number): T[] {
  return items.slice(0, Math.max(0, count))
}
