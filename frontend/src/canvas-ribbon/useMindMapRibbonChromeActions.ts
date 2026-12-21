/**
 * Shared actions for New-canvas ribbon and status bar. Does not change the V2 diagram.
 */
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import {
  tryCollabGuardedRedo,
  tryCollabGuardedUndo,
} from '@/composables/canvasPage/useCanvasCollabHistoryGuard'
import { useCanvasToolbarApps } from '@/composables/canvasToolbar/useCanvasToolbarApps'
import { eventBus } from '@/composables/core/useEventBus'
import { useNotifications } from '@/composables/core/useNotifications'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import { useDiagramImport } from '@/composables/editor/useDiagramImport'
import { useNodeActions } from '@/composables/editor/useNodeActions'
import { useCanvasLlmMenu } from '@/composables/llm/useCanvasLlmMenu'
import { usePanelsStore, useUIStore } from '@/stores'
import { navigateBackFromCanvas } from '@/utils/canvasBackNavigation'

export function useMindMapRibbonChromeActions() {
  const router = useRouter()
  const route = useRoute()
  const notify = useNotifications()
  const diagramStore = useDiagramSession()
  const uiStore = useUIStore()
  const panelsStore = usePanelsStore()
  const { handleAddNode, handleDeleteNode } = useNodeActions({
    registerEventBusListeners: false,
  })
  const { handleAIGenerate } = useCanvasToolbarApps()
  const { triggerImportInPlace, triggerConceptMapImportInPlace } = useDiagramImport()
  const { llmMenu, selectedLlm, selectedLlmRow, selectLlm } = useCanvasLlmMenu()

  const nodeCount = computed(() => diagramStore.data?.nodes?.length ?? 0)
  const canUndo = computed(() => diagramStore.canUndo)
  const canRedo = computed(() => diagramStore.canRedo)
  const selectedId = computed(() => diagramStore.selectedNodes[0] ?? null)
  const selectedNode = computed(() => diagramStore.selectedNodeData[0] ?? null)
  const hasSelection = computed(() => diagramStore.selectedNodes.length > 0)
  const lineModeOn = computed(() => uiStore.wireframeMode)
  const isLearningSheet = computed(() => diagramStore.isLearningSheet)
  const isMindmateOpen = computed(() => panelsStore.mindmatePanel.isOpen)
  const isDiagramBrainstormOpen = computed(() => panelsStore.diagramBrainstormPanel.isOpen)

  function goBack(): void {
    if (route.path.startsWith('/training')) return
    navigateBackFromCanvas(router, route.path)
  }

  function emptySelected(): void {
    const nodeId = selectedId.value
    if (!nodeId) {
      notify.warningKey('canvas.toolbar.selectNodesFirst')
      return
    }
    diagramStore.emptyNode(nodeId)
  }

  function toggleLineMode(): void {
    uiStore.toggleWireframe()
  }

  function openDiagramBrainstorm(): void {
    eventBus.emit('panel:open_requested', { panel: 'diagramBrainstorm', source: 'mind-map-ribbon' })
  }

  function toggleMindmate(): void {
    if (panelsStore.mindmatePanel.isOpen) {
      panelsStore.closeMindmate()
      return
    }
    panelsStore.openMindmate()
  }

  function fitView(): void {
    eventBus.emit('view:fit_diagram_requested', {})
  }

  return {
    llmMenu,
    selectedLlmRow,
    nodeCount,
    canUndo,
    canRedo,
    selectedId,
    selectedNode,
    hasSelection,
    selectedLlm,
    lineModeOn,
    isLearningSheet,
    isMindmateOpen,
    isDiagramBrainstormOpen,
    goBack,
    handleAddNode,
    handleDeleteNode,
    emptySelected,
    handleAIGenerate,
    toggleLineMode,
    openDiagramBrainstorm,
    toggleMindmate,
    undo: tryCollabGuardedUndo,
    redo: tryCollabGuardedRedo,
    exportPng: () => {
      eventBus.emit('toolbar:export_requested', { format: 'png' })
    },
    saveMg: () => {
      eventBus.emit('toolbar:export_requested', { format: 'mg' })
    },
    importMg: () => {
      if (diagramStore.type === 'concept_map') {
        triggerConceptMapImportInPlace()
        return
      }
      triggerImportInPlace()
    },
    fitView,
    selectLlm,
  }
}
