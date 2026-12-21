import { describe, expect, it, vi } from 'vitest'

import { fileCanvasDiagramInFolder } from '@/composables/canvasPage/fileCanvasDiagramInFolder'

describe('fileCanvasDiagramInFolder', () => {
  it('moves the saved diagram into the chosen folder', async () => {
    const moveDiagramToFolder = vi.fn(async () => true)
    const notifySuccessKey = vi.fn()
    const notifyErrorKey = vi.fn()
    const notifySaved = vi.fn()

    const filed = await fileCanvasDiagramInFolder({
      saved: true,
      diagramId: 'diag-1',
      folderId: 'folder-1',
      folders: [{ id: 'folder-1', name: '教案' }],
      moveDiagramToFolder,
      notifySuccessKey,
      notifyErrorKey,
      notifySaved,
    })

    expect(filed).toBe(true)
    expect(moveDiagramToFolder).toHaveBeenCalledWith('diag-1', 'folder-1')
    expect(notifySuccessKey).toHaveBeenCalledWith('canvas.ribbon.savedToFolder', { name: '教案' })
    expect(notifyErrorKey).not.toHaveBeenCalled()
    expect(notifySaved).not.toHaveBeenCalled()
  })

  it('does not move when the canvas save failed', async () => {
    const moveDiagramToFolder = vi.fn(async () => true)

    const filed = await fileCanvasDiagramInFolder({
      saved: false,
      diagramId: 'diag-1',
      folderId: 'folder-1',
      folders: [{ id: 'folder-1', name: '教案' }],
      moveDiagramToFolder,
      notifySuccessKey: vi.fn(),
      notifyErrorKey: vi.fn(),
      notifySaved: vi.fn(),
    })

    expect(filed).toBe(false)
    expect(moveDiagramToFolder).not.toHaveBeenCalled()
  })

  it('skips the move when the diagram is already in that folder', async () => {
    const moveDiagramToFolder = vi.fn(async () => true)
    const notifySuccessKey = vi.fn()

    const filed = await fileCanvasDiagramInFolder({
      saved: true,
      diagramId: 'diag-1',
      folderId: 'folder-1',
      currentFolderId: 'folder-1',
      folders: [{ id: 'folder-1', name: '教案' }],
      moveDiagramToFolder,
      notifySuccessKey,
      notifyErrorKey: vi.fn(),
      notifySaved: vi.fn(),
    })

    expect(filed).toBe(true)
    expect(moveDiagramToFolder).not.toHaveBeenCalled()
    expect(notifySuccessKey).toHaveBeenCalledWith('canvas.ribbon.savedToFolder', { name: '教案' })
  })

  it('reports a folder error when the saved diagram id is missing', async () => {
    const notifyErrorKey = vi.fn()
    const notifySaved = vi.fn()

    const filed = await fileCanvasDiagramInFolder({
      saved: true,
      diagramId: null,
      folderId: 'folder-1',
      folders: [{ id: 'folder-1', name: '教案' }],
      moveDiagramToFolder: vi.fn(async () => true),
      notifySuccessKey: vi.fn(),
      notifyErrorKey,
      notifySaved,
    })

    expect(filed).toBe(false)
    expect(notifySaved).toHaveBeenCalledOnce()
    expect(notifyErrorKey).toHaveBeenCalledWith('canvas.ribbon.saveToFolderFailed')
  })

  it('keeps the save and reports a folder error when the move fails', async () => {
    const notifyErrorKey = vi.fn()
    const notifySaved = vi.fn()

    const filed = await fileCanvasDiagramInFolder({
      saved: true,
      diagramId: 'diag-1',
      folderId: 'folder-1',
      folders: [{ id: 'folder-1', name: '教案' }],
      moveDiagramToFolder: async () => false,
      notifySuccessKey: vi.fn(),
      notifyErrorKey,
      notifySaved,
    })

    expect(filed).toBe(false)
    expect(notifySaved).toHaveBeenCalledOnce()
    expect(notifyErrorKey).toHaveBeenCalledWith('canvas.ribbon.saveToFolderFailed')
  })
})
