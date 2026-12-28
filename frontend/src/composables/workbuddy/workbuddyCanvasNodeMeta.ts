/**
 * Diagram-specific node roles for WorkBuddy snapshots and targeting.
 */
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import { isBraceMapSubpartNode } from '@/stores/diagram/braceMapParentResolve'
import type { Connection, DiagramNode } from '@/types'
import {
  BRACE_DIMENSION_LABEL_ID,
  BRACE_WHOLE_NODE_ID,
  isBraceMapWholeNode,
  readBraceGroupIndex,
} from '@/utils/braceMapIdentity'
import {
  BRIDGE_DIMENSION_LABEL_ID,
  isBridgeMapPairNode,
  readBridgePairIndex,
  readBridgePairSide,
} from '@/utils/bridgeMapIdentity'
import {
  BUBBLE_TOPIC_NODE_ID,
  isBubbleMapAttributeNode,
  isBubbleMapTopicId,
  readBubbleGroupIndex,
} from '@/utils/bubbleMapIdentity'
import {
  CIRCLE_BOUNDARY_NODE_ID,
  CIRCLE_TOPIC_NODE_ID,
  isCircleMapContextNode,
  readCircleContextIndex,
} from '@/utils/circleMapIdentity'
import {
  DOUBLE_BUBBLE_LEFT_TOPIC_ID,
  DOUBLE_BUBBLE_RIGHT_TOPIC_ID,
  readDoubleBubbleIndex,
  readDoubleBubbleRole,
} from '@/utils/doubleBubbleMapIdentity'
import {
  FLOW_TOPIC_NODE_ID,
  isFlowMapStepNode,
  isFlowMapSubstepNode,
  isFlowMapTopicId,
  readFlowParentStepId,
  readFlowStepIndex,
  readFlowSubstepIndex,
} from '@/utils/flowMapIdentity'
import {
  MINDMAP_TOPIC_ID,
  isMindMapTopicId,
  mindMapNodeDepthFromConnections,
  mindMapTreeParentId,
  readMindMapSide,
} from '@/utils/mindMapLocation'
import {
  MULTI_FLOW_EVENT_NODE_ID,
  isMultiFlowEventId,
  readMultiFlowIndex,
  readMultiFlowRole,
} from '@/utils/multiFlowMapIdentity'
import {
  TREE_DIMENSION_LABEL_ID,
  TREE_TOPIC_NODE_ID,
  isTreeMapCategoryNode,
  isTreeMapLeafNode,
  readTreeCategoryIndex,
  readTreeLeafIndex,
  readTreeParentCategoryId,
} from '@/utils/treeMapIdentity'

export type WorkbuddyNodeRole =
  | 'topic'
  | 'left_topic'
  | 'right_topic'
  | 'similarity'
  | 'left_difference'
  | 'right_difference'
  | 'attribute'
  | 'context'
  | 'boundary'
  | 'category'
  | 'leaf'
  | 'whole'
  | 'part'
  | 'subpart'
  | 'step'
  | 'substep'
  | 'event'
  | 'cause'
  | 'effect'
  | 'pair_left'
  | 'pair_right'
  | 'dimension'
  | 'branch'
  | 'child'
  | 'concept'
  | 'linking_phrase'
  | 'summary'
  | 'node'

export type WorkbuddyNodeView = {
  id: string
  text: string
  type?: string
  role: WorkbuddyNodeRole
  index?: number
  parent_id?: string
  depth?: number
  side?: 'left' | 'right'
  text_secondary?: string
}

function nodeText(node: { text?: string; label?: string; data?: { label?: string } }): string {
  const raw = node.text || node.label || node.data?.label || ''
  return String(raw).trim()
}

function parentFromConnections(
  nodeId: string,
  connections: readonly Connection[]
): string | undefined {
  const parent = connections.find((edge) => edge.target === nodeId)?.source
  return parent || undefined
}

function withIndex(view: WorkbuddyNodeView, index: number): WorkbuddyNodeView {
  if (index >= 0) view.index = index
  return view
}

