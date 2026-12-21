/**
 * useBranchMoveDrag - Long-press drag-and-drop for moving/swapping nodes
 * across all thinking map types.
 *
 * Desktop: move the pointer → ghost follows the cursor → release on a slot.
 * Touch: hold still → ghost sits above the finger → drag onto a slot → lift.
 * Laptop touch: move the finger to drag, same as the pointer.
 * Lifting before the finger moves, or with no slot under the aim point, cancels.
 *
 * Mindmap & tree_map use moveMindMapBranch / moveTreeMapBranch (hierarchical).
 * All other diagram types use moveNodeBySwap (position swap).
 * Bridge map and double bubble map diff nodes move as pairs.
 */
import { computed, onUnmounted, ref } from 'vue'

import { useVueFlow } from '@vue-flow/core'

import { formatBrushActive } from '@/composables/canvasToolbar/useCanvasFormatBrush'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import {
  getDropPreviewBorderRadius,
  getDropTargetShapeClass,
} from '@/composables/diagramCanvas/diagramCanvasZoomPaneStyles'
import { DEFAULT_CENTER_X } from '@/composables/diagrams/layoutConfig'
import { type BranchDropHitBox, resolveBranchDropHit } from '@/composables/editor/branchMoveDropHit'
import {
  getSwapGroup,
  getTopicId,
  isHierarchicalDropCandidate,
  isTopLevelTreeMapNode,
  usesHierarchicalMove,
} from '@/composables/editor/branchMoveGroups'
import { isDragPracticePicking } from '@/composables/mindMap/useDragPractice'
import { isLearningSheetCustomPickActive } from '@/composables/mindMap/useLearningSheetCustomMode'
import { resolveMindMapTopicBorderColor } from '@/config/mindMapGeometry'
import { getMindMapThemeForDiagram } from '@/config/mindMapThemes'
import { getMindmapBranchColor } from '@/config/mindmapColors'
import { ANIMATION } from '@/config/uiConfig'
import { isDiagramPresentationReadOnly } from '@/stores/diagram/presentationReadOnlyGuard'
import { flowStepInsertionAxis } from '@/stores/specLoader/flowMapSerpentine'
import type { MindGraphNode, NodeStyle } from '@/types'
import { isFlowMapStepNode } from '@/utils/flowMapIdentity'
import { mindMapBranchPaintBox } from '@/utils/mindMapBranchPaintBox'
import { isSessionMindMapV2VisualDesignActive } from '@/utils/mindMapCanvasMode'
import { isPositionalMindMapBranchId } from '@/utils/mindMapLocation'
import { nodeShapeBorderRadius } from '@/utils/nodeShapeStyle'

const DEFAULT_NODE_WIDTH = 120
const DEFAULT_NODE_HEIGHT = 50
/** Touch: allow finger jitter before cancelling the long-press timer. */
const TOUCH_LONG_PRESS_MOVE_THRESHOLD_SQ = 28 * 28
/** Start branch drag after this movement (px) — mouse only; no need to wait for long-press. */
const DRAG_START_THRESHOLD_SQ = 8 * 8
/** Put the touch aim point above the fingertip so the slot stays visible. */
const TOUCH_AIM_LIFT_PX = 56

export interface DropTarget {
  type: 'topic' | 'child' | 'before' | 'after'
  nodeId: string
}

export interface BranchMoveGhostPreview {
  label: string
  width: number
  height: number
  backgroundColor: string
  textColor: string
  borderColor: string
  fontSize: string
  fontWeight: string
  borderRadius: string
  shapeClass: string
  variant: 'standard' | 'underline'
}

export interface BranchMoveState {
  active: boolean
  draggedNodeId: string | null
  cursorPos: { x: number; y: number } | null
  dropTarget: DropTarget | null
  hiddenIds: Set<string>
  branchColor: { fill: string; border: string }
  nodeStartPos: { x: number; y: number; width: number; height: number } | null
  animationPhase: 'shrinking' | 'following'
  draggedGhost: BranchMoveGhostPreview | null
}

