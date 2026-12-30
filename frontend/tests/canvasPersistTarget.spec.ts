import { describe, expect, it } from 'vitest'

import { shouldSyncSavedDiagramIdIntoCanvasQuery } from '@/composables/editor/canvasAutosaveRouteSync'
import { resolveCanvasPersistTargetId } from '@/composables/editor/canvasPersistTarget'

describe('resolveCanvasPersistTargetId', () => {
  it('persists the diagram currently open on the canvas', () => {
    expect(resolveCanvasPersistTargetId({ activeId: 'diag-a' })).toBe('diag-a')
  })

  it('does not fall back to a destination query id when the canvas is unsaved', () => {
    expect(resolveCanvasPersistTargetId({ activeId: null })).toBeNull()
  })

  it('keeps homework drafts on the assignment diagram after hydration', () => {
    expect(
      resolveCanvasPersistTargetId({
        activeId: null,
        homeworkActive: true,
        homeworkHydrated: true,
        homeworkSubmitted: false,
        homeworkDiagramId: 'hw-1',
      })
    ).toBe('hw-1')
  })

  it('blocks homework persist before the draft hydrates', () => {
    expect(
      resolveCanvasPersistTargetId({
        activeId: 'hw-1',
        homeworkActive: true,
        homeworkHydrated: false,
        homeworkSubmitted: false,
        homeworkDiagramId: 'hw-1',
      })
    ).toBeNull()
  })
})

describe('shouldSyncSavedDiagramIdIntoCanvasQuery', () => {
  it('writes the first saved id onto an unsaved canvas URL', () => {
    expect(shouldSyncSavedDiagramIdIntoCanvasQuery(undefined, 'diag-a')).toBe(true)
    expect(shouldSyncSavedDiagramIdIntoCanvasQuery('', 'diag-a')).toBe(true)
  })

  it('does not rewrite the URL after a sidebar switch already changed diagramId', () => {
    expect(shouldSyncSavedDiagramIdIntoCanvasQuery('diag-b', 'diag-a')).toBe(false)
  })

  it('leaves a matching canvas URL unchanged', () => {
    expect(shouldSyncSavedDiagramIdIntoCanvasQuery('diag-a', 'diag-a')).toBe(false)
  })
})