function describeDoubleBubble(node: DiagramNode): WorkbuddyNodeView {
  const base: WorkbuddyNodeView = {
    id: node.id,
    text: nodeText(node),
    type: node.type,
    role: 'node',
  }
  if (node.id === DOUBLE_BUBBLE_LEFT_TOPIC_ID) return { ...base, role: 'left_topic', side: 'left' }
  if (node.id === DOUBLE_BUBBLE_RIGHT_TOPIC_ID)
    return { ...base, role: 'right_topic', side: 'right' }
  const role = readDoubleBubbleRole(node)
  if (role === 'similarity')
    return withIndex({ ...base, role: 'similarity' }, readDoubleBubbleIndex(node))
  if (role === 'leftDiff') {
    return withIndex(
      { ...base, role: 'left_difference', side: 'left' },
      readDoubleBubbleIndex(node)
    )
  }
  if (role === 'rightDiff') {
    return withIndex(
      { ...base, role: 'right_difference', side: 'right' },
      readDoubleBubbleIndex(node)
    )
  }
  return base
}

function describeTree(node: DiagramNode): WorkbuddyNodeView {
  const base: WorkbuddyNodeView = {
    id: node.id,
    text: nodeText(node),
    type: node.type,
    role: 'node',
  }
  if (node.id === TREE_TOPIC_NODE_ID) return { ...base, role: 'topic' }
  if (node.id === TREE_DIMENSION_LABEL_ID) return { ...base, role: 'dimension' }
  if (isTreeMapCategoryNode(node)) {
    return withIndex({ ...base, role: 'category' }, readTreeCategoryIndex(node))
  }
  if (isTreeMapLeafNode(node)) {
    const parent = readTreeParentCategoryId(node)
    return withIndex(
      { ...base, role: 'leaf', ...(parent ? { parent_id: parent } : {}) },
      readTreeLeafIndex(node)
    )
  }
  return base
}

function describeBrace(node: DiagramNode, connections: readonly Connection[]): WorkbuddyNodeView {
  const base: WorkbuddyNodeView = {
    id: node.id,
    text: nodeText(node),
    type: node.type,
    role: 'node',
  }
  if (node.id === BRACE_WHOLE_NODE_ID || isBraceMapWholeNode(node))
    return { ...base, role: 'whole' }
  if (node.id === BRACE_DIMENSION_LABEL_ID) return { ...base, role: 'dimension' }
  const parent = parentFromConnections(node.id, connections)
  if (isBraceMapSubpartNode(node.id, [...connections], BRACE_WHOLE_NODE_ID)) {
    return withIndex(
      { ...base, role: 'subpart', ...(parent ? { parent_id: parent } : {}) },
      readBraceGroupIndex(node)
    )
  }
  return withIndex(
    { ...base, role: 'part', ...(parent ? { parent_id: parent } : {}) },
    readBraceGroupIndex(node)
  )
}

function describeFlow(node: DiagramNode): WorkbuddyNodeView {
  const base: WorkbuddyNodeView = {
    id: node.id,
    text: nodeText(node),
    type: node.type,
    role: 'node',
  }
  if (isFlowMapTopicId(node.id) || node.id === FLOW_TOPIC_NODE_ID) return { ...base, role: 'topic' }
  if (isFlowMapSubstepNode(node)) {
    const parent = readFlowParentStepId(node)
    return withIndex(
      { ...base, role: 'substep', ...(parent ? { parent_id: parent } : {}) },
      readFlowSubstepIndex(node)
    )
  }
  if (isFlowMapStepNode(node)) {
    return withIndex({ ...base, role: 'step' }, readFlowStepIndex(node))
  }
  return base
}

function describeMultiFlow(node: DiagramNode): WorkbuddyNodeView {
  const base: WorkbuddyNodeView = {
    id: node.id,
    text: nodeText(node),
    type: node.type,
    role: 'node',
  }
  if (isMultiFlowEventId(node.id) || node.id === MULTI_FLOW_EVENT_NODE_ID) {
    return { ...base, role: 'event' }
  }
  const role = readMultiFlowRole(node)
  if (role === 'cause') return withIndex({ ...base, role: 'cause' }, readMultiFlowIndex(node))
  if (role === 'effect') return withIndex({ ...base, role: 'effect' }, readMultiFlowIndex(node))
  return base
}

function describeBridge(node: DiagramNode): WorkbuddyNodeView {
  const base: WorkbuddyNodeView = {
    id: node.id,
    text: nodeText(node),
    type: node.type,
    role: 'node',
  }
  if (node.id === BRIDGE_DIMENSION_LABEL_ID) return { ...base, role: 'dimension' }
  if (!isBridgeMapPairNode(node)) return base
  const side = readBridgePairSide(node)
  const role = side === 'right' ? 'pair_right' : 'pair_left'
  return withIndex({ ...base, role, ...(side ? { side } : {}) }, readBridgePairIndex(node))
}

