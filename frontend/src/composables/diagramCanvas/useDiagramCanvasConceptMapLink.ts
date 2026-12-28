import type { ComputedRef, Ref } from 'vue'
import { computed, nextTick, onMounted, onUnmounted, ref } from 'vue'

import { Position } from '@vue-flow/core'

import { BRAINSTORM_CONCEPT_DRAG_MIME } from '@/composables/aiBrainstorm/constants'
import { eventBus } from '@/composables/core/useEventBus'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import {
  CONCEPT_LINK_DATA_TYPE,
  CONCEPT_LINK_FROM_RELATIONSHIP_TYPE,
  type RelationshipLinkDragPayload,
} from '@/composables/diagramCanvas/conceptMapLinkMime'
import { getConceptMapNodeCenter } from '@/composables/diagrams/conceptMapHandles'
import { useLLMResultsStore } from '@/stores'
import { getTopicRootConceptTargetId } from '@/utils/conceptMapTopicRootEdge'

import { conceptMapLinkChaseActive } from './conceptMapLinkChaseState'
import {
  PILL_HALF_HEIGHT,
  PILL_HALF_WIDTH,
  getConceptNodeCenter,
  getConceptNodeEdgePoint,
  getEdgePoint,
  getPositionsFromAngle,
  pickAnchorNodeIdForRelationshipToExistingNode,
  pickAnchorNodeIdForRelationshipToNewConcept,
} from './conceptMapLinkPreviewGeometry'

type DiagramStore = ReturnType<typeof useDiagramSession>

type LinkRelationshipOrigin = {
  connectionId: string
  labelX: number
  labelY: number
  relSource: string
  relTarget: string
}

function buildConceptLinkPreviewPath(
  sourceCenter: { x: number; y: number },
  cursor: { x: number; y: number },
  targetNodeId: string | null,
  nodes: Array<{
    id: string
    position?: { x: number; y: number }
    data?: { nodeType?: string }
    type?: string
  }>
): string {
  const targetNode = targetNodeId ? nodes.find((n) => n.id === targetNodeId) : null
  let targetAtEdge: { x: number; y: number }
  let targetPos: (typeof Position)[keyof typeof Position]
  if (targetNode?.position) {
    const targetCenter = getConceptNodeCenter(targetNode)
    const dx = targetCenter.x - sourceCenter.x
    const dy = targetCenter.y - sourceCenter.y
    targetPos = getPositionsFromAngle(dx, dy).target
    targetAtEdge = getConceptNodeEdgePoint(targetNode, targetPos)
  } else {
    const dx = cursor.x - sourceCenter.x
    const dy = cursor.y - sourceCenter.y
    targetPos = getPositionsFromAngle(dx, dy).target
    targetAtEdge = getEdgePoint(cursor, targetPos, PILL_HALF_WIDTH, PILL_HALF_HEIGHT)
  }
  return `M${sourceCenter.x},${sourceCenter.y} L${targetAtEdge.x},${targetAtEdge.y}`
}

