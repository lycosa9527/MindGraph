/**
 * Ribbon commands — reuses existing stores, node actions, and event-bus paths.
 */
import { computed, reactive } from 'vue'

import { pasteCanvasClipboardFromSystem } from '@/composables/canvasPage/canvasClipboardEvents'
import { useCanvasReset } from '@/composables/canvasPage/useCanvasReset'
import { useCanvasToolbarApps } from '@/composables/canvasToolbar/useCanvasToolbarApps'
import { useMindMapSideToolbarState } from '@/composables/canvasToolbar/useMindMapSideToolbarState'
import { eventBus } from '@/composables/core/useEventBus'
import { useNotifications } from '@/composables/core/useNotifications'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import { useNodeActions } from '@/composables/editor/useNodeActions'
import { useNodeExplainEditGate } from '@/composables/mindMap/nodeExplainEditGate'
import { useLearningSheetCustomMode } from '@/composables/mindMap/useLearningSheetCustomMode'
import { CANVAS_MINDMAP_EXPORT_MENU_ITEMS } from '@/config/canvasExportMenu'
import { useCanvasExportStore } from '@/stores'

import type { DiagramInsertActionId } from './diagramInsertActions'
import { useMindMapRibbonChromeActions } from './useMindMapRibbonChromeActions'

