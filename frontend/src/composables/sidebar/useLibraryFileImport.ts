/**
 * Save library imports as MindGraph diagrams.
 * Markdown, XMind, images, and `.mg` files all become `.mg` specs.
 * When a folder is open, each new diagram is filed there.
 */
import { ref } from 'vue'

import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import { getDefaultDiagramName } from '@/composables/editor/useDiagramLabels'
import { prepareConversationImageCapture } from '@/composables/kitty/prepareConversationImageCapture'
import { processConversationImageUpload } from '@/composables/kitty/processConversationImageUpload'
import { useSavedDiagramsStore } from '@/stores/savedDiagrams'
import {
  LibraryImportError,
  type LibraryImportKind,
  convertLibraryImportSpecToMg,
  libraryImportTitle,
  parseLibraryImportFile,
} from '@/utils/libraryFileImport'

export function useLibraryFileImport() {
  const notify = useNotifications()
  const { promptLanguage, currentLanguage } = useLanguage()
  const savedDiagramsStore = useSavedDiagramsStore()
  const busy = ref(false)

  async function specFromSketch(file: File): Promise<Record<string, unknown>> {
    const prepared = prepareConversationImageCapture(file)
    if (!prepared.ok) {
      if (prepared.reason === 'too_large') {
        throw new LibraryImportError('canvas.toolbar.importHanddrawnTooLarge')
      }
      throw new LibraryImportError('canvas.toolbar.importHanddrawnInvalidType')
    }
    const result = await processConversationImageUpload({
      file: prepared.file,
      language: promptLanguage.value,
      applyToLibrary: false,
      canvasReview: true,
    })
    const diagramType = result.diagramType || (result.mode === 'handdrawn' ? 'mindmap' : '')
    if ((result.mode === 'review' || result.mode === 'handdrawn') && result.spec && diagramType) {
      return { ...result.spec, type: result.spec.type ?? diagramType }
    }
    throw new LibraryImportError('canvas.toolbar.importHanddrawnNotDetected')
  }

  async function saveImportedSpec(
    spec: Record<string, unknown>,
    fileName: string,
    folderId: string | null
  ): Promise<boolean> {
    const mgSpec = await convertLibraryImportSpecToMg(spec)
    const diagramType = typeof mgSpec.type === 'string' ? mgSpec.type : 'mind_map'
    const title =
      libraryImportTitle(mgSpec, fileName) ||
      getDefaultDiagramName(diagramType, currentLanguage.value)
    const saved = await savedDiagramsStore.saveDiagram(
      title,
      diagramType,
      mgSpec,
      promptLanguage.value
    )
    if (!saved) return false
    const kept = await savedDiagramsStore.saveDiagramToLibrary(saved.id)
    if (!kept) {
      notify.errorKey('sidebar.recent.saveToLibraryFailed')
      return false
    }
    if (folderId) {
      const moved = await savedDiagramsStore.moveDiagramToFolder(saved.id, folderId)
      if (!moved) {
        notify.errorKey('sidebar.diagramHistory.moveFailed')
      }
    }
    return true
  }

  async function importLibraryFiles(
    files: File[],
    kind: LibraryImportKind,
    folderId: string | null
  ): Promise<boolean> {
    if (busy.value || files.length === 0) return false
    if (!savedDiagramsStore.canSaveMore) {
      notify.errorKey('sidebar.libraryImport.saveLimit')
      return false
    }
    busy.value = true
    notify.infoKey('sidebar.libraryImport.importing')
    let imported = 0
    let failed = 0
    try {
      for (const file of files) {
        if (!savedDiagramsStore.canSaveMore) {
          notify.errorKey('sidebar.libraryImport.saveLimit')
          break
        }
        try {
          const spec =
            kind === 'sketch'
              ? await specFromSketch(file)
              : await parseLibraryImportFile(file, kind)
          const saved = await saveImportedSpec(spec, file.name, folderId)
          if (saved) imported += 1
          else failed += 1
        } catch (error) {
          failed += 1
          if (files.length === 1 && error instanceof LibraryImportError) {
            notify.errorKey(error.messageKey)
            return false
          }
        }
      }
      if (imported === 0) {
        notify.errorKey('sidebar.libraryImport.failed')
        return false
      }
      if (failed > 0) {
        notify.warningKey('sidebar.libraryImport.batchPartial', { ok: imported, fail: failed })
      } else if (imported === 1) {
        notify.successKey('sidebar.libraryImport.success')
      } else {
        notify.successKey('sidebar.libraryImport.batchSuccess', { n: imported })
      }
      return true
    } finally {
      busy.value = false
    }
  }

  return { busy, importLibraryFiles }
}