export function useDiagramCanvasConceptMapLink(options: {
  diagramStore: DiagramStore
  screenToFlowCoordinate: (pos: { x: number; y: number }) => { x: number; y: number }
  t: (key: string) => string
  generateRelationship: (
    connectionId: string,
    sourceId: string,
    targetId: string
  ) => void | Promise<unknown>
}): {
  linkDragSourceId: Ref<string | null>
  linkDragCursor: Ref<{ x: number; y: number } | null>
  linkDragTargetNodeId: Ref<string | null>
  linkPreviewPath: ComputedRef<string | null>
  linkPreviewShowArrow: ComputedRef<boolean>
  linkPreviewNoLinkingPhrase: ComputedRef<boolean>
  handleConceptMapDragOver: (event: DragEvent) => void
  handleConceptMapDrop: (event: DragEvent) => void
} {
  const { diagramStore, screenToFlowCoordinate, t, generateRelationship } = options
  const llmResultsStore = useLLMResultsStore()

  const linkDragSourceId = ref<string | null>(null)
  const linkDragFromRelationship = ref<LinkRelationshipOrigin | null>(null)
  const linkDragCursor = ref<{ x: number; y: number } | null>(null)
  const linkDragTargetNodeId = ref<string | null>(null)
  const linkDragNoLinkingPhrase = ref(false)
  let pointerChaseCleanup: (() => void) | null = null
  let activeLinkPointerId: number | null = null

  function isLinkingPhraseNodeId(nodeId: string): boolean {
    const node = diagramStore.data?.nodes?.find((n) => n.id === nodeId)
    return node?.type === 'linking_phrase'
  }

  function isFocusQuestionNodeId(nodeId: string): boolean {
    const node = diagramStore.data?.nodes?.find((n) => n.id === nodeId)
    if (!node) return false
    return (
      node.id === 'focus-question' ||
      node.id === 'topic' ||
      node.type === 'topic' ||
      node.data?.novakRole === 'focus_question'
    )
  }

  function hasDirectConnection(sourceId: string, targetId: string): boolean {
    return (diagramStore.data?.connections ?? []).some(
      (conn) => conn.source === sourceId && conn.target === targetId
    )
  }

  function createBipartiteProposition(
    sourceId: string,
    targetId: string,
    options?: { focusLinkingPhrase?: boolean }
  ): string | null {
    const nodes = diagramStore.data?.nodes ?? []
    const srcNode = nodes.find((n) => n.id === sourceId)
    const tgtNode = nodes.find((n) => n.id === targetId)
    if (!srcNode || !tgtNode) return null

    const dims = diagramStore.nodeDimensions
    const sc = getConceptMapNodeCenter(srcNode, dims)
    const tc = getConceptMapNodeCenter(tgtNode, dims)
    const lpId = `lp-${Date.now()}-${nodes.length}`
    diagramStore.addNode({
      id: lpId,
      text: t('diagram.relationshipPlaceholder'),
      type: 'linking_phrase',
      position: {
        x: Math.round((sc.x + tc.x) / 2 - 40),
        y: Math.round((sc.y + tc.y) / 2 - 14),
      },
      data: { novakRole: 'linking_phrase' },
    })

    diagramStore.addConnection(sourceId, lpId, '', {
      arrowheadDirection: 'none',
      arrowheadLocked: true,
    })
    diagramStore.addConnection(lpId, targetId, '', {
      arrowheadDirection: 'target',
      arrowheadLocked: true,
    })

    if (options?.focusLinkingPhrase) {
      void nextTick(() => {
        diagramStore.selectNodes(lpId)
        eventBus.emit('node:edit_requested', { nodeId: lpId })
      })
    }
    return lpId
  }

  function handleConceptMapLinkDrop(payload: {
    sourceId: string
    targetId: string
    linkedFromConnectionId?: string
    noLinkingPhrase?: boolean
  }) {
    if (diagramStore.type !== 'concept_map') return
    if (payload.linkedFromConnectionId) {
      const connId = diagramStore.addConnection(payload.sourceId, payload.targetId, '', {
        linkedFromConnectionId: payload.linkedFromConnectionId,
        arrowheadDirection: 'target',
        arrowheadLocked: true,
      })
      if (connId) {
        diagramStore.pushHistory('Add link')
      }
      return
    }

    const srcIsLinking = isLinkingPhraseNodeId(payload.sourceId)
    const tgtIsLinking = isLinkingPhraseNodeId(payload.targetId)
    if (srcIsLinking || tgtIsLinking) {
      // Bipartite rule: a linking phrase only links to/from concepts, never lp -> lp or focus banner.
      if (srcIsLinking && tgtIsLinking) return
      if (isFocusQuestionNodeId(payload.sourceId) || isFocusQuestionNodeId(payload.targetId)) return
      if (hasDirectConnection(payload.sourceId, payload.targetId)) return
      const connId = diagramStore.addConnection(payload.sourceId, payload.targetId, '', {
        arrowheadDirection: srcIsLinking ? 'target' : 'none',
        arrowheadLocked: true,
      })
      if (connId) {
        diagramStore.pushHistory(srcIsLinking ? 'Add branch link' : 'Add link')
      }
      return
    }

    if (payload.noLinkingPhrase) {
      const connId = diagramStore.addConnection(payload.sourceId, payload.targetId, '', {
        arrowheadDirection: 'target',
        arrowheadLocked: true,
        noLinkingPhrase: true,
      })
      if (connId) {
        diagramStore.pushHistory('Add direct link')
      }
      return
    }

    const lpId = createBipartiteProposition(payload.sourceId, payload.targetId, {
      focusLinkingPhrase: true,
    })
    if (lpId) {
      diagramStore.pushHistory('Add link')
      if (llmResultsStore.selectedModel) {
        void generateRelationship(lpId, payload.sourceId, payload.targetId)
      }
    }
  }

  function handleConceptMapLabelCleared(payload: {
    connectionId: string
    sourceId: string
    targetId: string
  }) {
    if (diagramStore.type !== 'concept_map') return
    if (!llmResultsStore.selectedModel) return
    generateRelationship(payload.connectionId, payload.sourceId, payload.targetId)
  }

  function handleConceptMapLinkDragStart(payload: {
    sourceId?: string
    connectionId?: string
    labelX?: number
    labelY?: number
    relSource?: string
    relTarget?: string
  }) {
    if (
      payload.labelX != null &&
      payload.labelY != null &&
      payload.relSource &&
      payload.relTarget &&
      payload.connectionId
    ) {
      linkDragFromRelationship.value = {
        connectionId: payload.connectionId,
        labelX: payload.labelX,
        labelY: payload.labelY,
        relSource: payload.relSource,
        relTarget: payload.relTarget,
      }
      linkDragSourceId.value = null
    } else {
      linkDragFromRelationship.value = null
      linkDragSourceId.value = payload.sourceId ?? null
    }
    linkDragCursor.value = null
    linkDragTargetNodeId.value = null
  }

  function resetLinkDragState() {
    linkDragSourceId.value = null
    linkDragFromRelationship.value = null
    linkDragCursor.value = null
    linkDragTargetNodeId.value = null
    linkDragNoLinkingPhrase.value = false
  }

  function endLinkPointerChase() {
    conceptMapLinkChaseActive.value = false
    if (pointerChaseCleanup) {
      pointerChaseCleanup()
      pointerChaseCleanup = null
    }
    activeLinkPointerId = null
  }

  function handleConceptMapLinkDragEnd() {
    endLinkPointerChase()
    resetLinkDragState()
  }

  type LinkHandlePointerStartPayload = {
    pointerId: number
    clientX: number
    clientY: number
    ctrlKey?: boolean
    sourceId?: string
    connectionId?: string
    labelX?: number
    labelY?: number
    relSource?: string
    relTarget?: string
  }

  function handleLinkHandlePointerStart(payload: LinkHandlePointerStartPayload) {
    if (diagramStore.type !== 'concept_map') {
      return
    }
    handleConceptMapLinkDragStart({
      sourceId: payload.sourceId,
      connectionId: payload.connectionId,
      labelX: payload.labelX,
      labelY: payload.labelY,
      relSource: payload.relSource,
      relTarget: payload.relTarget,
    })
    if (!linkDragSourceId.value && !linkDragFromRelationship.value) {
      return
    }
    endLinkPointerChase()
    conceptMapLinkChaseActive.value = true
    activeLinkPointerId = payload.pointerId
    linkDragNoLinkingPhrase.value = Boolean(payload.ctrlKey)
    updateLinkPointerFromClient(payload.clientX, payload.clientY)

    const onPtrMove = (e: PointerEvent) => {
      if (e.pointerId !== activeLinkPointerId) {
        return
      }
      e.preventDefault()
      linkDragNoLinkingPhrase.value = Boolean(e.ctrlKey)
      updateLinkPointerFromClient(e.clientX, e.clientY)
    }
    const onModifierKeyChange = (e: KeyboardEvent) => {
      if (e.key === 'Control') {
        linkDragNoLinkingPhrase.value = e.type === 'keydown'
      } else {
        linkDragNoLinkingPhrase.value = Boolean(e.ctrlKey)
      }
    }
    const onWindowBlur = () => {
      linkDragNoLinkingPhrase.value = false
    }
    const onPtrUp = (e: PointerEvent) => {
      if (e.pointerId !== activeLinkPointerId) {
        return
      }
      if (e.pointerType === 'mouse' && e.button !== 0) return
      commitTouchLinkDropAt(e.clientX, e.clientY, Boolean(e.ctrlKey))
      handleConceptMapLinkDragEnd()
    }
    const onPtrCancel = (e: PointerEvent) => {
      if (e.pointerId !== activeLinkPointerId) {
        return
      }
      handleConceptMapLinkDragEnd()
    }

    const ptrOpts: AddEventListenerOptions = { capture: true, passive: false }
    window.addEventListener('pointermove', onPtrMove, ptrOpts)
    window.addEventListener('pointerup', onPtrUp, ptrOpts)
    window.addEventListener('pointercancel', onPtrCancel, ptrOpts)
    window.addEventListener('keydown', onModifierKeyChange, true)
    window.addEventListener('keyup', onModifierKeyChange, true)
    window.addEventListener('blur', onWindowBlur)

    pointerChaseCleanup = () => {
      window.removeEventListener('pointermove', onPtrMove, true)
      window.removeEventListener('pointerup', onPtrUp, true)
      window.removeEventListener('pointercancel', onPtrCancel, true)
      window.removeEventListener('keydown', onModifierKeyChange, true)
      window.removeEventListener('keyup', onModifierKeyChange, true)
      window.removeEventListener('blur', onWindowBlur)
    }
  }

  function getNodeElTargetIdAt(clientX: number, clientY: number): string | null {
    const el = document.elementFromPoint(clientX, clientY) as Element | null
    const node = el?.closest?.('.vue-flow__node') as HTMLElement | null
    return node?.getAttribute('data-id')?.trim() || null
  }

  function updateLinkPointerFromClient(clientX: number, clientY: number) {
    if (diagramStore.type !== 'concept_map') return
    if (!linkDragSourceId.value && !linkDragFromRelationship.value) return
    const flowPos = screenToFlowCoordinate({ x: clientX, y: clientY })
    linkDragCursor.value = { x: flowPos.x, y: flowPos.y }
    const el = document.elementFromPoint(clientX, clientY) as Element | null
    const nodeEl = el?.closest?.('.vue-flow__node') as HTMLElement | null
    const targetId = nodeEl?.getAttribute('data-id')?.trim() ?? null
    if (linkDragFromRelationship.value) {
      linkDragTargetNodeId.value = targetId
      return
    }
    const src = linkDragSourceId.value
    linkDragTargetNodeId.value = targetId && targetId !== src ? targetId : null
  }

  function applyPaneDropForNodeToNewConcept(
    sourceId: string,
    clientX: number,
    clientY: number,
    options?: { noLinkingPhrase?: boolean }
  ) {
    const flowPos = screenToFlowCoordinate({ x: clientX, y: clientY })
    const fromLinkingPhrase = isLinkingPhraseNodeId(sourceId)
    const noLinkingPhrase = Boolean(options?.noLinkingPhrase) && !fromLinkingPhrase
    diagramStore.addNode({
      id: '',
      text: t('diagram.defaultNewConcept'),
      type: 'branch',
      position: { x: flowPos.x - 50, y: flowPos.y - 18 },
    })
    const nodes = diagramStore.data?.nodes ?? []
    const newId = nodes[nodes.length - 1]?.id
    if (newId) {
      if (fromLinkingPhrase) {
        diagramStore.addConnection(sourceId, newId, '', {
          arrowheadDirection: 'target',
          arrowheadLocked: true,
        })
        void nextTick(() => {
          diagramStore.selectNodes(newId)
          eventBus.emit('node:edit_requested', { nodeId: newId })
        })
      } else if (noLinkingPhrase) {
        diagramStore.addConnection(sourceId, newId, '', {
          arrowheadDirection: 'target',
          arrowheadLocked: true,
          noLinkingPhrase: true,
        })
        void nextTick(() => {
          diagramStore.selectNodes(newId)
          eventBus.emit('node:edit_requested', { nodeId: newId })
        })
      } else {
        const lpId = createBipartiteProposition(sourceId, newId, { focusLinkingPhrase: true })
        if (lpId && llmResultsStore.selectedModel) {
          void generateRelationship(lpId, sourceId, newId)
        }
      }
    }
    diagramStore.pushHistory(
      noLinkingPhrase ? 'Add concept and direct link' : 'Add concept and link'
    )
  }

  function applyPaneDropForRelationshipToNewConcept(
    rel: LinkRelationshipOrigin,
    clientX: number,
    clientY: number
  ) {
    const flowPos = screenToFlowCoordinate({ x: clientX, y: clientY })
    diagramStore.addNode({
      id: '',
      text: t('diagram.defaultNewConcept'),
      type: 'branch',
      position: { x: flowPos.x - 50, y: flowPos.y - 18 },
    })
    const nodes = diagramStore.data?.nodes ?? []
    const newId = nodes[nodes.length - 1]?.id
    const newNode = newId ? nodes.find((n) => n.id === newId) : null
    if (newId && newNode) {
      const getNode = (id: string) => diagramStore.data?.nodes?.find((n) => n.id === id)
      const anchor = pickAnchorNodeIdForRelationshipToNewConcept(
        newNode,
        rel.relSource,
        rel.relTarget,
        (id) => getNode(id)
      )
      const connId = diagramStore.addConnection(anchor, newId, '', {
        linkedFromConnectionId: rel.connectionId,
        arrowheadDirection: 'target',
        arrowheadLocked: true,
      })
      if (connId) {
        diagramStore.pushHistory('Add link from relationship')
      }
    } else {
      diagramStore.pushHistory('Add concept')
    }
  }

  function commitTouchLinkDropAt(clientX: number, clientY: number, noLinkingPhrase = false) {
    if (diagramStore.type !== 'concept_map') return

    const targetId = getNodeElTargetIdAt(clientX, clientY)
    const rel = linkDragFromRelationship.value
    if (rel) {
      if (targetId) {
        const getNode = (id: string) => diagramStore.data?.nodes?.find((n) => n.id === id)
        const anchor = pickAnchorNodeIdForRelationshipToExistingNode(
          targetId,
          rel.relSource,
          rel.relTarget,
          (id) => getNode(id)
        )
        if (anchor === targetId) {
          return
        }
        eventBus.emit('concept_map:link_drop', {
          sourceId: anchor,
          targetId,
          linkedFromConnectionId: rel.connectionId,
        })
        return
      }
      applyPaneDropForRelationshipToNewConcept(rel, clientX, clientY)
      return
    }

    const sourceId = linkDragSourceId.value
    if (!sourceId) return

    if (targetId) {
      if (targetId === sourceId) {
        return
      }
      eventBus.emit('concept_map:link_drop', {
        sourceId,
        targetId,
        ...(noLinkingPhrase ? { noLinkingPhrase: true } : {}),
      })
      return
    }
    applyPaneDropForNodeToNewConcept(sourceId, clientX, clientY, { noLinkingPhrase })
  }

  const linkPreviewPath = computed(() => {
    if (!linkDragCursor.value || diagramStore.type !== 'concept_map') return null
    const rawNodes = diagramStore.data?.nodes ?? []
    const nodes = rawNodes as Array<{
      id: string
      position?: { x: number; y: number }
      data?: { nodeType?: string }
      type?: string
    }>
    const rel = linkDragFromRelationship.value
    if (rel) {
      return buildConceptLinkPreviewPath(
        { x: rel.labelX, y: rel.labelY },
        linkDragCursor.value,
        linkDragTargetNodeId.value,
        nodes
      )
    }
    if (!linkDragSourceId.value) return null
    const sourceNode = rawNodes.find((n) => n.id === linkDragSourceId.value)
    if (!sourceNode?.position) return null
    const sourceCenter = getConceptMapNodeCenter(sourceNode, diagramStore.nodeDimensions)
    return buildConceptLinkPreviewPath(
      sourceCenter,
      linkDragCursor.value,
      linkDragTargetNodeId.value,
      nodes
    )
  })

  const linkPreviewShowArrow = computed(() => {
    if (!linkDragCursor.value || diagramStore.type !== 'concept_map') return false
    const targetNodeId = linkDragTargetNodeId.value
    if (
      targetNodeId &&
      (isLinkingPhraseNodeId(targetNodeId) || isFocusQuestionNodeId(targetNodeId))
    ) {
      return false
    }
    return true
  })

  const linkPreviewNoLinkingPhrase = computed(() => {
    if (
      !linkDragNoLinkingPhrase.value ||
      !linkDragCursor.value ||
      diagramStore.type !== 'concept_map'
    ) {
      return false
    }
    if (linkDragFromRelationship.value) return false
    if (!linkDragSourceId.value || isLinkingPhraseNodeId(linkDragSourceId.value)) return false
    if (linkDragTargetNodeId.value && isLinkingPhraseNodeId(linkDragTargetNodeId.value)) {
      return false
    }
    return true
  })

  function handleConceptMapDragOver(event: DragEvent) {
    if (diagramStore.type !== 'concept_map') return
    const types = event.dataTransfer?.types ?? []
    const hasNodeLink = types.includes(CONCEPT_LINK_DATA_TYPE)
    const hasRelLink = types.includes(CONCEPT_LINK_FROM_RELATIONSHIP_TYPE)
    const hasLinkData = hasNodeLink || hasRelLink
    const hasPaletteConcept = types.includes(BRAINSTORM_CONCEPT_DRAG_MIME)
    if ((hasLinkData || hasPaletteConcept) && event.dataTransfer) {
      event.preventDefault()
      event.dataTransfer.dropEffect = 'copy'
    }
    if (hasLinkData && (linkDragSourceId.value || linkDragFromRelationship.value)) {
      linkDragNoLinkingPhrase.value = Boolean(event.ctrlKey)
      updateLinkPointerFromClient(event.clientX, event.clientY)
    }
  }

  function handleConceptMapDrop(event: DragEvent) {
    if (diagramStore.type !== 'concept_map') return

    const paletteData = event.dataTransfer?.getData(BRAINSTORM_CONCEPT_DRAG_MIME)
    if (paletteData) {
      event.preventDefault()
      const target = event.target as HTMLElement
      if (target.closest('.vue-flow__node')) return
      try {
        const parsed = JSON.parse(paletteData) as {
          text: string
          relationship_label?: string
          skipAutoRootLink?: boolean
        }
        const text = parsed.text
        const rootLinkLabel = (parsed.relationship_label ?? '').trim()
        const flowPos = screenToFlowCoordinate({
          x: event.clientX,
          y: event.clientY,
        })
        diagramStore.addNode({
          id: '',
          text: text || t('diagram.defaultNewConcept'),
          type: 'branch',
          position: { x: flowPos.x - 50, y: flowPos.y - 18 },
        })
        const nodesAfter = diagramStore.data?.nodes ?? []
        const newId = nodesAfter[nodesAfter.length - 1]?.id
        const rootId = parsed.skipAutoRootLink
          ? null
          : getTopicRootConceptTargetId(diagramStore.data?.connections)
        if (newId && rootId) {
          diagramStore.addConnection(rootId, newId, rootLinkLabel)
        }
        diagramStore.pushHistory(newId && rootId ? 'Add concept and link from root' : 'Add concept')
      } catch {
        // Ignore malformed palette data
      }
      return
    }

    const relJson = event.dataTransfer?.getData(CONCEPT_LINK_FROM_RELATIONSHIP_TYPE)
    if (relJson) {
      const target = event.target as HTMLElement
      if (target.closest('.vue-flow__node')) {
        return
      }
      event.preventDefault()
      const flowPos = screenToFlowCoordinate({
        x: event.clientX,
        y: event.clientY,
      })
      let parsed: RelationshipLinkDragPayload
      try {
        parsed = JSON.parse(relJson) as RelationshipLinkDragPayload
      } catch {
        return
      }
      diagramStore.addNode({
        id: '',
        text: t('diagram.defaultNewConcept'),
        type: 'branch',
        position: { x: flowPos.x - 50, y: flowPos.y - 18 },
      })
      const nodes = diagramStore.data?.nodes ?? []
      const newId = nodes[nodes.length - 1]?.id
      const newNode = newId ? nodes.find((n) => n.id === newId) : null
      if (newId && newNode) {
        const getNode = (id: string) => diagramStore.data?.nodes?.find((n) => n.id === id)
        const anchor = pickAnchorNodeIdForRelationshipToNewConcept(
          newNode,
          parsed.sourceNodeId,
          parsed.targetNodeId,
          (id) => getNode(id)
        )
        const connId = diagramStore.addConnection(anchor, newId, '', {
          linkedFromConnectionId: parsed.connectionId,
          arrowheadDirection: 'target',
          arrowheadLocked: true,
        })
        if (connId) {
          diagramStore.pushHistory('Add link from relationship')
        }
      } else {
        diagramStore.pushHistory('Add concept')
      }
      return
    }

    const sourceId = event.dataTransfer?.getData(CONCEPT_LINK_DATA_TYPE)
    if (!sourceId) return

    const target = event.target as HTMLElement
    const nodeElement = target.closest('.vue-flow__node')
    if (nodeElement) {
      return
    }

    event.preventDefault()
    applyPaneDropForNodeToNewConcept(sourceId, event.clientX, event.clientY, {
      noLinkingPhrase: Boolean(event.ctrlKey),
    })
  }

  onMounted(() => {
    eventBus.on('concept_map:link_drop', handleConceptMapLinkDrop)
    eventBus.on('concept_map:label_cleared', handleConceptMapLabelCleared)
    eventBus.on('concept_map:link_handle_pointer_start', handleLinkHandlePointerStart)
    eventBus.on('concept_map:link_drag_end', handleConceptMapLinkDragEnd)
  })

  onUnmounted(() => {
    endLinkPointerChase()
    eventBus.off('concept_map:link_drop', handleConceptMapLinkDrop)
    eventBus.off('concept_map:label_cleared', handleConceptMapLabelCleared)
    eventBus.off('concept_map:link_handle_pointer_start', handleLinkHandlePointerStart)
    eventBus.off('concept_map:link_drag_end', handleConceptMapLinkDragEnd)
  })

  return {
    linkDragSourceId,
    linkDragCursor,
    linkDragTargetNodeId,
    linkPreviewPath,
    linkPreviewShowArrow,
    linkPreviewNoLinkingPhrase,
    handleConceptMapDragOver,
    handleConceptMapDrop,
  }
}
