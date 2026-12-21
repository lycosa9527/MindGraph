/**
 * Device preference for 我的成果库: thumbnail cards or a compact list.
 * Thumbnails stay the default until this browser stores a list choice.
 */
export type MyLibraryViewMode = 'thumbnail' | 'list'

const MY_LIBRARY_VIEW_MODE_STORAGE_KEY = 'mindgraph.myLibrary.viewMode'

export const DEFAULT_MY_LIBRARY_VIEW_MODE: MyLibraryViewMode = 'thumbnail'

export function parseMyLibraryViewMode(raw: string | null): MyLibraryViewMode {
  return raw === 'list' ? 'list' : DEFAULT_MY_LIBRARY_VIEW_MODE
}

export function readMyLibraryViewMode(): MyLibraryViewMode {
  if (typeof localStorage === 'undefined') {
    return DEFAULT_MY_LIBRARY_VIEW_MODE
  }
  try {
    return parseMyLibraryViewMode(localStorage.getItem(MY_LIBRARY_VIEW_MODE_STORAGE_KEY))
  } catch {
    return DEFAULT_MY_LIBRARY_VIEW_MODE
  }
}

export function writeMyLibraryViewMode(mode: MyLibraryViewMode): void {
  if (typeof localStorage === 'undefined') {
    return
  }
  try {
    localStorage.setItem(MY_LIBRARY_VIEW_MODE_STORAGE_KEY, mode)
  } catch {
    /* Private mode can block storage; the in-memory choice still applies this visit. */
  }
}
