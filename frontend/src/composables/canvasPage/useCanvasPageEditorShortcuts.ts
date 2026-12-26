import { type Ref, onMounted, onUnmounted } from 'vue'

import { useVueFlow } from '@vue-flow/core'

import {
  resolveEnterKeyEvent,
  resolveInsertKeyEvent,
  resolveTabKeyEvent,
} from '@/composables/canvasPage/canvasPageEditorShortcutRouting'
import {
  isDiagramDeleteKey,
  resolveDiagramDeleteNodeIds,
} from '@/composables/canvasPage/diagramDeleteKey'
import { fileCanvasDiagramInFolder } from '@/composables/canvasPage/fileCanvasDiagramInFolder'
import {
  bindCanvasCollabHistoryContext,
  tryCollabGuardedRedo,
  tryCollabGuardedUndo,
} from '@/composables/canvasPage/useCanvasCollabHistoryGuard'
import { useMindMapSideToolbarState } from '@/composables/canvasToolbar/useMindMapSideToolbarState'
import { eventBus } from '@/composables/core/useEventBus'
import { useEditorShortcuts, useKeyboard } from '@/composables/core/useKeyboard'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import {
  buildDiagramSaveGuardState,
  flushDiagramSaveWithFeedback,
  recordManualSaveSnapshot,
} from '@/composables/editor/diagramSaveFeedback'
import { useDiagramAutoSave } from '@/composables/editor/useDiagramAutoSave'
import {
  buildMindMapNavRectsFromLayout,
  findMindMapNodeInDirection,
  isMindMapDiagramType,
  mindMapArrowKeyToDirection,
  resolveMindMapNavStartId,
} from '@/composables/mindMap/mindMapArrowNavigation'
import {
  clearMindMapPostEditSiblingAnchor,
  initInlineEditEnterGuard,
  isMindMapCanvasEnterGuarded,
  shouldBlockCanvasEnterShortcut,
} from '@/composables/mindMap/mindMapCanvasEnterGuard'
import { toggleLearningSheetAnswersVisibility } from '@/composables/mindMap/useLearningSheetCustomMode'
import {
  useMindMapV2Chrome,
  useMindMapV2FamilyVisual,
} from '@/composables/mindMap/useMindMapV2Chrome'
import {
  useAuthStore,
  useCanvasExportStore,
  useDiagramStore,
  useLLMResultsStore,
  usePanelsStore,
  useSavedDiagramsStore,
} from '@/stores'
import { useMindMapSubgraphPreviewStore } from '@/stores/mindMapSubgraphPreview'

type ActiveEditorEntry = { user_id: number }
type DiagramAutoSaveApi = ReturnType<typeof useDiagramAutoSave>