export function useMindMapRibbonActions() {
  const chrome = useMindMapRibbonChromeActions()
  const notify = useNotifications()
  const diagramStore = useDiagramSession()
  const { resetToDefaultTemplate } = useCanvasReset()
  const {
    handleAddChild,
    handleAddSibling,
    handleAddBranch,
    handleAddNode,
    handleAddCause,
    handleAddEffect,
    handleDeleteNode,
  } = useNodeActions({
    registerEventBusListeners: false,
  })
  const { handleAIGenerate } = useCanvasToolbarApps()
  const sideToolbar = useMindMapSideToolbarState()
  const { locked: explainLockedUntilConfirm } = useNodeExplainEditGate()
  const learningSheet = useLearningSheetCustomMode()
  const canvasExportStore = useCanvasExportStore()

  const canPaste = computed(() => diagramStore.canPaste)
  const structureMode = computed(() => {
    void diagramStore.data?.nodes?.length
    void diagramStore.data?.connections?.length
    return diagramStore.getMindMapStructureMode()
  })
  const flowStructureMode = computed(() => {
    void diagramStore.data?.nodes?.length
    void diagramStore.data?.connections?.length
    return diagramStore.getFlowMapStructureMode()
  })

  function requireSelection(): boolean {
    if (diagramStore.selectedNodes.length === 0) {
      notify.warningKey('canvas.toolbar.selectNodesFirst')
      return false
    }
    return true
  }

  function runDiagramInsert(id: DiagramInsertActionId): void {
    if (id === 'child') {
      handleAddChildClick()
      return
    }
    if (id === 'sibling') {
      handleAddSibling()
      return
    }
    if (id === 'step') {
      handleAddNode()
      return
    }
    if (id === 'substep' || id === 'leaf' || id === 'subpart' || id === 'difference') {
      handleAddChild()
      return
    }
    if (id === 'cause') {
      handleAddCause()
      return
    }
    if (id === 'effect') {
      handleAddEffect()
      return
    }
    handleAddNode()
  }

  function toggleFlowOrientation(): void {
    diagramStore.toggleFlowMapOrientation()
    notify.successKey('canvas.toolbar.layoutDirectionToggled')
  }

  function handleAddChildClick(): void {
    const selectedId = diagramStore.selectedNodes[0]
    if (!selectedId || selectedId === 'topic' || selectedId === 'tree-topic') {
      handleAddBranch()
      return
    }
    handleAddChild()
  }

  function copySelected(): void {
    if (!requireSelection()) return
    diagramStore.copySelectedNodes()
  }

  function cutSelected(): void {
    if (!requireSelection()) return
    diagramStore.cutSelectedNodes()
  }

  async function pasteAtSelection(): Promise<void> {
    const anchor = diagramStore.selectedNodes[0]
    await pasteCanvasClipboardFromSystem(diagramStore, { anchorNodeId: anchor })
  }

  function requestSave(folderId?: string): void {
    const targetFolderId = typeof folderId === 'string' ? folderId.trim() : ''
    eventBus.emit('canvas:save_requested', targetFolderId ? { folderId: targetFolderId } : {})
  }

  function exportFormat(format: string): void {
    eventBus.emit('toolbar:export_requested', {
      format,
      options: { ...canvasExportStore.mergedExportOptions },
    })
  }

  function requestWorksheetText(preferLearningSheet = false): void {
    if (!diagramStore.data?.nodes?.length) {
      notify.warningKey('canvas.toolbar.createDiagramFirst')
      return
    }
    eventBus.emit('toolbar:worksheet_text_requested', {
      preferLearningSheet: preferLearningSheet === true,
    })
  }

  function recallSnapshot(versionNumber: number): void {
    eventBus.emit('snapshot:recall_requested', { versionNumber })
  }

  function deleteSnapshot(versionNumber: number): void {
    eventBus.emit('snapshot:delete_requested', { versionNumber })
  }

  function renameSnapshot(versionNumber: number): void {
    eventBus.emit('snapshot:rename_requested', { versionNumber })
  }

  function restoreCurrentVersion(): void {
    eventBus.emit('snapshot:current_requested', {})
  }

  async function resetTemplate(): Promise<void> {
    await resetToDefaultTemplate()
  }

  function setStructure(mode: 'balanced' | 'right'): void {
    if (diagramStore.setMindMapStructureMode(mode)) {
      notify.successKey('canvas.toolbar.mindMapStructureApplied')
    }
  }

  function setFlowStructureMode(mode: 'row' | 'stack' | 'vertical'): void {
    if (diagramStore.setFlowMapStructureMode(mode)) {
      notify.successKey('canvas.toolbar.flowStructureApplied')
    }
  }

  function zoomIn(): void {
    eventBus.emit('view:zoom_in_requested', {})
  }

  function zoomOut(): void {
    eventBus.emit('view:zoom_out_requested', {})
  }

  function zoomSet(percent: number): void {
    const zoom = Math.max(0.1, Math.min(4, percent / 100))
    eventBus.emit('view:zoom_set_requested', { zoom })
  }

  function fitToScreen(): void {
    eventBus.emit('view:fit_to_canvas_requested', { animate: true, userInitiated: true })
  }

  function toggleHand(active?: boolean): void {
    eventBus.emit('view:hand_tool_toggle_requested', { active })
  }

  function startPresentation(): void {
    eventBus.emit('presentation:start_requested', {})
  }

  function startSpeechMode(): void {
    eventBus.emit('presentation:slides_requested', {})
  }

  function openCollab(mode: 'organization' | 'network' | 'stop'): void {
    eventBus.emit('collab:open_requested', { mode })
  }

  function openSideTool(tool: Parameters<typeof sideToolbar.openTool>[0]): void {
    sideToolbar.openTool(tool)
  }

  function requestAiSubgraph(): void {
    const nodeId = diagramStore.selectedNodes[0]
    if (!nodeId) {
      notify.warningKey('canvas.toolbar.selectNodesFirst')
      return
    }
    eventBus.emit('mindmap:ai_subgraph_requested', { nodeId })
  }

  function requestExplainNode(): void {
    if (explainLockedUntilConfirm.value) return
    const nodeId = diagramStore.selectedNodes[0]
    if (!nodeId) {
      notify.warningKey('canvas.toolbar.selectNodesFirst')
      return
    }
    eventBus.emit('mindmap:explain_node_requested', { nodeId })
  }

  function resetNodeStyles(): void {
    const nodeId = diagramStore.selectedNodes[0]
    if (!nodeId) {
      notify.warningKey('canvas.toolbar.selectNodesFirst')
      return
    }
    diagramStore.clearNodeStyle(nodeId)
  }

  return reactive({
    ...chrome,
    handleAIGenerate,
    handleAddChildClick,
    handleAddSibling,
    handleDeleteNode,
    runDiagramInsert,
    toggleFlowOrientation,
    canPaste,
    copySelected,
    cutSelected,
    pasteAtSelection,
    requestSave,
    exportFormat,
    exportMenuItems: CANVAS_MINDMAP_EXPORT_MENU_ITEMS,
    requestWorksheetText,
    restoreCurrentVersion,
    recallSnapshot,
    deleteSnapshot,
    renameSnapshot,
    resetTemplate,
    structureMode,
    setStructure,
    flowStructureMode,
    setFlowStructureMode,
    zoomIn,
    zoomOut,
    zoomSet,
    fitToScreen,
    toggleHand,
    startPresentation,
    startSpeechMode,
    openCollab,
    openSideTool,
    requestAiSubgraph,
    requestExplainNode,
    explainLockedUntilConfirm,
    resetNodeStyles,
    learningSheet,
  })
}
