/**
 * After a canvas save, place the library row in the chosen archive folder.
 */
export async function fileCanvasDiagramInFolder(options: {
  saved: boolean
  diagramId: string | null | undefined
  folderId: string
  currentFolderId?: string | null
  folders: ReadonlyArray<{ id: string; name: string }>
  moveDiagramToFolder: (diagramId: string, folderId: string) => Promise<boolean>
  notifySuccessKey: (key: string, params?: Record<string, unknown>) => void
  notifyErrorKey: (key: string) => void
  notifySaved: () => void
}): Promise<boolean> {
  if (!options.saved) {
    return false
  }

  const diagramId = typeof options.diagramId === 'string' ? options.diagramId.trim() : ''
  const folderId = options.folderId.trim()
  const folderName = options.folders.find((folder) => folder.id === folderId)?.name.trim() ?? ''

  const reportFiled = (): boolean => {
    if (folderName) {
      options.notifySuccessKey('canvas.ribbon.savedToFolder', { name: folderName })
      return true
    }
    options.notifySaved()
    return true
  }

  const reportFileFailed = (): boolean => {
    options.notifySaved()
    options.notifyErrorKey('canvas.ribbon.saveToFolderFailed')
    return false
  }

  if (!diagramId || !folderId) {
    return reportFileFailed()
  }
  if (options.currentFolderId === folderId) {
    return reportFiled()
  }

  const moved = await options.moveDiagramToFolder(diagramId, folderId)
  return moved ? reportFiled() : reportFileFailed()
}
