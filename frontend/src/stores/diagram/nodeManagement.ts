import { isThinkingMapDiagramType } from '@/canvas-ribbon/diagramRibbonCapabilities'
import {
  omitNodeStyleLayoutSizes,
  pickFormatBrushStyle,
} from '@/composables/canvasToolbar/formatBrushStyle'
import { getMindmapBranchColor } from '@/config/mindmapColors'
import { resolveConceptMapConceptStyle } from '@/config/novakConceptMapStyle'
import { diagramInsertLabel, insertLabelFields } from '@/diagramBilingual/insertLabel'
import type { Connection, DiagramNode } from '@/types'
import {
  BRIDGE_MAP_UID_DATA_KEY,
  type BridgePairSide,
  isBridgeMapPairNode,
  stampBridgePairData,
  takeBridgeMapStableId,
} from '@/utils/bridgeMapIdentity'
import {
  BUBBLE_MAP_UID_DATA_KEY,
  BUBBLE_TOPIC_NODE_ID,
  isBubbleMapAttributeNode,
  stampBubbleAttributeData,
  takeBubbleMapStableId,
} from '@/utils/bubbleMapIdentity'
import {
  CIRCLE_BOUNDARY_NODE_ID,
  CIRCLE_MAP_UID_DATA_KEY,
  CIRCLE_TOPIC_NODE_ID,
  isCircleMapContextNode,
  stampCircleContextData,
  takeCircleMapStableId,
} from '@/utils/circleMapIdentity'
import {
  flowMapChildBelongsToStep,
  isFlowMapStepNode,
  isFlowMapSubstepNode,
} from '@/utils/flowMapIdentity'
import { readMindMapAdornments } from '@/utils/mindMapAdornments'
import { isSessionMindMapV2VisualDesignActive } from '@/utils/mindMapCanvasMode'
import {
  MULTI_FLOW_EVENT_NODE_ID,
  MULTI_FLOW_UID_DATA_KEY,
  isMultiFlowCauseNode,
  isMultiFlowEffectNode,
  readMultiFlowRole,
  stampMultiFlowData,
  takeMultiFlowMapStableId,
} from '@/utils/multiFlowMapIdentity'
import { thinkingMapImageNodeIds } from '@/utils/nodeImageFrame'
import { safeRandomUUID } from '@/utils/safeRandomUUID'

import { useConceptMapRelationshipStore } from '../conceptMapRelationship'
import {
  recalculateBubbleMapLayout,
  recalculateCircleMapLayout,
  recalculateMultiFlowMapLayout,
} from '../specLoader'
import { resizeDoubleBubbleLabels } from '../specLoader/doubleBubbleMap'
import { isLearningSheetBlankedNode } from '../specLoader/mindMapLearningSheet'
import { applyTreeMapTopicLayoutToNodes } from '../specLoader/treeMapTopicLayout'
import { collabForeignLockBlocksAnyId, emitCollabDeleteBlocked } from './collabHelpers'
import { commitDeleteLayout } from './commitDeleteLayout'
import { stripConceptMapFocusQuestionPrefix } from './diagramDefaultLabels'
import { emitCtxEvent } from './events'
import { syncMindMapSummaryNodeText } from './mindMapSummaryOps'
import { applyMindMapTextEditBox } from './mindMapTextEditSize'
import { isDiagramPresentationReadOnly } from './presentationReadOnlyGuard'
import {
  applyThinkingMapTypographyRelayout,
  nodeStylePatchHasTypography,
} from './thinkingMapTypographyRelayout'
import { type DiagramContext, STRUCTURAL_SPEC_RELOAD } from './types'

