import { beforeEach, describe, expect, it } from 'vitest'

import {
  MY_LIBRARY_VIEW_STATE_KEY,
  patchMyLibraryViewState,
  readMyLibraryViewState,
} from '@/composables/sidebar/myLibraryViewState'

describe('myLibraryViewState', () => {
  beforeEach(() => {
    sessionStorage.removeItem(MY_LIBRARY_VIEW_STATE_KEY)
  })

  it('restores the tab, search, and folder after a work is opened', () => {
    patchMyLibraryViewState({
      filter: 'diagram',
      sheetKind: 'canvas',
      searchQuery: '期末',
      diagramFolderId: 'folder-1',
    })
    expect(readMyLibraryViewState()).toMatchObject({
      filter: 'diagram',
      sheetKind: 'canvas',
      searchQuery: '期末',
      diagramFolderId: 'folder-1',
    })
  })

  it('falls back to the All tab when stored values are unknown', () => {
    sessionStorage.setItem(MY_LIBRARY_VIEW_STATE_KEY, JSON.stringify({ filter: 'nope' }))
    expect(readMyLibraryViewState().filter).toBe('all')
  })
})
