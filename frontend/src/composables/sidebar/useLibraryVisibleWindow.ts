/**
 * Keep a growing window of library cards. Reset when the list identity changes.
 */
import { type ComputedRef, computed, ref, watch } from 'vue'

import {
  LIBRARY_VISIBLE_BATCH,
  nextLibraryVisibleCount,
  sliceLibraryVisible,
} from '@/composables/sidebar/libraryVisibleWindow'

export function useLibraryVisibleWindow<T>(
  items: () => readonly T[],
  resetSource: () => unknown
): {
  visibleItems: ComputedRef<T[]>
  hasMoreVisible: ComputedRef<boolean>
  revealMore: () => void
} {
  const visibleCount = ref(LIBRARY_VISIBLE_BATCH)

  watch(resetSource, () => {
    visibleCount.value = LIBRARY_VISIBLE_BATCH
  })

  const visibleItems = computed(() => sliceLibraryVisible(items(), visibleCount.value))
  const hasMoreVisible = computed(() => items().length > visibleCount.value)

  function revealMore(): void {
    visibleCount.value = nextLibraryVisibleCount(visibleCount.value, items().length)
  }

  return {
    visibleItems,
    hasMoreVisible,
    revealMore,
  }
}
