/**
 * Drag a library card onto a folder tile.
 * A completed drag suppresses the following click so the card does not open.
 */
import { ref } from 'vue'

export function useLibraryFolderDrag(onDrop: (itemId: string, folderId: string) => Promise<void>) {
  const draggingId = ref<string | null>(null)
  const dropFolderId = ref<string | null>(null)
  const dragMoved = ref(false)

  function onItemDragStart(itemId: string, event: DragEvent): void {
    draggingId.value = itemId
    dragMoved.value = true
    event.dataTransfer?.setData('text/plain', itemId)
    if (event.dataTransfer) {
      event.dataTransfer.effectAllowed = 'move'
    }
  }

  function onItemDragEnd(): void {
    draggingId.value = null
    dropFolderId.value = null
    window.setTimeout(() => {
      dragMoved.value = false
    }, 0)
  }

  function onFolderDragOver(folderId: string, event: DragEvent): void {
    if (!draggingId.value) {
      return
    }
    event.preventDefault()
    dropFolderId.value = folderId
    if (event.dataTransfer) {
      event.dataTransfer.dropEffect = 'move'
    }
  }

  function onFolderDragLeave(folderId: string, event: DragEvent): void {
    const next = event.relatedTarget
    if (
      next instanceof Node &&
      event.currentTarget instanceof Node &&
      event.currentTarget.contains(next)
    ) {
      return
    }
    if (dropFolderId.value === folderId) {
      dropFolderId.value = null
    }
  }

  async function onFolderDrop(folderId: string): Promise<void> {
    const itemId = draggingId.value
    draggingId.value = null
    dropFolderId.value = null
    if (!itemId) {
      return
    }
    await onDrop(itemId, folderId)
  }

  return {
    dropFolderId,
    dragMoved,
    onItemDragStart,
    onItemDragEnd,
    onFolderDragOver,
    onFolderDragLeave,
    onFolderDrop,
  }
}
