import { describe, expect, it } from 'vitest'

import {
  canvasQueryAfterFailedLibrarySwitch,
  shouldRestoreCanvasQueryAfterFailedLibrarySwitch,
} from '@/composables/canvasPage/restoreCanvasQueryAfterFailedLibrarySwitch'

describe('restoreCanvasQueryAfterFailedLibrarySwitch', () => {
  it('restores only while the URL still names the failed destination', () => {
    expect(shouldRestoreCanvasQueryAfterFailedLibrarySwitch('diag-b', 'diag-b')).toBe(true)
    expect(shouldRestoreCanvasQueryAfterFailedLibrarySwitch(undefined, 'diag-b')).toBe(true)
    expect(shouldRestoreCanvasQueryAfterFailedLibrarySwitch(null, 'diag-b')).toBe(true)
    expect(shouldRestoreCanvasQueryAfterFailedLibrarySwitch('diag-c', 'diag-b')).toBe(false)
  })

  it('puts the previous diagram id back on the canvas query', () => {
    expect(
      canvasQueryAfterFailedLibrarySwitch({ diagramId: 'diag-b', type: 'mindmap' }, 'diag-a')
    ).toEqual({ diagramId: 'diag-a', type: 'mindmap' })
  })

  it('drops diagramId when the previous canvas was unsaved', () => {
    expect(canvasQueryAfterFailedLibrarySwitch({ diagramId: 'diag-b' }, undefined)).toEqual({})
    expect(canvasQueryAfterFailedLibrarySwitch({ diagramId: 'diag-b' }, null)).toEqual({})
  })
})