export function useCanvasPageEditorShortcuts(options: {
  workshopCode: Ref<string | null>
  activeEditors: Ref<Map<string, ActiveEditorEntry>>
  relationshipActiveEntry: Ref<unknown>
  diagramAutoSave: DiagramAutoSaveApi
  isCollabGuest: Ref<boolean>
}): { handleSaveKey: (folderId?: string) => Promise<void> } {
  initInlineEditEnterGuard()

  const { workshopCode, activeEditors, relationshipActiveEntry, diagramAutoSave, isCollabGuest } =
    options
  const diagramStore = useDiagramStore()
  const canvasExportStore = useCanvasExportStore()
  const authStore = useAuthStore()
  const llmResultsStore = useLLMResultsStore()
  const previewStore = useMindMapSubgraphPreviewStore()
  const savedDiagramsStore = useSavedDiagramsStore()
  const notify = useNotifications()
  const { t } = useLanguage()

  bindCanvasCollabHistoryContext(workshopCode, activeEditors)

  const panelsStore = usePanelsStore()
  const useMindMapV2 = useMindMapV2Chrome()
  const useMindMapV2Family = useMindMapV2FamilyVisual()
  const { activeTool, closeActiveTool } = useMindMapSideToolbarState()
  const { getSelectedNodes } = useVueFlow(diagramStore.vueFlowId)

  function isTypingInInput(): boolean {
    const active = document.activeElement as HTMLElement
    if (
      active?.tagName === 'INPUT' ||
      active?.tagName === 'TEXTAREA' ||
      !!active?.isContentEditable
    ) {
      return true
    }
    return !!active?.closest?.('.inline-edit-input, .inline-edit-wrapper')
  }

  function handleDeleteKey(): void {
    const ids = resolveDiagramDeleteNodeIds(
      getSelectedNodes.value.map((node) => node.id),
      diagramStore.selectedNodes
    )
    if (ids.length > 0) {
      const current = diagramStore.selectedNodes
      const sameSelection =
        current.length === ids.length && ids.every((id, index) => current[index] === id)
      if (!sameSelection) diagramStore.selectNodes(ids)
    }
    eventBus.emit('diagram:delete_selected_requested', {})
  }

  function onExportCaptureKeydown(event: KeyboardEvent): void {
    if (!canvasExportStore.exportSessionActive) return
    const active = document.activeElement
    const canvasField =
      active instanceof Element &&
      Boolean(
        active.closest('.diagram-canvas, .vue-flow, .inline-edit-input, .inline-edit-wrapper')
      )
    if (isTypingInInput() && !canvasField) return
    event.preventDefault()
    event.stopImmediatePropagation()
  }

  function onDeleteKeyCapture(event: KeyboardEvent): void {
    if (event.repeat || event.ctrlKey || event.metaKey || event.altKey) return
    if (!isDiagramDeleteKey(event)) return
    if (isTypingInInput()) return
    event.preventDefault()
    event.stopPropagation()
    handleDeleteKey()
  }

  function handleAddNodeKey() {
    if (isTypingInInput()) return
    if (diagramStore.type === 'concept_map') return
    eventBus.emit('diagram:add_node_requested', {})
  }

  function handleAddChildKey() {
    if (isTypingInInput()) return
    if (diagramStore.type === 'concept_map') return
    if (
      diagramStore.type === 'mindmap' ||
      diagramStore.type === 'mind_map' ||
      diagramStore.type === 'tree_map' ||
      diagramStore.type === 'brace_map' ||
      diagramStore.type === 'flow_map' ||
      diagramStore.type === 'multi_flow_map' ||
      diagramStore.type === 'double_bubble_map'
    ) {
      eventBus.emit('diagram:add_child_requested', {})
    }
  }

  function handleTabKey(event: KeyboardEvent) {
    if (event.repeat) return
    if (isTypingInInput()) return
    const routed = resolveTabKeyEvent(diagramStore.type)
    if (!routed) return
    eventBus.emit(routed, {})
  }

  function handleInsertKey(event: KeyboardEvent) {
    if (event.repeat) return
    if (isTypingInInput()) return
    const routed = resolveInsertKeyEvent(diagramStore.type)
    if (routed) {
      eventBus.emit(routed, {})
    }
  }

  function handleEnterKey(event: KeyboardEvent) {
    if (event.repeat) return
    if (shouldBlockCanvasEnterShortcut(event)) return
    if (isMindMapCanvasEnterGuarded()) return
    if (isTypingInInput()) return
    const routed = resolveEnterKeyEvent(diagramStore.type)
    if (routed) {
      eventBus.emit(routed, {})
      return
    }
    handleAddChildKey()
  }

  function handleSpaceEditKey(event: KeyboardEvent) {
    if (event.repeat) return
    if (isTypingInInput()) return
    if (diagramStore.type === 'concept_map') return
    const selectedId = diagramStore.selectedNodes[0]
    if (!selectedId) return
    eventBus.emit('node:edit_requested', { nodeId: selectedId })
  }

  function handleMindMapArrowKey(key: string) {
    if (isTypingInInput()) return
    if (!useMindMapV2Family.value) return
    if (!isMindMapDiagramType(diagramStore.type)) return
    const direction = mindMapArrowKeyToDirection(key)
    if (!direction) return

    const rects = buildMindMapNavRectsFromLayout(diagramStore.vueFlowNodes, (nodeId) =>
      diagramStore.getNodeDimension(nodeId)
    )
    if (rects.length === 0) return

    const startId = resolveMindMapNavStartId(diagramStore.selectedNodes, rects)
    if (!startId) return

    const nextId = findMindMapNodeInDirection(startId, direction, rects)
    if (nextId) {
      clearMindMapPostEditSiblingAnchor()
      diagramStore.selectNodes(nextId)
    }
  }

  function handleUndoKey() {
    if (isTypingInInput()) return
    tryCollabGuardedUndo()
  }

  function handleRedoKey() {
    if (isTypingInInput()) return
    tryCollabGuardedRedo()
  }

  function handleEscapeKey() {
    if (isTypingInInput()) return
    if (useMindMapV2.value && activeTool.value) {
      closeActiveTool()
      return
    }
    if (panelsStore.mindmatePanel.isOpen) {
      panelsStore.closeMindmate()
      return
    }
    if (panelsStore.diagramBrainstormPanel.isOpen) {
      panelsStore.closeDiagramBrainstorm()
      return
    }
    if (panelsStore.propertyPanel.isOpen) {
      panelsStore.closePropertyPanel()
      return
    }
    diagramStore.clearSelection()
  }

  function handleClearNodeTextKey() {
    if (isTypingInInput()) return
    if (relationshipActiveEntry.value) return
    const selected = [...diagramStore.selectedNodes]
    if (selected.length === 0) {
      notify.warningKey('notification.selectNodeToClear')
      return
    }
    const protectedIds = [
      'topic',
      'event',
      'flow-topic',
      'left-topic',
      'right-topic',
      'dimension-label',
      'outer-boundary',
    ]
    let clearedCount = 0
    const isLearningSheet = diagramStore.isLearningSheet

    for (const nodeId of selected) {
      if (protectedIds.includes(nodeId)) continue
      const node = diagramStore.data?.nodes?.find((n) => n.id === nodeId)
      if (node && node.type !== 'topic' && node.type !== 'center' && node.type !== 'boundary') {
        if (isLearningSheet) {
          if (diagramStore.emptyNodeForLearningSheet(nodeId)) {
            clearedCount++
          }
        } else {
          if (diagramStore.emptyNode(nodeId)) {
            clearedCount++
          }
        }
      }
    }

    if (clearedCount > 0) {
      diagramStore.pushHistory(
        isLearningSheet
          ? t('notification.historyEmptyLearning')
          : t('notification.historyClearNodes')
      )
      notify.success(
        isLearningSheet
          ? t('notification.canvasClearNodesLearning', { count: clearedCount })
          : t('notification.canvasClearNodes', { count: clearedCount })
      )
      if (isLearningSheet) {
        diagramAutoSave.performSave()
      }
    } else {
      notify.warningKey('notification.cannotClearTopicOrCenter')
    }
  }

  function handleToggleLearningSheetAnswersKey() {
    if (isTypingInInput()) return
    toggleLearningSheetAnswersVisibility()
  }

  function handleRecalcLayoutKey() {
    if (isTypingInInput()) return
    diagramStore.recalculateDiagramLayout()
  }

  async function handleSaveKey(folderId?: string) {
    if (!authStore.isAuthenticated) {
      notify.warningKey('editor.saveNeedsLogin')
      return
    }
    const targetFolderId = typeof folderId === 'string' ? folderId.trim() : ''
    const filing = targetFolderId !== ''
    const result = await flushDiagramSaveWithFeedback({
      flush: () => diagramAutoSave.flush({ bypassSuppressGuard: true, forcePersist: true }),
      guardState: buildDiagramSaveGuardState({
        llmGenerating: llmResultsStore.isGenerating,
        subgraphGenerating: previewStore.isGenerating,
        collabSessionActive: diagramStore.collabSessionActive,
        isCollabGuest: isCollabGuest.value,
      }),
      t,
      notifySuccess: (message) => {
        if (!filing) notify.success(message)
      },
      notifyWarning: (message) => notify.warning(message),
      onSlotsFull: () => eventBus.emit('canvas:show_slot_full_modal', {} as never),
    })
    recordManualSaveSnapshot(result)
    if (!filing) return
    const diagramId = result.diagramId ?? savedDiagramsStore.activeDiagramId
    if (diagramId) {
      await savedDiagramsStore.saveDiagramToLibrary(diagramId)
    }
    const currentFolderId =
      savedDiagramsStore.diagrams.find((diagram) => diagram.id === diagramId)?.folder_id ?? null
    await fileCanvasDiagramInFolder({
      saved: result.saved,
      diagramId,
      folderId: targetFolderId,
      currentFolderId,
      folders: savedDiagramsStore.folders,
      moveDiagramToFolder: (id, nextFolderId) =>
        savedDiagramsStore.moveDiagramToFolder(id, nextFolderId),
      notifySuccessKey: (key, params) => notify.successKey(key, params),
      notifyErrorKey: (key) => notify.errorKey(key),
      notifySaved: () => notify.successKey('editor.savedSuccess'),
    })
  }

  function handleCopyKey(): void {
    if (isTypingInInput()) return
    diagramStore.copySelectedNodes()
  }

  function handleCutKey(): void {
    if (isTypingInInput()) return
    diagramStore.cutSelectedNodes()
  }

  function handlePasteKey(): void {
    if (isTypingInInput()) return
    if (!diagramStore.canPaste) return
    const anchor = diagramStore.selectedNodes[0]
    diagramStore.pasteClipboardAt({ anchorNodeId: anchor })
  }

  useEditorShortcuts({
    undo: handleUndoKey,
    redo: handleRedoKey,
    save: handleSaveKey,
    escape: handleEscapeKey,
    addNode: handleAddNodeKey,
    clearNodeText: handleClearNodeTextKey,
    copy: handleCopyKey,
    cut: handleCutKey,
    paste: handlePasteKey,
  })

  onMounted(() => {
    window.addEventListener('keydown', onExportCaptureKeydown, true)
    window.addEventListener('keydown', onDeleteKeyCapture, true)
  })

  onUnmounted(() => {
    window.removeEventListener('keydown', onExportCaptureKeydown, true)
    window.removeEventListener('keydown', onDeleteKeyCapture, true)
  })

  useKeyboard([
    { key: 'Tab', handler: handleTabKey },
    { key: 'Insert', handler: handleInsertKey },
    { key: 'Enter', handler: handleEnterKey },
    { key: ' ', handler: handleSpaceEditKey },
    { key: 'ArrowUp', handler: () => handleMindMapArrowKey('ArrowUp') },
    { key: 'ArrowDown', handler: () => handleMindMapArrowKey('ArrowDown') },
    { key: 'ArrowLeft', handler: () => handleMindMapArrowKey('ArrowLeft') },
    { key: 'ArrowRight', handler: () => handleMindMapArrowKey('ArrowRight') },
    { key: 'h', ctrl: true, shift: true, handler: handleToggleLearningSheetAnswersKey },
    { key: 'l', ctrl: true, shift: true, handler: handleRecalcLayoutKey },
  ])

  return { handleSaveKey }
}