function describeCircle(node: DiagramNode): WorkbuddyNodeView {
  const base: WorkbuddyNodeView = {
    id: node.id,
    text: nodeText(node),
    type: node.type,
    role: 'node',
  }
  if (node.id === CIRCLE_TOPIC_NODE_ID) return { ...base, role: 'topic' }
  if (node.id === CIRCLE_BOUNDARY_NODE_ID) return { ...base, role: 'boundary' }
  if (isCircleMapContextNode(node)) {
    return withIndex({ ...base, role: 'context' }, readCircleContextIndex(node))
  }
  return base
}

function describeBubble(node: DiagramNode): WorkbuddyNodeView {
  const base: WorkbuddyNodeView = {
    id: node.id,
    text: nodeText(node),
    type: node.type,
    role: 'node',
  }
  if (isBubbleMapTopicId(node.id) || node.id === BUBBLE_TOPIC_NODE_ID)
    return { ...base, role: 'topic' }
  if (isBubbleMapAttributeNode(node)) {
    return withIndex({ ...base, role: 'attribute' }, readBubbleGroupIndex(node))
  }
  return base
}

function describeMindOrConcept(
  node: DiagramNode,
  connections: readonly Connection[],
  diagramType: string | null | undefined
): WorkbuddyNodeView {
  const base: WorkbuddyNodeView = {
    id: node.id,
    text: nodeText(node),
    type: node.type,
    role: 'node',
  }
  if (node.type === 'summary' || node.id.startsWith('smry:')) return { ...base, role: 'summary' }
  if (node.type === 'label') return { ...base, role: 'dimension' }
  if (
    node.type === 'topic' ||
    node.type === 'center' ||
    isMindMapTopicId(node.id) ||
    node.id === 'topic' ||
    node.id === 'root'
  ) {
    return { ...base, role: 'topic' }
  }
  if (diagramType === 'concept_map') {
    if (
      node.type === 'linking_phrase' ||
      (node.data as { novakRole?: string } | undefined)?.novakRole === 'linking_phrase'
    ) {
      return { ...base, role: 'linking_phrase' }
    }
    return { ...base, role: 'concept' }
  }
  const parent = mindMapTreeParentId(connections, node.id) ?? undefined
  const depth = mindMapNodeDepthFromConnections(node.id, connections)
  const side = readMindMapSide(node.data)
  const role: WorkbuddyNodeRole =
    parent === MINDMAP_TOPIC_ID || depth === 1 ? 'branch' : parent ? 'child' : 'branch'
  return {
    ...base,
    role,
    ...(parent ? { parent_id: parent } : {}),
    ...(typeof depth === 'number' ? { depth } : {}),
    ...(side ? { side } : {}),
  }
}

function withSecondary(view: WorkbuddyNodeView, node: DiagramNode): WorkbuddyNodeView {
  const secondary = typeof node.textSecondary === 'string' ? node.textSecondary.trim() : ''
  if (secondary) view.text_secondary = secondary
  return view
}

export function describeWorkbuddyNode(
  node: DiagramNode,
  diagramType: string | null | undefined,
  connections: readonly Connection[]
): WorkbuddyNodeView {
  let view: WorkbuddyNodeView
  if (diagramType === 'double_bubble_map') view = describeDoubleBubble(node)
  else if (diagramType === 'tree_map') view = describeTree(node)
  else if (diagramType === 'brace_map') view = describeBrace(node, connections)
  else if (diagramType === 'flow_map') view = describeFlow(node)
  else if (diagramType === 'multi_flow_map') view = describeMultiFlow(node)
  else if (diagramType === 'bridge_map') view = describeBridge(node)
  else if (diagramType === 'circle_map') view = describeCircle(node)
  else if (diagramType === 'bubble_map') view = describeBubble(node)
  else view = describeMindOrConcept(node, connections, diagramType)
  return withSecondary(view, node)
}

export function listWorkbuddyNodeViews(): WorkbuddyNodeView[] {
  const store = useDiagramSession()
  const nodes = store.data?.nodes ?? []
  const connections = store.data?.connections ?? []
  return nodes
    .filter((node) => typeof node.id === 'string' && node.id.trim() !== '')
    .map((node) => describeWorkbuddyNode(node, store.type, connections))
}
