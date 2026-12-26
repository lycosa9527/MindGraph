/**
 * Save a mind-map branch (or the topic) as a new library diagram.
 * The current canvas stays open; the new diagram is persisted immediately.
 */
import { ref } from 'vue'

import { useLanguage, useNotifications } from '@/composables'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import { getDefaultDiagramName } from '@/composables/editor/useDiagramLabels'
import { useAuthStore, useSavedDiagramsStore } from '@/stores'
import { useDiagramTranslateUiStore } from '@/stores/diagramTranslateUi'
import {
  buildMindMapBranchAsDiagramSpec,
  canSaveMindMapNodeAsDiagram,
  diagramDataFromMindMapSaveSpec,
} from '@/utils/mindMapBranchAsDiagramSpec'

export function useSaveMindMapBranchAsDiagram() {
  const diagramStore = useDiagramSession()
  const savedDiagramsStore = useSavedDiagramsStore()
  const authStore = useAuthStore()
  const translateUi = useDiagramTranslateUiStore()
  const notify = useNotifications()
  const { currentLanguage, promptLanguage } = useLanguage()
  const saving = ref(false)

  function sourceDiagramData() {
    if (translateUi.viewingTranslated) {
      return diagramDataFromMindMapSaveSpec(translateUi.pendingSourceSpec)
    }
    return diagramStore.data
  }

  async function saveMindMapBranchAsDiagram(nodeId: string): Promise<boolean> {
    if (saving.value) return false
    saving.value = true
    try {
      const diagramType = diagramStore.type
      if (diagramType !== 'mindmap' && diagramType !== 'mind_map') return false
      const data = sourceDiagramData()
      if (!data) {
        if (translateUi.viewingTranslated) {
          notify.errorKey('diagram.contextMenu.saveBranchAsDiagramFailed')
        }
        return false
      }
      const node = data.nodes.find((item) => item.id === nodeId)
      if (!canSaveMindMapNodeAsDiagram(node)) return false

      if (!authStore.isAuthenticated) {
        notify.warningKey('notification.signInToUse')
        return false
      }
      if (!savedDiagramsStore.canSaveMore) {
        notify.errorKey('sidebar.libraryImport.saveLimit')
        return false
      }

      const extracted = buildMindMapBranchAsDiagramSpec(data, nodeId)
      if (!extracted) {
        notify.errorKey('diagram.contextMenu.saveBranchAsDiagramFailed')
        return false
      }

      const title = extracted.title || getDefaultDiagramName('mind_map', currentLanguage.value)
      const saved = await savedDiagramsStore.saveDiagram(
        title,
        'mind_map',
        extracted.spec,
        promptLanguage.value
      )
      if (!saved) {
        if (authStore.isAuthenticated && savedDiagramsStore.canSaveMore) {
          notify.errorKey('diagram.contextMenu.saveBranchAsDiagramFailed')
        }
        return false
      }
      notify.successKey('diagram.contextMenu.saveBranchAsDiagramSuccess', { title: saved.title })
      return true
    } finally {
      saving.value = false
    }
  }

  return { saveMindMapBranchAsDiagram }
}
