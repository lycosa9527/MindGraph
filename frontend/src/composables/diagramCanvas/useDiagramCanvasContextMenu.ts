import type { Ref } from 'vue'
import { ref } from 'vue'

import {
  type CanvasClipboardStore,
  pasteCanvasClipboardFromSystem,
} from '@/composables/canvasPage/canvasClipboardEvents'
import { eventBus } from '@/composables/core/useEventBus'
import { diagramInsertLabel, insertLabelFields } from '@/diagramBilingual/insertLabel'
import type { DiagramNode, MindGraphNode } from '@/types'

/** Narrow store surface for this composable (avoids Pinia `Store` deep instantiation). */
export interface DiagramCanvasContextMenuStore extends CanvasClipboardStore {
  clearSelection: () => void
  data?: { languages?: unknown } | null
  addNode: (node: DiagramNode) => void
  pushHistory: (label: string) => void
}

export function useDiagramCanvasContextMenu(options: {
  vueFlowWrapper: Ref<HTMLElement | null>
  getNodes: () => Array<{ id: string }>
  screenToFlowCoordinate: (pos: { x: number; y: number }) => { x: number; y: number }
  presentationDiagramEditLocked: Ref<boolean>
  emitPaneClick: () => void
  diagramStore: DiagramCanvasContextMenuStore
  shouldSuppressPaneClear?: () => boolean
  /** Laptop / touch: double-click empty canvas fits the view. Mouse mode leaves this off. */
  canFitOnPaneDoubleClick?: () => boolean
}) {
  const {
    vueFlowWrapper,
    getNodes,
    screenToFlowCoordinate,
    presentationDiagramEditLocked,
    emitPaneClick,
    diagramStore,
    shouldSuppressPaneClear,
    canFitOnPaneDoubleClick,
  } = options

  function newConceptLabel() {
    return insertLabelFields(
      diagramInsertLabel(diagramStore.data?.languages, 'diagram.defaultNewConcept')
    )
  }

  const contextMenuVisible = ref(false)
  const contextMenuX = ref(0)
  const contextMenuY = ref(0)
  const contextMenuNode = ref<MindGraphNode | null>(null)
  const contextMenuTarget = ref<'node' | 'pane'>('pane')

  const lastPaneClickTime = ref(0)
  const lastPaneClickPosition = ref<{ x: number; y: number } | null>(null)
  const DOUBLE_CLICK_THRESHOLD_MS = 300
  const DOUBLE_CLICK_POSITION_THRESHOLD = 10

  function handlePaneClick(event?: MouseEvent) {
    if (presentationDiagramEditLocked.value) {
      if (shouldSuppressPaneClear?.()) {
        return
      }
      eventBus.emit('canvas:pane_clicked', {})
      emitPaneClick()
      return
    }
    const now = Date.now()
    const previous = lastPaneClickPosition.value
    const isDoubleClick =
      event !== undefined &&
      previous !== null &&
      now - lastPaneClickTime.value < DOUBLE_CLICK_THRESHOLD_MS &&
      Math.abs(event.clientX - previous.x) < DOUBLE_CLICK_POSITION_THRESHOLD &&
      Math.abs(event.clientY - previous.y) < DOUBLE_CLICK_POSITION_THRESHOLD

    if (isDoubleClick && event && diagramStore.type === 'concept_map') {
      const flowPos = screenToFlowCoordinate({
        x: event.clientX,
        y: event.clientY,
      })
      diagramStore.addNode({
        id: '',
        ...newConceptLabel(),
        type: 'branch',
        position: { x: flowPos.x - 50, y: flowPos.y - 18 },
      })
      diagramStore.pushHistory('Add concept')
      lastPaneClickTime.value = 0
      lastPaneClickPosition.value = null
    } else if (isDoubleClick && canFitOnPaneDoubleClick?.()) {
      lastPaneClickTime.value = 0
      lastPaneClickPosition.value = null
      eventBus.emit('view:fit_to_canvas_requested', { animate: true, userInitiated: true })
    } else {
      if (event) {
        lastPaneClickTime.value = now
        lastPaneClickPosition.value = {
          x: event.clientX,
          y: event.clientY,
        }
      }
      if (shouldSuppressPaneClear?.()) {
        return
      }
      /* Selection clear, relationship + inline rec dismiss: useInlineRecommendationsCoordinator */
      eventBus.emit('canvas:pane_clicked', {})
    }
    emitPaneClick()
  }

  function handlePaneContextMenu(event: MouseEvent) {
    event.preventDefault()
    contextMenuX.value = event.clientX
    contextMenuY.value = event.clientY
    contextMenuNode.value = null
    contextMenuTarget.value = 'pane'
    contextMenuVisible.value = true
  }

  function handleNodeContextMenu(event: MouseEvent, node: MindGraphNode) {
    event.preventDefault()
    contextMenuX.value = event.clientX
    contextMenuY.value = event.clientY
    contextMenuNode.value = node
    contextMenuTarget.value = 'node'
    contextMenuVisible.value = true
  }

  function isEventPathInsideVueFlowWrapper(event: MouseEvent): boolean {
    const wrap = vueFlowWrapper.value
    if (!wrap) {
      return false
    }
    return event.composedPath().includes(wrap)
  }

  function findVueFlowNodeFromComposedPath(event: MouseEvent): Element | null {
    for (const n of event.composedPath()) {
      if (n instanceof Element && n.classList.contains('vue-flow__node')) {
        return n
      }
    }
    return null
  }

  function applyContextMenuFromEvent(mouseEvent: MouseEvent): void {
    if (!isEventPathInsideVueFlowWrapper(mouseEvent)) {
      return
    }

    const nodeElement = findVueFlowNodeFromComposedPath(mouseEvent)
    if (nodeElement) {
      const nodeId = nodeElement.getAttribute('data-id')
      if (nodeId) {
        const node = getNodes().find((n) => n.id === nodeId)
        if (node) {
          handleNodeContextMenu(mouseEvent, node as unknown as MindGraphNode)
          return
        }
      }
    }

    handlePaneContextMenu(mouseEvent)
  }

  function handleContextMenuEvent(event: Event): void {
    event.preventDefault()
    if (presentationDiagramEditLocked.value) {
      return
    }
    applyContextMenuFromEvent(event as MouseEvent)
  }

  function closeContextMenu() {
    contextMenuVisible.value = false
    contextMenuNode.value = null
  }

  function handleContextMenuPaste(position: { x: number; y: number; anchorNodeId?: string }) {
    const flowPos = screenToFlowCoordinate({ x: position.x, y: position.y })
    void pasteCanvasClipboardFromSystem(diagramStore, {
      anchorNodeId: position.anchorNodeId,
      flowPosition: flowPos,
    })
  }

  function handleContextMenuAddConcept(position: { x: number; y: number }) {
    const flowPos = screenToFlowCoordinate({ x: position.x, y: position.y })
    diagramStore.addNode({
      id: '',
      ...newConceptLabel(),
      type: 'branch',
      position: { x: flowPos.x - 50, y: flowPos.y - 18 },
    })
    diagramStore.pushHistory('Add concept')
  }

  return {
    contextMenuVisible,
    contextMenuX,
    contextMenuY,
    contextMenuNode,
    contextMenuTarget,
    lastPaneClickTime,
    lastPaneClickPosition,
    handlePaneClick,
    handlePaneContextMenu,
    handleNodeContextMenu,
    handleContextMenuEvent,
    closeContextMenu,
    handleContextMenuPaste,
    handleContextMenuAddConcept,
  }
}
