import { describe, expect, it } from 'vitest'

import type { SavedDiagram } from '@/stores/savedDiagrams'
import {
  conversationInMyLibrary,
  diagramInMyLibrary,
  seminarInMyLibrary,
} from '@/utils/libraryMembership'

function diagram(overrides: Partial<SavedDiagram> = {}): SavedDiagram {
  return {
    id: 'd1',
    title: '图',
    diagram_type: 'mind_map',
    thumbnail: null,
    updated_at: '2026-12-26T00:00:00Z',
    is_pinned: false,
    ...overrides,
  }
}

describe('libraryMembership', () => {
  it('keeps diagrams the owner saved, filed, and shared copies in the library', () => {
    expect(diagramInMyLibrary(diagram({ library_saved_at: '2026-12-01T00:00:00Z' }))).toBe(true)
    expect(diagramInMyLibrary(diagram({ folder_id: 'folder-1' }))).toBe(true)
    expect(diagramInMyLibrary(diagram({ share_role: 'recipient' }))).toBe(true)
  })

  it('leaves newly saved diagrams in recent records until opted in', () => {
    expect(diagramInMyLibrary(diagram())).toBe(false)
  })

  it('shows a chat in the library only after the user saves it', () => {
    const ids = new Set(['c1'])
    expect(conversationInMyLibrary('c1', ids)).toBe(true)
    expect(conversationInMyLibrary('c2', ids)).toBe(false)
  })

  it('keeps live seminars and saved ended seminars in the library', () => {
    expect(seminarInMyLibrary({ session_id: 'live', title: 'Live', live: true })).toBe(true)
    expect(
      seminarInMyLibrary({
        session_id: 'saved',
        title: 'Saved',
        ended_at: '2026-12-01T00:00:00Z',
        library_saved_at: '2026-12-01T00:00:00Z',
      })
    ).toBe(true)
    expect(
      seminarInMyLibrary({
        session_id: 'removed',
        title: 'Removed',
        ended_at: '2026-12-01T00:00:00Z',
        library_saved_at: null,
      })
    ).toBe(false)
  })
})