export function useBranchMoveDrag(options?: {
  allowNodeMove?: () => boolean
  /** Laptop: a finger drag starts on movement, without waiting for a long-press. */
  touchDragStartsOnMove?: () => boolean
}) {
  const diagramStore = useDiagramSession()
  const { screenToFlowCoordinate, getNodes, getViewport } = useVueFlow(diagramStore.vueFlowId)

  const pendingNodeId = ref<string | null>(null)
  const longPressNodeId = ref<string | null>(null)
  const longPressTimer = ref<ReturnType<typeof setTimeout> | null>(null)
  const cursorPos = ref<{ x: number; y: number } | null>(null)
  const lastMouseDownPos = ref<{ clientX: number; clientY: number } | null>(null)
  const dropTarget = ref<DropTarget | null>(null)
  const capturedBranchColor = ref<{ fill: string; border: string }>(getMindmapBranchColor(0))
  const nodeStartPos = ref<{ x: number; y: number; width: number; height: number } | null>(null)
  const animationPhase = ref<'shrinking' | 'following'>('shrinking')
  const draggedGhost = ref<BranchMoveGhostPreview | null>(null)

  let touchOrigin = false
  let touchDragMoved = false
  let awaitingTapConfirm = false

  const active = computed(() => pendingNodeId.value !== null)

  const hiddenIds = computed(() => {
    const id = pendingNodeId.value
    if (!id) return new Set<string>()
    return diagramStore.getNodeGroupIds(id)
  })

  const branchColor = computed(() => capturedBranchColor.value)

  const state = computed<BranchMoveState>(() => ({
    active: active.value,
    draggedNodeId: pendingNodeId.value,
    cursorPos: cursorPos.value,
    dropTarget: dropTarget.value,
    hiddenIds: hiddenIds.value,
    branchColor: branchColor.value,
    nodeStartPos: nodeStartPos.value,
    animationPhase: animationPhase.value,
    draggedGhost: draggedGhost.value,
  }))

  function resolveDiagramType(node?: MindGraphNode): string {
    return node?.data?.diagramType ?? diagramStore.type ?? diagramStore.data?.type ?? ''
  }

  function isMindMapBranchNode(nodeId: string, node?: MindGraphNode): boolean {
    const dt = resolveDiagramType(node)
    if (dt !== 'mindmap' && dt !== 'mind_map') return false
    return node?.type === 'branch' || isPositionalMindMapBranchId(nodeId)
  }

  function getNodeDimensions(node: MindGraphNode, nodeId?: string): { w: number; h: number } {
    const id = nodeId ?? node.id ?? ''
    const cached = id ? diagramStore.nodeDimensions[id] : undefined
    if (cached?.width && cached?.height) {
      return { w: cached.width, h: cached.height }
    }

    const graphNode = node as MindGraphNode & { dimensions?: { width: number; height: number } }
    const dims = graphNode.dimensions
    if (dims?.width && dims?.height) return { w: dims.width, h: dims.height }
    const style =
      typeof node.style === 'object' && node.style !== null
        ? (node.style as Record<string, unknown>)
        : undefined
    const styleW = style?.width as number | undefined
    const styleH = style?.height as number | undefined
    const dataSize = node.data?.style?.size as number | undefined
    if (dataSize) return { w: dataSize, h: dataSize }
    return { w: styleW ?? DEFAULT_NODE_WIDTH, h: styleH ?? DEFAULT_NODE_HEIGHT }
  }

  function readGhostFromDom(nodeId: string): BranchMoveGhostPreview | null {
    const nodeEl = document.querySelector(
      `.vue-flow__node[data-id="${CSS.escape(nodeId)}"]`
    ) as HTMLElement | null
    const branchEl = nodeEl?.querySelector(
      '.branch-node, .mind-map-node, .mind-map-legacy-node'
    ) as HTMLElement | null
    if (!branchEl) return null

    const zoom = getViewport().zoom || 1
    const rect = branchEl.getBoundingClientRect()
    if (rect.width <= 0 || rect.height <= 0) return null

    const cs = getComputedStyle(branchEl)
    const labelEl = branchEl.querySelector(
      '.inline-edit-display, .mind-map-underline-text .inline-edit-display'
    )
    const label = (labelEl?.textContent ?? '').trim() || '…'
    const isUnderline = branchEl.classList.contains('mind-map-underline-node')
    const isLegacyPill = branchEl.classList.contains('mind-map-legacy-node')
    const looksPill =
      isLegacyPill || cs.borderRadius === '9999px' || parseFloat(cs.borderRadius) >= 100

    return {
      label,
      width: Math.max(rect.width / zoom, DEFAULT_NODE_WIDTH),
      height: Math.max(rect.height / zoom, DEFAULT_NODE_HEIGHT),
      backgroundColor: cs.backgroundColor,
      textColor: cs.color,
      borderColor: cs.borderColor,
      fontSize: cs.fontSize,
      fontWeight: cs.fontWeight,
      borderRadius: cs.borderRadius,
      shapeClass: isUnderline ? 'is-underline' : looksPill ? 'is-pill' : '',
      variant: isUnderline ? 'underline' : 'standard',
    }
  }

  function buildDraggedGhost(
    nodeId: string,
    node: MindGraphNode | undefined
  ): BranchMoveGhostPreview | null {
    if (!node) return readGhostFromDom(nodeId)
    if (!isMindMapBranchNode(nodeId, node)) return null

    const storeNode = diagramStore.data?.nodes.find((n) => n.id === nodeId)
    const persistedStyle = (diagramStore.data?._node_styles?.[nodeId] ?? {}) as Record<
      string,
      unknown
    >
    const label = String(node.data?.label ?? storeNode?.text ?? '').trim() || '…'
    const { w, h } = getNodeDimensions(node, nodeId)
    const dataStyle = {
      ...persistedStyle,
      ...(storeNode?.style ?? {}),
      ...(node.data?.style ?? {}),
    } as Record<string, unknown>
    const vueStyle =
      typeof node.style === 'object' && node.style !== null
        ? (node.style as Record<string, unknown>)
        : {}

    const theme = getMindMapThemeForDiagram(diagramStore.data)
    const v2Visuals = isSessionMindMapV2VisualDesignActive(diagramStore.mindMapCanvasMode)
    const branchIndex = (node.data?.branchIndex as number | undefined) ?? 0
    const branchPalette = getMindmapBranchColor(branchIndex, v2Visuals ? 'v2' : 'legacy')
    const paintBox = v2Visuals
      ? mindMapBranchPaintBox(
          {
            id: nodeId,
            type: 'branch',
            style: dataStyle as NodeStyle,
            data: node.data as Record<string, unknown> | undefined,
          },
          diagramStore.data?.connections,
          diagramStore.data?._mindmap_diagram_style as string | undefined
        )
      : null
    const nodeShape = paintBox?.shape ?? 'oval'
    const isUnderline = paintBox?.shape === 'underline'
    const fontSizePx = paintBox?.fontSize ?? dataStyle.fontSize ?? 16
    const fontSize =
      typeof fontSizePx === 'number' ? `${fontSizePx}px` : String(fontSizePx ?? '16px')
    const shapeClass = getDropTargetShapeClass(node as MindGraphNode)
    const borderRadius = isUnderline
      ? '0px'
      : v2Visuals
        ? nodeShapeBorderRadius(nodeShape, true)
        : getDropPreviewBorderRadius(node as MindGraphNode)

    const ghost: BranchMoveGhostPreview = {
      label,
      width: Math.max(w, DEFAULT_NODE_WIDTH),
      height: Math.max(h, DEFAULT_NODE_HEIGHT),
      backgroundColor: String(
        dataStyle.backgroundColor ??
          vueStyle.backgroundColor ??
          (isUnderline ? 'transparent' : v2Visuals ? theme.backgroundColor : branchPalette.fill)
      ),
      textColor: String(
        dataStyle.textColor ?? vueStyle.color ?? (v2Visuals ? theme.textColor : '#333333')
      ),
      borderColor: String(
        dataStyle.borderColor ??
          vueStyle.borderColor ??
          (v2Visuals
            ? (resolveMindMapTopicBorderColor(null) ?? theme.borderColor)
            : branchPalette.border)
      ),
      fontSize,
      fontWeight: String(dataStyle.fontWeight ?? vueStyle.fontWeight ?? 'normal'),
      borderRadius,
      shapeClass,
      variant: isUnderline ? 'underline' : 'standard',
    }

    return ghost
  }

  /** Screen pixels of slack so a finger still hits the node it is aiming at. */
  function flowHitPad(): number {
    const zoom = getViewport().zoom
    const safe = zoom > 0.05 ? zoom : 1
    return 72 / safe
  }

  const flowAxis = computed(() => flowStepInsertionAxis(diagramStore.data?.nodes ?? []))

  function hitTestHierarchical(
    nodes: MindGraphNode[],
    flowX: number,
    flowY: number
  ): DropTarget | null {
    const dt = diagramStore.type ?? ''
    const topicId = getTopicId(dt)
    const topic = nodes.find((n) => n.id === topicId)
    if (topic?.position) {
      const { w, h } = getNodeDimensions(topic)
      if (
        flowX >= topic.position.x &&
        flowX <= topic.position.x + w &&
        flowY >= topic.position.y &&
        flowY <= topic.position.y + h
      ) {
        return { type: 'topic', nodeId: topicId }
      }
    }
    const storeNodes = diagramStore.data?.nodes
    const hidden = hiddenIds.value
    const draggedId = pendingNodeId.value
    const boxes: BranchDropHitBox[] = []
    for (const node of nodes) {
      const nid = node.id ?? ''
      if (
        !isHierarchicalDropCandidate(dt, nid, topicId, nodes) &&
        !isHierarchicalDropCandidate(dt, nid, topicId, storeNodes)
      ) {
        continue
      }
      if (hidden.has(nid) || nid === draggedId) continue
      const pos = node.position ?? { x: 0, y: 0 }
      const { w, h: nodeH } = getNodeDimensions(node)
      // Tree categories sit in a horizontal row — use left/right insert zones.
      const storeNode = storeNodes?.find((item) => item.id === nid)
      const axis =
        dt === 'tree_map' && storeNode && isTopLevelTreeMapNode(nid, storeNodes)
          ? 'horizontal'
          : 'vertical'
      boxes.push({ id: nid, x: pos.x, y: pos.y, w, h: nodeH, axis })
    }
    return resolveBranchDropHit(boxes, flowX, flowY, flowHitPad())
  }

  function hitTestSwap(nodes: MindGraphNode[], flowX: number, flowY: number): DropTarget | null {
    const dt = diagramStore.type ?? ''
    const draggedId = pendingNodeId.value
    if (!draggedId) return null
    const storeNodes = diagramStore.data?.nodes
    const dragGroup = getSwapGroup(dt, draggedId, storeNodes)
    if (!dragGroup) return null
    const draggedStore = storeNodes?.find((node) => node.id === draggedId)
    const dragIsFlowStep = dt === 'flow_map' && !!draggedStore && isFlowMapStepNode(draggedStore)
    const pad = flowHitPad()
    const h = hiddenIds.value
    let best: DropTarget | null = null
    let bestScore = Infinity
    for (const node of nodes) {
      const nid = node.id ?? ''
      if (h.has(nid) || nid === draggedId) continue
      if (getSwapGroup(dt, nid, storeNodes) !== dragGroup) continue
      if (dt === 'brace_map' && node.data?.originalNode?.type === 'topic') continue
      const pos = node.position ?? { x: 0, y: 0 }
      const { w: nodeW, h: nodeH } = getNodeDimensions(node)
      const dx = Math.max(0, pos.x - flowX, flowX - pos.x - nodeW)
      const dy = Math.max(0, pos.y - flowY, flowY - pos.y - nodeH)
      if (dx > pad || dy > pad) continue
      // Step hit padding can cover a neighboring step, or a smaller substep.
      // Prefer the actual step under the pointer. Other swaps prefer smaller boxes.
      const score = dragIsFlowStep ? dx * dx + dy * dy : nodeW * nodeH
      if (!Number.isFinite(score) || score >= bestScore) continue
      if (dragIsFlowStep) {
        const target = storeNodes?.find((item) => item.id === nid)
        if (!target || !isFlowMapStepNode(target)) continue
        const axis = flowAxis.value(nid)
        const onLeft = flowX < pos.x + nodeW / 2
        const before = axis === 'vertical' ? flowY < pos.y + nodeH / 2 : onLeft === (axis === 'ltr')
        best = { type: before ? 'before' : 'after', nodeId: nid }
      } else {
        best = { type: 'child', nodeId: nid }
      }
      bestScore = score
    }
    return best
  }

  function hitTest(flowX: number, flowY: number): DropTarget | null {
    const nodes = getNodes.value as MindGraphNode[]
    const dt = diagramStore.type ?? ''
    if (usesHierarchicalMove(dt)) {
      return hitTestHierarchical(nodes, flowX, flowY)
    }
    return hitTestSwap(nodes, flowX, flowY)
  }

  function clearTimer(): void {
    if (longPressTimer.value) {
      clearTimeout(longPressTimer.value)
      longPressTimer.value = null
    }
  }

  const captureOpt = { capture: true }

  function removeAllListeners(): void {
    document.removeEventListener('mouseup', handleDocumentMouseUp, captureOpt)
    document.removeEventListener('mousemove', handleDocumentMouseMove, captureOpt)
    document.removeEventListener('touchmove', handleDocumentTouchMove, captureOpt)
    document.removeEventListener('touchend', handleDocumentTouchEnd, captureOpt)
    document.removeEventListener('touchcancel', handleDocumentTouchCancel, captureOpt)
    document.removeEventListener('mouseup', handleCancelTimer, captureOpt)
    document.removeEventListener('touchend', handleCancelTimer, captureOpt)
    document.removeEventListener('touchcancel', handleCancelTimer, captureOpt)
    document.removeEventListener('touchmove', handleCancelTouchMove, captureOpt)
    document.removeEventListener('touchmove', handlePreDragTouchMove, captureOpt)
    document.removeEventListener('mousemove', handlePreDragMouseMove, captureOpt)
    document.documentElement.removeEventListener('mouseleave', handleMouseLeave)
    document.removeEventListener('keydown', handleEscape)
  }

  function cleanup(): void {
    clearTimer()
    pendingNodeId.value = null
    longPressNodeId.value = null
    cursorPos.value = null
    dropTarget.value = null
    nodeStartPos.value = null
    animationPhase.value = 'shrinking'
    draggedGhost.value = null
    lastMouseDownPos.value = null
    touchOrigin = false
    touchDragMoved = false
    awaitingTapConfirm = false
    removeAllListeners()
  }

  function executeDrop(draggedId: string, target: DropTarget | string): void {
    const drop: DropTarget = typeof target === 'string' ? { type: 'child', nodeId: target } : target
    const dt = diagramStore.type ?? ''
    if (usesHierarchicalMove(dt)) {
      handleDropHierarchical(draggedId, drop)
      return
    }
    if (dt === 'flow_map' && (drop.type === 'before' || drop.type === 'after')) {
      diagramStore.moveNodeBySwap(draggedId, drop.nodeId, drop.type)
      return
    }
    diagramStore.moveNodeBySwap(draggedId, drop.nodeId)
  }

  function handleDropHierarchical(nodeId: string, target: DropTarget): void {
    const dt = diagramStore.type ?? ''
    const isTreeMap = dt === 'tree_map'
    if (isTreeMap) {
      if (target.type === 'topic') {
        diagramStore.moveTreeMapBranch(nodeId, 'topic', target.nodeId)
      } else if (target.type === 'before' || target.type === 'after') {
        diagramStore.moveTreeMapBranch(nodeId, target.type, target.nodeId)
      } else if (
        isTopLevelTreeMapNode(target.nodeId, diagramStore.data?.nodes) &&
        !isTopLevelTreeMapNode(nodeId, diagramStore.data?.nodes)
      ) {
        // Leaf onto category center → append under that category.
        diagramStore.moveTreeMapBranch(nodeId, 'child', target.nodeId)
      } else {
        // Same-level center drop inserts after the target (not a swap).
        diagramStore.moveTreeMapBranch(nodeId, 'after', target.nodeId)
      }
    } else {
      if (target.type === 'topic') {
        const flowX = cursorPos.value?.x ?? DEFAULT_CENTER_X + 1
        diagramStore.moveMindMapBranch(nodeId, 'topic', undefined, undefined, flowX)
      } else if (target.type === 'before') {
        diagramStore.moveMindMapBranch(nodeId, 'before', target.nodeId)
      } else if (target.type === 'after') {
        diagramStore.moveMindMapBranch(nodeId, 'after', target.nodeId)
      } else if (target.type === 'child') {
        diagramStore.moveMindMapBranch(nodeId, 'child', target.nodeId)
      }
    }
  }

  // ---- Desktop: mouse handlers ----

  /**
   * Mouse keeps the last slot so the outline stays up across a gap.
   * Touch clears it: a lift with no box in view cancels.
   */
  function assignDropTarget(flowX: number, flowY: number): void {
    const next = hitTest(flowX, flowY)
    if (next) {
      dropTarget.value = next
      return
    }
    if (touchOrigin) dropTarget.value = null
  }

  function touchAimClient(clientX: number, clientY: number): { x: number; y: number } {
    return { x: clientX, y: clientY - TOUCH_AIM_LIFT_PX }
  }

  function attachActiveDragListeners(): void {
    document.removeEventListener('mouseup', handleCancelTimer, captureOpt)
    document.removeEventListener('touchend', handleCancelTimer, captureOpt)
    document.removeEventListener('touchcancel', handleCancelTimer, captureOpt)
    document.removeEventListener('touchmove', handleCancelTouchMove, captureOpt)
    document.removeEventListener('touchmove', handlePreDragTouchMove, captureOpt)
    document.removeEventListener('mousemove', handlePreDragMouseMove, captureOpt)

    if (touchOrigin) {
      document.addEventListener('touchmove', handleDocumentTouchMove, {
        capture: true,
        passive: false,
      })
      document.addEventListener('touchend', handleDocumentTouchEnd, captureOpt)
      document.addEventListener('touchcancel', handleDocumentTouchCancel, captureOpt)
    } else {
      document.addEventListener('mouseup', handleDocumentMouseUp, captureOpt)
      document.addEventListener('mousemove', handleDocumentMouseMove, captureOpt)
      document.documentElement.addEventListener('mouseleave', handleMouseLeave)
    }
    document.addEventListener('keydown', handleEscape)
  }

  function beginDragForNode(nodeId: string): void {
    clearTimer()
    activateDragMode(nodeId)
    attachActiveDragListeners()
  }

  function handlePreDragMouseMove(e: MouseEvent): void {
    if (!longPressTimer.value || !longPressNodeId.value || !lastMouseDownPos.value) return
    const dx = e.clientX - lastMouseDownPos.value.clientX
    const dy = e.clientY - lastMouseDownPos.value.clientY
    if (dx * dx + dy * dy < DRAG_START_THRESHOLD_SQ) return
    beginDragForNode(longPressNodeId.value)
    handleDocumentMouseMove(e)
  }

  function handleDocumentMouseUp(event: MouseEvent): void {
    if (event.button !== 0) return
    const target = dropTarget.value
    const nodeId = pendingNodeId.value
    if (!nodeId) return

    if (target && target.nodeId !== nodeId) {
      executeDrop(nodeId, target)
    }
    cleanup()
  }

  function handleDocumentMouseMove(e: MouseEvent): void {
    const flow = screenToFlowCoordinate({ x: e.clientX, y: e.clientY })
    cursorPos.value = { x: flow.x, y: flow.y }
    assignDropTarget(flow.x, flow.y)
  }

  function handleMouseLeave(): void {
    cleanup()
  }

  function handleEscape(e: KeyboardEvent): void {
    if (e.key === 'Escape') cleanup()
  }

  // ---- Mobile: touch handlers ----

  function handleDocumentTouchMove(e: TouchEvent): void {
    if (e.touches.length !== 1) return
    if (e.cancelable) e.preventDefault()
    const touch = e.touches[0]
    const origin = lastMouseDownPos.value
    if (origin) {
      const dx = touch.clientX - origin.clientX
      const dy = touch.clientY - origin.clientY
      if (dx * dx + dy * dy >= DRAG_START_THRESHOLD_SQ) touchDragMoved = true
    }
    const aim = touchAimClient(touch.clientX, touch.clientY)
    const flow = screenToFlowCoordinate(aim)
    cursorPos.value = { x: flow.x, y: flow.y }
    if (touchDragMoved) assignDropTarget(flow.x, flow.y)
  }

  function handleDocumentTouchEnd(): void {
    const target = dropTarget.value
    const nodeId = pendingNodeId.value
    if (!nodeId) return

    if (touchDragMoved && target && target.nodeId !== nodeId) {
      executeDrop(nodeId, target)
    }
    cleanup()
  }

  /** Interrupted drag (OS steal / incoming call) — abort, do not await tap-confirm. */
  function handleDocumentTouchCancel(): void {
    cleanup()
  }

  function handleCancelTouchMove(e: TouchEvent): void {
    if (!longPressTimer.value || !lastMouseDownPos.value) return
    if (e.touches.length !== 1) return
    const touch = e.touches[0]
    const dx = touch.clientX - lastMouseDownPos.value.clientX
    const dy = touch.clientY - lastMouseDownPos.value.clientY
    if (dx * dx + dy * dy > TOUCH_LONG_PRESS_MOVE_THRESHOLD_SQ) {
      handleCancelTimer()
    }
  }

  function handlePreDragTouchMove(e: TouchEvent): void {
    if (active.value || !longPressNodeId.value || !lastMouseDownPos.value) return
    if (e.touches.length !== 1) return
    const touch = e.touches[0]
    const dx = touch.clientX - lastMouseDownPos.value.clientX
    const dy = touch.clientY - lastMouseDownPos.value.clientY
    if (dx * dx + dy * dy < DRAG_START_THRESHOLD_SQ) return
    if (e.cancelable) e.preventDefault()
    beginDragForNode(longPressNodeId.value)
    handleDocumentTouchMove(e)
  }

  // ---- Activation (shared by mouse & touch) ----

  function activateDragMode(nodeId: string): void {
    const vfNodes = getNodes.value as MindGraphNode[]
    const node = vfNodes.find((n) => n.id === nodeId)
    const idx =
      (node?.data?.branchIndex as number) ??
      (node?.data?.groupIndex as number) ??
      (node?.data?.pairIndex as number) ??
      0
    const diagramType = node?.data?.diagramType as string | undefined
    const isMindMapNode = diagramType === 'mindmap' || diagramType === 'mind_map'
    const paletteMode =
      isMindMapNode && isSessionMindMapV2VisualDesignActive(diagramStore.mindMapCanvasMode)
        ? ('v2' as const)
        : ('legacy' as const)
    capturedBranchColor.value = getMindmapBranchColor(idx, paletteMode)
    const pos = node?.position ?? { x: 0, y: 0 }
    const { w, h } = node
      ? getNodeDimensions(node, nodeId)
      : { w: DEFAULT_NODE_WIDTH, h: DEFAULT_NODE_HEIGHT }
    nodeStartPos.value = { x: pos.x, y: pos.y, width: w, height: h }
    draggedGhost.value = buildDraggedGhost(nodeId, node) ?? readGhostFromDom(nodeId)
    pendingNodeId.value = nodeId
    animationPhase.value = draggedGhost.value ? 'following' : 'shrinking'
    const lastPos = lastMouseDownPos.value
    const screenPos =
      lastPos === null
        ? null
        : touchOrigin
          ? touchAimClient(lastPos.clientX, lastPos.clientY)
          : { x: lastPos.clientX, y: lastPos.clientY }
    const flowPos =
      screenPos !== null
        ? screenToFlowCoordinate(screenPos)
        : { x: pos.x + w / 2, y: pos.y + h / 2 }
    cursorPos.value = { x: flowPos.x, y: flowPos.y }
    if (!touchOrigin) assignDropTarget(flowPos.x, flowPos.y)
    if (!draggedGhost.value) {
      setTimeout(() => {
        animationPhase.value = 'following'
      }, 280)
    }
  }

  /**
   * Called by node components on mousedown/touchstart.
   * Returns true if the event was consumed (tap-to-confirm or cancel).
   */
  function onBranchMovePointerDown(
    nodeId: string,
    isEditing: boolean,
    clientX?: number,
    clientY?: number,
    fromTouch?: boolean,
    mouseButton?: number
  ): boolean {
    if (!fromTouch && mouseButton !== 0) return false
    if (isDiagramPresentationReadOnly() || Boolean(diagramStore.isReadonly)) return false
    if (formatBrushActive.value) return false
    if (isLearningSheetCustomPickActive() || isDragPracticePicking()) return false
    if (options?.allowNodeMove && !options.allowNodeMove()) return false
    const dt = diagramStore.type
    if (!dt) return false
    if (isEditing) return false

    if (active.value && pendingNodeId.value) {
      const draggedId = pendingNodeId.value
      if (nodeId !== draggedId && getSwapGroup(dt, nodeId, diagramStore.data?.nodes)) {
        executeDrop(draggedId, nodeId)
      }
      cleanup()
      return true
    }

    if (!getSwapGroup(dt, nodeId, diagramStore.data?.nodes)) return false
    if (dt === 'brace_map') {
      const node = diagramStore.data?.nodes.find((n) => n.id === nodeId)
      if (node?.type === 'topic') return false
    }

    clearTimer()
    touchOrigin = !!fromTouch
    if (clientX !== undefined && clientY !== undefined) {
      lastMouseDownPos.value = { clientX, clientY }
    }
    longPressNodeId.value = nodeId
    const laptopTouchDrag = Boolean(fromTouch && options?.touchDragStartsOnMove?.())
    if (!laptopTouchDrag) {
      const armMs = fromTouch ? ANIMATION.TOUCH_LONG_PRESS_MS : ANIMATION.LONG_PRESS_MS
      longPressTimer.value = setTimeout(() => {
        longPressTimer.value = null
        if (longPressNodeId.value) {
          beginDragForNode(longPressNodeId.value)
        }
      }, armMs)
    }

    document.addEventListener('mouseup', handleCancelTimer, captureOpt)
    if (!fromTouch) {
      document.addEventListener('mousemove', handlePreDragMouseMove, captureOpt)
    }
    if (fromTouch) {
      document.addEventListener('touchend', handleCancelTimer, captureOpt)
      document.addEventListener('touchcancel', handleCancelTimer, captureOpt)
      document.addEventListener(
        'touchmove',
        laptopTouchDrag ? handlePreDragTouchMove : handleCancelTouchMove,
        captureOpt
      )
    }
    return false
  }

  function handleCancelTimer(event?: Event): void {
    if (event instanceof MouseEvent && event.button !== 0) return
    if (longPressTimer.value || longPressNodeId.value) {
      clearTimer()
      longPressNodeId.value = null
      lastMouseDownPos.value = null
      touchOrigin = false
      document.removeEventListener('mouseup', handleCancelTimer, captureOpt)
      document.removeEventListener('touchend', handleCancelTimer, captureOpt)
      document.removeEventListener('touchcancel', handleCancelTimer, captureOpt)
      document.removeEventListener('touchmove', handleCancelTouchMove, captureOpt)
      document.removeEventListener('touchmove', handlePreDragTouchMove, captureOpt)
      document.removeEventListener('mousemove', handlePreDragMouseMove, captureOpt)
    }
  }

  function onBranchMovePointerUp(mouseButton?: number): void {
    if (mouseButton !== undefined && mouseButton !== 0) return
    if (longPressTimer.value) {
      document.removeEventListener('mouseup', handleCancelTimer, captureOpt)
    }
  }

  function cancelDrag(): void {
    if (active.value) {
      cleanup()
    }
  }

  onUnmounted(cleanup)

  return {
    state,
    onBranchMovePointerDown,
    onBranchMovePointerUp,
    cancelDrag,
    awaitingTapConfirm: computed(() => awaitingTapConfirm),
  }
}