export function useNodeManagementSlice(ctx: DiagramContext) {
  function updateNode(nodeId: string, updates: Partial<DiagramNode>): boolean {
    if (isDiagramPresentationReadOnly(ctx)) return false
    if (!ctx.data.value?.nodes) return false

    const nodeIndex = ctx.data.value.nodes.findIndex((n) => n.id === nodeId)
    if (nodeIndex === -1) return false

    const oldNode = ctx.data.value.nodes[nodeIndex]
    let merged: DiagramNode = {
      ...oldNode,
      ...updates,
    }
    if (updates.style !== undefined) {
      merged = {
        ...merged,
        style: { ...(oldNode.style || {}), ...updates.style },
      }
      if (
        (ctx.type.value === 'mindmap' || ctx.type.value === 'mind_map') &&
        Object.keys(updates.style).length > 0
      ) {
        merged = {
          ...merged,
          style: omitNodeStyleLayoutSizes(merged.style) ?? {},
        }
        if (!ctx.data.value._node_styles) {
          ctx.data.value._node_styles = {}
        }
        ctx.data.value._node_styles[nodeId] = {
          ...(ctx.data.value._node_styles[nodeId] || {}),
          ...pickFormatBrushStyle(merged.style),
        }
      }
    }

    // Keep data.label in sync with text so vue-flow nodes render the latest label.
    if ('text' in updates && typeof merged.text === 'string' && merged.data != null) {
      ;(merged.data as Record<string, unknown>).label = merged.text
    }
    if ('textSecondary' in updates && merged.data != null) {
      ;(merged.data as Record<string, unknown>).labelSecondary = merged.textSecondary ?? ''
    }

    if (
      (ctx.type.value === 'mindmap' || ctx.type.value === 'mind_map') &&
      (('text' in updates && typeof merged.text === 'string') || 'textSecondary' in updates)
    ) {
      syncMindMapSummaryNodeText(
        ctx.data.value,
        nodeId,
        merged.text ?? '',
        'textSecondary' in updates ? String(merged.textSecondary ?? '') : undefined
      )
    }

    const treeTopicLayoutBump =
      ctx.type.value === 'tree_map' &&
      nodeId === 'tree-topic' &&
      (('text' in updates && updates.text !== undefined) ||
        'textSecondary' in updates ||
        (updates.style && nodeStylePatchHasTypography(updates.style)))

    if (treeTopicLayoutBump) {
      delete ctx.nodeDimensions.value['tree-topic']
      ctx.data.value.nodes = applyTreeMapTopicLayoutToNodes(ctx.data.value.nodes, nodeIndex, merged)
      ctx.layoutRecalcTrigger.value++
    } else {
      ctx.data.value.nodes[nodeIndex] = merged
    }

    if (('text' in updates || 'textSecondary' in updates) && ctx.commitLearningSheetNodeContent) {
      const written = ctx.data.value.nodes.find((node) => node.id === nodeId)
      const nextText = String(written?.text ?? '')
      const nextSecondary =
        'textSecondary' in updates ? String(written?.textSecondary ?? '') : undefined
      ctx.commitLearningSheetNodeContent(nodeId, nextText, nextSecondary)
    }

    const isNovakFocusNode =
      ctx.type.value === 'concept_map' &&
      (nodeId === 'focus-question' ||
        (merged.data as { novakRole?: unknown } | undefined)?.novakRole === 'focus_question')
    if (
      ctx.type.value === 'concept_map' &&
      (nodeId === 'topic' || isNovakFocusNode) &&
      'text' in updates
    ) {
      const dr = ctx.data.value as Record<string, unknown>
      const raw = typeof updates.text === 'string' ? updates.text.trim() : ''
      dr.focus_question = isNovakFocusNode ? stripConceptMapFocusQuestionPrefix(raw) : raw
    }

    // Sync dimension-label text to data.dimension for brace_map, tree_map, bridge_map
    if (
      nodeId === 'dimension-label' &&
      (ctx.type.value === 'brace_map' ||
        ctx.type.value === 'tree_map' ||
        ctx.type.value === 'bridge_map') &&
      'text' in updates
    ) {
      const d = ctx.data.value as Record<string, unknown>
      const text = updates.text ?? ''
      d.dimension = text
      if (ctx.type.value === 'bridge_map') {
        d.relating_factor = text
      }
    }

    if (
      !treeTopicLayoutBump &&
      ('text' in updates || 'textSecondary' in updates) &&
      isThinkingMapDiagramType(ctx.type.value)
    ) {
      delete ctx.nodeDimensions.value[nodeId]
      if (ctx.type.value === 'double_bubble_map' && !isLearningSheetBlankedNode(merged)) {
        ctx.data.value.nodes = resizeDoubleBubbleLabels(ctx.data.value.nodes)
      }
      if (ctx.type.value === 'flow_map' || ctx.type.value === 'tree_map') {
        ctx.layoutRecalcTrigger.value++
      }
    }

    applyThinkingMapTypographyRelayout(ctx, nodeId, oldNode, updates.style)

    if (updates.style?.nodeShape !== undefined && isThinkingMapDiagramType(ctx.type.value)) {
      const nextShape = updates.style.nodeShape
      const prevShape = oldNode.style?.nodeShape
      if (nextShape === 'underline' || prevShape === 'underline') {
        delete ctx.nodeDimensions.value[nodeId]
      }
      ctx.layoutRecalcTrigger.value++
      if (ctx.type.value === 'double_bubble_map') {
        ctx.viewBus.emit('diagram:double_bubble_relayout_requested', {})
      }
    }

    const mindMap = ctx.type.value === 'mindmap' || ctx.type.value === 'mind_map'
    const textChanged = updates.text !== undefined || 'textSecondary' in updates
    if (
      mindMap &&
      updates.style &&
      isSessionMindMapV2VisualDesignActive(ctx.mindMapCanvasMode.value) &&
      (updates.style.textAlign !== undefined ||
        updates.style.textDecoration !== undefined ||
        updates.style.fontSize !== undefined ||
        updates.style.fontWeight !== undefined ||
        updates.style.fontStyle !== undefined ||
        updates.style.fontFamily !== undefined ||
        updates.style.textColor !== undefined ||
        updates.style.nodeShape !== undefined)
    ) {
      // Shape or typography changes alter the measured box. Refresh estimates so the
      // layout pass uses the new size before ResizeObserver reports DOM dimensions.
      const typographyChanged =
        updates.style.fontSize !== undefined ||
        updates.style.fontWeight !== undefined ||
        updates.style.fontFamily !== undefined
      const shapeChanged = updates.style.nodeShape !== undefined

      delete ctx.nodeDimensions.value[nodeId]
      delete ctx.mindMapNodeWidths.value[nodeId]
      delete ctx.mindMapNodeHeights.value[nodeId]
      if (nodeId === 'topic') {
        ctx.mindMapTopicActualWidth.value = null
      }
      if (shapeChanged) {
        // Mirror 导图样式 switch: shape regime change must full-restack with
        // adaptive gaps (do not keep sticky L1 Enter preserve).
        ctx.mindMapPreserveIncomingY.value = false
        ctx.mindMapPreserveIncomingYNodeId.value = null
      }
      if (textChanged || typographyChanged || shapeChanged) {
        applyMindMapTextEditBox(ctx, nodeId, nodeIndex)
      } else {
        ctx.scheduleMindMapRecalc()
      }
    } else if (mindMap && textChanged) {
      applyMindMapTextEditBox(ctx, nodeId, nodeIndex)
    }

    emitCtxEvent(ctx, 'diagram:node_updated', { nodeId, updates })
    return true
  }

  function emptyNode(nodeId: string): boolean {
    if (!ctx.data.value?.nodes) return false

    const nodeIndex = ctx.data.value.nodes.findIndex((n) => n.id === nodeId)
    if (nodeIndex === -1) return false

    ctx.data.value.nodes[nodeIndex] = {
      ...ctx.data.value.nodes[nodeIndex],
      text: '',
    }

    if (ctx.type.value === 'concept_map' && nodeId === 'topic') {
      ;(ctx.data.value as Record<string, unknown>).focus_question = ''
    }

    if (isThinkingMapDiagramType(ctx.type.value)) {
      delete ctx.nodeDimensions.value[nodeId]
    }

    if (ctx.type.value === 'mindmap' || ctx.type.value === 'mind_map') {
      applyMindMapTextEditBox(ctx, nodeId, nodeIndex)
    }

    emitCtxEvent(ctx, 'diagram:node_updated', { nodeId, updates: { text: '' } })
    return true
  }

  function repackMultiFlow(): void {
    const data = ctx.data.value
    if (!data) return
    const nodes = recalculateMultiFlowMapLayout(
      data.nodes,
      ctx.topicNodeWidth.value,
      ctx.nodeDimensions.value,
      thinkingMapImageNodeIds(data),
      readMindMapAdornments(data)
    )
    const connections: Connection[] = []
    nodes.filter(isMultiFlowCauseNode).forEach((node, index) => {
      connections.push({
        id: `edge-${node.id}-${MULTI_FLOW_EVENT_NODE_ID}`,
        source: node.id,
        target: MULTI_FLOW_EVENT_NODE_ID,
        sourceHandle: 'right',
        targetHandle: `left-${index}`,
        style: { strokeColor: getMindmapBranchColor(index).border },
      })
    })
    nodes.filter(isMultiFlowEffectNode).forEach((node, index) => {
      connections.push({
        id: `edge-${MULTI_FLOW_EVENT_NODE_ID}-${node.id}`,
        source: MULTI_FLOW_EVENT_NODE_ID,
        target: node.id,
        sourceHandle: `right-${index}`,
        targetHandle: 'left',
        style: { strokeColor: getMindmapBranchColor(index).border },
      })
    })
    data.nodes = nodes
    data.connections = connections
  }

  function addNode(node: DiagramNode): void {
    if (isDiagramPresentationReadOnly(ctx)) return
    if (ctx.collabSessionActive.value && node.id) {
      const suffix = safeRandomUUID().slice(0, 8)
      node.id = `${node.id}-c${suffix}`
    }
    if (!ctx.data.value) {
      ctx.data.value = { type: ctx.type.value || 'mindmap', nodes: [], connections: [] }
    }

    if (ctx.type.value === 'multi_flow_map') {
      const category = (node as unknown as { category?: string }).category
      const selected = ctx.data.value.nodes.find((n) => n.id === ctx.selectedNodes.value[0])
      const selectedRole = selected ? readMultiFlowRole(selected) : null
      const isCause = category === 'causes' || readMultiFlowRole(node) === 'cause'
      const isEffect = category === 'effects' || readMultiFlowRole(node) === 'effect'

      let targetCategory: 'causes' | 'effects' | null = null
      if (!category && selectedRole === 'cause') {
        targetCategory = 'causes'
      } else if (!category && selectedRole === 'effect') {
        targetCategory = 'effects'
      }

      if (!node.text) {
        const effectDefault =
          !(isCause || targetCategory === 'causes') && (isEffect || targetCategory === 'effects')
        Object.assign(
          node,
          insertLabelFields(
            diagramInsertLabel(
              ctx.data.value.languages,
              effectDefault ? 'diagram.flow.newEffect' : 'diagram.flow.newCause'
            )
          )
        )
      }

      const role = isCause || targetCategory === 'causes' ? 'cause' : 'effect'
      const claimed = new Set(ctx.data.value.nodes.map((n) => n.id).filter(Boolean))
      claimed.add(MULTI_FLOW_EVENT_NODE_ID)
      const nextId = takeMultiFlowMapStableId(claimed, node.id)
      const groupIndex = ctx.data.value.nodes.filter((n) =>
        role === 'cause' ? isMultiFlowCauseNode(n) : isMultiFlowEffectNode(n)
      ).length
      ctx.data.value.nodes.push({
        ...node,
        id: nextId,
        type: 'flow',
        data: stampMultiFlowData(role, groupIndex, {
          ...node.data,
          [MULTI_FLOW_UID_DATA_KEY]: nextId,
        }),
      })

      repackMultiFlow()
    } else if (ctx.type.value === 'circle_map' && isCircleMapContextNode(node)) {
      const claimed = new Set(ctx.data.value.nodes.map((n) => n.id).filter(Boolean))
      claimed.add(CIRCLE_TOPIC_NODE_ID)
      claimed.add(CIRCLE_BOUNDARY_NODE_ID)
      const nextId = takeCircleMapStableId(claimed, node.id)
      const groupIndex = ctx.data.value.nodes.filter((n) => isCircleMapContextNode(n)).length
      ctx.data.value.nodes.push({
        ...node,
        id: nextId,
        type: 'bubble',
        data: stampCircleContextData(groupIndex, {
          ...node.data,
          [CIRCLE_MAP_UID_DATA_KEY]: nextId,
        }),
      })
      ctx.data.value.nodes = recalculateCircleMapLayout(
        ctx.data.value.nodes,
        ctx.nodeDimensions.value,
        readMindMapAdornments(ctx.data.value)
      )
    } else if (ctx.type.value === 'bridge_map' && isBridgeMapPairNode(node)) {
      const claimed = new Set(ctx.data.value.nodes.map((n) => n.id).filter(Boolean))
      const nextId = takeBridgeMapStableId(claimed, node.id)
      const pairIndex = typeof node.data?.pairIndex === 'number' ? node.data.pairIndex : 0
      const side: BridgePairSide = node.data?.position === 'right' ? 'right' : 'left'
      ctx.data.value.nodes.push({
        ...node,
        id: nextId,
        data: {
          ...stampBridgePairData(pairIndex, side, node.data),
          [BRIDGE_MAP_UID_DATA_KEY]: nextId,
        },
      })
    } else if (ctx.type.value === 'bubble_map' && isBubbleMapAttributeNode(node)) {
      const claimed = new Set(ctx.data.value.nodes.map((n) => n.id).filter(Boolean))
      claimed.add(BUBBLE_TOPIC_NODE_ID)
      const nextId = takeBubbleMapStableId(claimed, node.id)
      const groupIndex = ctx.data.value.nodes.filter((n) => isBubbleMapAttributeNode(n)).length
      ctx.data.value.nodes.push({
        ...node,
        id: nextId,
        data: stampBubbleAttributeData(groupIndex, {
          ...node.data,
          [BUBBLE_MAP_UID_DATA_KEY]: nextId,
        }),
      })
      const recalculatedNodes = recalculateBubbleMapLayout(
        ctx.data.value.nodes,
        ctx.nodeDimensions.value,
        readMindMapAdornments(ctx.data.value)
      )
      const bubbleNodes = recalculatedNodes.filter((n) => isBubbleMapAttributeNode(n))
      ctx.data.value.nodes = recalculatedNodes
      ctx.data.value.connections = bubbleNodes.map((bubbleNode, i) => ({
        id: `edge-${BUBBLE_TOPIC_NODE_ID}-${bubbleNode.id}`,
        source: BUBBLE_TOPIC_NODE_ID,
        target: bubbleNode.id,
        style: { strokeColor: getMindmapBranchColor(i).border },
      }))
    } else if (ctx.type.value === 'concept_map') {
      const resolvedType =
        node.type === 'topic' || node.type === 'center' || node.type === 'linking_phrase'
          ? node.type
          : 'branch'
      const idPrefix = resolvedType === 'linking_phrase' ? 'linking' : 'concept'
      const themeConceptStyle = resolveConceptMapConceptStyle(ctx.data.value._mindmap_theme)
      const defaultConceptStyle =
        resolvedType === 'branch' ? { ...themeConceptStyle, ...(node.style ?? {}) } : node.style
      const conceptNode: DiagramNode = {
        ...node,
        id: node.id || `${idPrefix}-${Date.now()}-${ctx.data.value.nodes.length}`,
        type: resolvedType,
        text: node.text || '',
        ...(defaultConceptStyle ? { style: defaultConceptStyle } : {}),
      }
      ctx.data.value.nodes.push(conceptNode)
      emitCtxEvent(ctx, 'diagram:node_added', { node: conceptNode })
      return
    } else {
      ctx.data.value.nodes.push(node)
    }

    emitCtxEvent(ctx, 'diagram:node_added', { node })
  }

  function removeNode(nodeId: string): boolean {
    if (isDiagramPresentationReadOnly(ctx)) return false
    if (!ctx.data.value?.nodes) return false

    if (collabForeignLockBlocksAnyId(ctx, [nodeId])) {
      emitCollabDeleteBlocked()
      return false
    }

    const index = ctx.data.value.nodes.findIndex((n) => n.id === nodeId)
    if (index === -1) return false

    const node = ctx.data.value.nodes[index]

    if (node.type === 'topic' || node.type === 'center') {
      console.warn('Main topic/center node cannot be deleted')
      return false
    }

    if (ctx.type.value === 'multi_flow_map') {
      ctx.data.value.nodes.splice(index, 1)
      repackMultiFlow()
      if (ctx.emitDiagramEvents && !ctx.isReadonly.value) {
        useConceptMapRelationshipStore().clearAll()
      }
    } else if (ctx.type.value === 'flow_map') {
      const idsToRemove = new Set<string>([nodeId])
      if (isFlowMapStepNode(node)) {
        ctx.data.value.nodes
          .filter((n) => isFlowMapSubstepNode(n) && flowMapChildBelongsToStep(n, node))
          .forEach((n) => {
            if (n.id) idsToRemove.add(n.id)
          })
      }
      ctx.data.value.nodes = ctx.data.value.nodes.filter((n) => !idsToRemove.has(n.id ?? ''))
      ctx.data.value.connections = (ctx.data.value.connections ?? []).filter(
        (c) => !idsToRemove.has(c.source) && !idsToRemove.has(c.target)
      )
      idsToRemove.forEach((id) => {
        ctx.clearCustomPosition(id)
        ctx.clearNodeStyle(id)
        ctx.removeFromSelection(id)
      })
      const spec = ctx.buildFlowMapSpecFromNodes()
      if (spec) {
        ctx.loadFromSpec(spec, 'flow_map', STRUCTURAL_SPEC_RELOAD)
      }
      emitCtxEvent(ctx, 'diagram:nodes_deleted', { nodeIds: [...idsToRemove] })
      return true
    } else if (ctx.type.value === 'bubble_map' && isBubbleMapAttributeNode(node)) {
      ctx.data.value.nodes.splice(index, 1)

      const bubbleNodes = ctx.data.value.nodes.filter((n) => isBubbleMapAttributeNode(n))
      bubbleNodes.forEach((bubbleNode, i) => {
        bubbleNode.data = stampBubbleAttributeData(i, {
          ...bubbleNode.data,
          [BUBBLE_MAP_UID_DATA_KEY]: bubbleNode.id,
        })
      })
      ctx.data.value.connections = bubbleNodes.map((bubbleNode, i) => ({
        id: `edge-${BUBBLE_TOPIC_NODE_ID}-${bubbleNode.id}`,
        source: BUBBLE_TOPIC_NODE_ID,
        target: bubbleNode.id,
        style: { strokeColor: getMindmapBranchColor(i).border },
      }))
      if (ctx.emitDiagramEvents && !ctx.isReadonly.value) {
        useConceptMapRelationshipStore().clearAll()
      }
    } else {
      if (ctx.data.value.connections) {
        const removedConnIds = ctx.data.value.connections
          .filter((c) => c.source === nodeId || c.target === nodeId)
          .map((c) => c.id)
          .filter((id): id is string => !!id)
        ctx.data.value.connections = ctx.data.value.connections.filter(
          (c) => c.source !== nodeId && c.target !== nodeId
        )
        if (ctx.emitDiagramEvents && !ctx.isReadonly.value) {
          const relStore = useConceptMapRelationshipStore()
          removedConnIds.forEach((id) => relStore.clearConnection(id))
        }
      }
      ctx.data.value.nodes.splice(index, 1)
    }

    ctx.clearCustomPosition(nodeId)
    ctx.clearNodeStyle(nodeId)
    ctx.removeFromSelection(nodeId)

    commitDeleteLayout(ctx, [nodeId])

    emitCtxEvent(ctx, 'diagram:nodes_deleted', { nodeIds: [nodeId] })
    return true
  }

  return {
    addNode,
    updateNode,
    emptyNode,
    removeNode,
  }
}
