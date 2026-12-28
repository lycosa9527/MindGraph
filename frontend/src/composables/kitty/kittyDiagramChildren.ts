/**
 * Pure Kitty diagram child indexing — shared by voice context, click wheel, and canvas actions.
 */
import { resolveVoiceNodeId } from '@/composables/editor/diagramVoiceMutations'
import { sortMindMapChildIds, sortMindMapTopicChildIds } from '@/config/mindMapGeometry'
import type { Connection, DiagramNode, DiagramType } from '@/types'
import { isBraceMapPartNode } from '@/utils/braceMapIdentity'
import { isBridgeMapPairNode, readBridgePairSide } from '@/utils/bridgeMapIdentity'
import { isBubbleMapAttributeNode } from '@/utils/bubbleMapIdentity'
import { isCircleMapContextNode } from '@/utils/circleMapIdentity'
import { readDoubleBubbleRole } from '@/utils/doubleBubbleMapIdentity'
import { isMindMapBranchId, isMindMapBranchNode } from '@/utils/mindMapLocation'
import { isMultiFlowCauseNode, isMultiFlowEffectNode } from '@/utils/multiFlowMapIdentity'
import { isConceptMapFocusNode, isConceptMapLinkingPhrase } from '@/utils/conceptMapPersist'
import { isTreeMapCategoryNode, isTreeMapLeafNode } from '@/utils/treeMapIdentity'

export type KittyVoiceContextNode = {
  id: string
  text?: string
  type?: string
  data?: Record<string, unknown>
  childIds?: string[]
}

export type KittyClickWheelNode = {
  id: string
  index: number
  text: string
}

type ConnectionLike = Pick<Connection, 'source' | 'target'>

export function kittyNodeDisplayText(node: KittyVoiceContextNode): string {
  const raw = (node.text ?? '').trim()
  if (raw.length > 0) {
    return raw
  }
  const label = node.data?.label
  if (typeof label === 'string' && label.trim().length > 0) {
    return label.trim()
  }
  const alt = node.data?.text
  if (typeof alt === 'string') {
    return alt.trim()
  }
  return ''
}

/** Node list for backend indexing — excludes center/topic nodes. */
export function buildKittyChildren(
  dt: DiagramType,
  nodes: KittyVoiceContextNode[]
): Array<{ id: string; index: number; text: string }> {
  const toChild = (n: KittyVoiceContextNode, index: number) => ({
    id: n.id,
    index,
    text: kittyNodeDisplayText(n),
  })

  switch (dt) {
    case 'circle_map':
      return nodes.filter((n) => isCircleMapContextNode(n)).map(toChild)
    case 'bubble_map':
      return nodes.filter((n) => isBubbleMapAttributeNode(n)).map(toChild)
    case 'flow_map':
      return nodes.filter((n) => n.type === 'flow').map(toChild)
    case 'multi_flow_map':
      return nodes.filter((n) => isMultiFlowCauseNode(n) || isMultiFlowEffectNode(n)).map(toChild)
    case 'double_bubble_map':
      return nodes.filter((n) => readDoubleBubbleRole(n) != null).map(toChild)
    case 'brace_map':
      return nodes.filter((n) => isBraceMapPartNode(n)).map(toChild)
    case 'bridge_map':
      return nodes
        .filter((n) => isBridgeMapPairNode(n) && readBridgePairSide(n) === 'left')
        .map(toChild)
    case 'tree_map':
      return nodes.filter((n) => isTreeMapCategoryNode(n) || isTreeMapLeafNode(n)).map(toChild)
    case 'concept_map':
      return nodes
        .filter((n) => !isConceptMapFocusNode(n) && !isConceptMapLinkingPhrase(n))
        .map(toChild)
    case 'mindmap':
    case 'mind_map':
      return nodes.filter((n) => isMindMapBranchNode(n)).map(toChild)
    default:
      return nodes
        .filter(
          (n) =>
            n.type !== 'topic' &&
            n.type !== 'center' &&
            n.type !== 'whole' &&
            ![
              'root',
              'topic',
              'center',
              'flow-topic',
              'event',
              'left-topic',
              'right-topic',
            ].includes(n.id)
        )
        .map(toChild)
  }
}

function directChildIds(
  parentId: string,
  connections: ConnectionLike[],
  nodes: KittyVoiceContextNode[]
): string[] {
  const fromConn = connections.filter((c) => c.source === parentId).map((c) => c.target)
  if (fromConn.length > 0) {
    return fromConn
  }
  const node = nodes.find((n) => n.id === parentId)
  return node?.childIds ?? []
}

function wheelRootId(
  dt: DiagramType,
  nodes: KittyVoiceContextNode[],
  connections: ConnectionLike[]
): string | null {
  const kind = dt === 'mind_map' ? 'mindmap' : dt
  if (kind === 'mindmap') {
    return (
      nodes.find((n) => n.id === 'topic')?.id ?? nodes.find((n) => n.type === 'topic')?.id ?? null
    )
  }
  if (kind === 'tree_map') {
    return (
      nodes.find((n) => n.id === 'tree-topic')?.id ??
      nodes.find((n) => n.type === 'topic')?.id ??
      null
    )
  }
  if (kind === 'brace_map') {
    const targets = new Set(connections.map((c) => c.target))
    return (
      nodes.find((n) => n.type === 'topic')?.id ??
      nodes.find((n) => n.id === 'brace-whole')?.id ??
      nodes.find((n) => !targets.has(n.id))?.id ??
      null
    )
  }
  return null
}

function sortWheelSiblings(dt: DiagramType, parentId: string, childIds: string[]): string[] {
  const kind = dt === 'mind_map' ? 'mindmap' : dt
  if (kind === 'mindmap') {
    if (parentId === 'topic') {
      return sortMindMapTopicChildIds(childIds)
    }
    return sortMindMapChildIds(childIds)
  }
  return childIds
}

function isWheelVisitableNode(
  dt: DiagramType,
  nodeId: string,
  rootId: string,
  nodes: KittyVoiceContextNode[]
): boolean {
  if (nodeId === rootId || nodeId === 'dimension-label') {
    return false
  }
  const kind = dt === 'mind_map' ? 'mindmap' : dt
  if (kind === 'mindmap') {
    return isMindMapBranchId(nodeId, nodes)
  }
  if (kind === 'tree_map') {
    const node = nodes.find((n) => n.id === nodeId)
    return Boolean(node && (isTreeMapCategoryNode(node) || isTreeMapLeafNode(node)))
  }
  if (kind === 'brace_map') {
    return true
  }
  return false
}

/**
 * Click-wheel order: pre-order DFS — branch 1, its descendants, branch 2, …
 * Falls back to flat `buildKittyChildren` when the diagram has no hierarchy edges.
 */
export function buildKittyClickWheelNodes(
  dt: DiagramType,
  nodes: KittyVoiceContextNode[],
  connections: ConnectionLike[] = []
): KittyClickWheelNode[] {
  const rootId = wheelRootId(dt, nodes, connections)
  const hasHierarchy =
    rootId != null && (connections.length > 0 || nodes.some((n) => (n.childIds?.length ?? 0) > 0))

  if (!hasHierarchy || rootId == null) {
    return buildKittyChildren(dt, nodes)
  }

  const nodeById = new Map(nodes.map((n) => [n.id, n]))
  const ordered: KittyClickWheelNode[] = []
  const visited = new Set<string>()

  const walk = (parentId: string): void => {
    const siblings = sortWheelSiblings(dt, parentId, directChildIds(parentId, connections, nodes))
    for (const id of siblings) {
      if (visited.has(id) || !isWheelVisitableNode(dt, id, rootId, nodes)) {
        continue
      }
      const node = nodeById.get(id)
      if (!node) {
        continue
      }
      visited.add(id)
      ordered.push({
        id: node.id,
        index: ordered.length,
        text: kittyNodeDisplayText(node),
      })
      walk(id)
    }
  }

  walk(rootId)

  if (ordered.length === 0) {
    return buildKittyChildren(dt, nodes)
  }
  return ordered
}

/** Resolve Kitty child node id from voice params (matches backend `children[]` indexing). */
export function resolveKittyChildNodeId(
  diagramType: DiagramType | null | undefined,
  nodes: KittyVoiceContextNode[],
  options: { nodeId?: string; nodeIndex?: number }
): string | undefined {
  if (typeof options.nodeId === 'string' && options.nodeId.length > 0) {
    return options.nodeId
  }
  if (options.nodeIndex === undefined) {
    return undefined
  }
  const dt = (diagramType ?? 'circle_map') as DiagramType
  const children = buildKittyChildren(dt, nodes)
  return children[options.nodeIndex]?.id
}

function normalizedDiagramKind(dt: DiagramType | null | undefined): string {
  if (!dt) {
    return 'circle_map'
  }
  return dt === 'mind_map' ? 'mindmap' : dt
}

/** Resolve selection ids from voice index, underscore ids, or Vue Flow ids. */
export function resolveKittySelectionNodeId(
  diagramType: DiagramType | null | undefined,
  nodes: KittyVoiceContextNode[],
  options: { nodeId?: string; nodeIndex?: number }
): string | undefined {
  const rawId = options.nodeId
  if (typeof rawId === 'string' && rawId.length > 0) {
    const kind = normalizedDiagramKind(diagramType)
    const resolved = resolveVoiceNodeId(kind, rawId, nodes as DiagramNode[])
    if (resolved) {
      return resolved
    }
    if (nodes.some((node) => node.id === rawId)) {
      return rawId
    }
  }
  return resolveKittyChildNodeId(diagramType, nodes, options)
}
