/**
 * Mind-map location derived from the tree — not from positional node ids.
 * `data.mindMapSide` / `data.mindMapDepth` are stamped at layout; positional
 * `branch-{l|r}-{depth}-{idx}` ids remain a fallback for unsaved specs.
 */
import type { Connection } from '@/types'

export const MINDMAP_SIDE_DATA_KEY = 'mindMapSide'
export const MINDMAP_DEPTH_DATA_KEY = 'mindMapDepth'
export const MINDMAP_TOPIC_ID = 'topic'

export const POSITIONAL_MINDMAP_BRANCH_ID_RE = /^branch-([lr])-(\d+)-(\d+)$/
/** Old voice/template invented ids (`branch_0`, `sub_0_1`) — not UUIDs. */
export const INVENTED_MINDMAP_PREFIX_ID_RE = /^(?:[A-Za-z][\w]*_\d+(?:_\d+)*|branch-\d+)$/

export type MindMapSide = 'left' | 'right'
export type MindMapSideChar = 'l' | 'r'

export type PositionalMindMapBranchId = {
  side: MindMapSideChar
  depth: number
  globalIndex: number
}

type NodeDataLike = Record<string, unknown> | null | undefined

type NodeLike = {
  id?: string
  type?: string
  data?: NodeDataLike
}

type ConnectionLike = Pick<Connection, 'source' | 'target' | 'sourceHandle'> & {
  edgeType?: string
}

export const MIND_MAP_ASSOCIATION_EDGE_TYPE = 'association'

export function isMindMapAssociationConnection(
  connection: { edgeType?: string } | null | undefined
): boolean {
  return connection?.edgeType === MIND_MAP_ASSOCIATION_EDGE_TYPE
}

function isSummaryScopedConnection(connection: ConnectionLike): boolean {
  return connection.source.startsWith('smry:') || connection.target.startsWith('smry:')
}

/** Tree parent→child only. Association overlays and 概要 links are not ranks. */
export function isMindMapTreeConnection(connection: ConnectionLike): boolean {
  return !isMindMapAssociationConnection(connection) && !isSummaryScopedConnection(connection)
}

/** Children grouped by parent in connection-list order (tree edges only). */
export function buildMindMapTreeChildrenMap(
  connections: readonly ConnectionLike[]
): Map<string, string[]> {
  return childrenFromParents(buildMindMapTreeParentMap(connections))
}

function childrenFromParents(parents: Map<string, string>): Map<string, string[]> {
  const map = new Map<string, string[]>()
  for (const [child, parent] of parents) {
    const kids = map.get(parent)
    if (kids) kids.push(child)
    else map.set(parent, [child])
  }
  return map
}

export function isPositionalMindMapBranchId(nodeId: string): boolean {
  return POSITIONAL_MINDMAP_BRANCH_ID_RE.test(nodeId)
}

/** True when ``nodeId`` is a leftover invented address, not a stable UUID. */
export function isLeftoverMindMapBranchId(nodeId: string): boolean {
  return isPositionalMindMapBranchId(nodeId) || INVENTED_MINDMAP_PREFIX_ID_RE.test(nodeId)
}

export function parsePositionalMindMapBranchId(nodeId: string): PositionalMindMapBranchId | null {
  const match = POSITIONAL_MINDMAP_BRANCH_ID_RE.exec(nodeId)
  if (!match) return null
  return {
    side: match[1] as MindMapSideChar,
    depth: Number.parseInt(match[2], 10),
    globalIndex: Number.parseInt(match[3], 10),
  }
}

export function mindMapSideFromChar(side: MindMapSideChar): MindMapSide {
  return side === 'l' ? 'left' : 'right'
}

export function mindMapSideToChar(side: MindMapSide): MindMapSideChar {
  return side === 'left' ? 'l' : 'r'
}

export function isMindMapTopicId(nodeId: string | undefined): boolean {
  return nodeId === MINDMAP_TOPIC_ID
}

export function isMindMapBranchNode(node: NodeLike | null | undefined): boolean {
  if (!node) return false
  if (node.id === MINDMAP_TOPIC_ID) return false
  if (node.type === 'branch') return true
  if (typeof node.id === 'string' && isPositionalMindMapBranchId(node.id)) return true
  return false
}

export function isMindMapBranchId(
  nodeId: string | undefined,
  nodes?: readonly NodeLike[] | null
): boolean {
  if (!nodeId || nodeId === MINDMAP_TOPIC_ID) return false
  if (isPositionalMindMapBranchId(nodeId)) return true
  if (!nodes) return false
  const node = nodes.find((item) => item.id === nodeId)
  return isMindMapBranchNode(node)
}

export function readMindMapSide(data: NodeDataLike): MindMapSide | null {
  const raw = data?.[MINDMAP_SIDE_DATA_KEY]
  if (raw === 'left' || raw === 'right') return raw
  return null
}

export function readMindMapDepth(data: NodeDataLike): number | null {
  const raw = data?.[MINDMAP_DEPTH_DATA_KEY]
  if (typeof raw !== 'number' || !Number.isInteger(raw) || raw < 1) return null
  return raw
}

function nodeDataFromUnknown(nodeOrData: NodeLike | NodeDataLike): NodeDataLike {
  if (!nodeOrData || typeof nodeOrData !== 'object') return undefined
  if ('data' in nodeOrData && (nodeOrData.data !== undefined || 'id' in nodeOrData)) {
    const nested = nodeOrData.data
    if (nested == null) return nested
    if (typeof nested === 'object') return nested as Record<string, unknown>
    return undefined
  }
  return nodeOrData as Record<string, unknown>
}

export function mindMapSideFromHandle(handle: string | undefined): MindMapSide | null {
  if (!handle) return null
  if (handle.startsWith('mindmap-left')) return 'left'
  if (handle.startsWith('mindmap-right')) return 'right'
  return null
}

/** Normal layouts emit each parent before its children. Keep that path a single pass. */
export function buildMindMapTreeParentMap(
  connections: readonly ConnectionLike[]
): Map<string, string> {
  const parentOf = new Map<string, string>()
  for (const connection of connections) {
    if (!isMindMapTreeConnection(connection)) continue
    const { source, target } = connection
    if (target === MINDMAP_TOPIC_ID || source === target) continue
    if (parentOf.has(target) || (source !== MINDMAP_TOPIC_ID && !parentOf.has(source))) {
      return resolveUnorderedParents(connections)
    }
    parentOf.set(target, source)
  }
  return parentOf
}

/** Walk from roots in sibling order. Backlinks and rootless cycles are not tree edges. */
function resolveUnorderedParents(connections: readonly ConnectionLike[]): Map<string, string> {
  const outgoing = new Map<string, string[]>()
  const targets = new Set<string>()
  for (const edge of connections) {
    if (!isMindMapTreeConnection(edge)) continue
    const { source, target } = edge
    if (target === MINDMAP_TOPIC_ID || source === target) continue
    targets.add(target)
    const kids = outgoing.get(source)
    if (kids) kids.push(target)
    else outgoing.set(source, [target])
  }
  const parents = new Map<string, string>()
  // Prefer the topic tree, but preserve independent subtrees during partial edits.
  const roots = new Set([MINDMAP_TOPIC_ID])
  for (const id of outgoing.keys()) if (!targets.has(id)) roots.add(id)
  for (const root of roots) {
    const queue = [root]
    for (let i = 0; i < queue.length; i++) {
      const parent = queue[i]
      for (const child of outgoing.get(parent) ?? []) {
        if (parents.has(child)) continue
        parents.set(child, parent)
        queue.push(child)
      }
    }
  }
  return parents
}

export function mindMapTreeParentId(
  connections: readonly ConnectionLike[],
  nodeId: string
): string | null {
  return buildMindMapTreeParentMap(connections).get(nodeId) ?? null
}

function l1AncestorId(nodeId: string, parentOf: Map<string, string>): string | null {
  let current: string | undefined = nodeId
  let lastBranch: string | null = null
  while (current && current !== MINDMAP_TOPIC_ID) {
    lastBranch = current
    current = parentOf.get(current)
  }
  return lastBranch
}

export function mindMapNodeDepthFromConnections(
  nodeId: string,
  connections: readonly ConnectionLike[]
): number | null {
  if (nodeId === MINDMAP_TOPIC_ID) return 0
  const parentOf = buildMindMapTreeParentMap(connections)
  let depth = 0
  let current: string | undefined = nodeId
  while (current && current !== MINDMAP_TOPIC_ID) {
    const parent = parentOf.get(current)
    if (!parent) return depth > 0 ? depth : null
    depth += 1
    current = parent
  }
  return depth > 0 ? depth : null
}

export function isMindMapL1(nodeId: string, connections: readonly ConnectionLike[]): boolean {
  if (nodeId === MINDMAP_TOPIC_ID) return false
  const parentOf = buildMindMapTreeParentMap(connections)
  return parentOf.get(nodeId) === MINDMAP_TOPIC_ID
}

export function mindMapNodeSide(
  nodeId: string,
  options?: {
    node?: NodeLike | null
    nodes?: readonly NodeLike[] | null
    connections?: readonly ConnectionLike[] | null
  }
): MindMapSide | null {
  const node = options?.node ?? options?.nodes?.find((item) => item.id === nodeId)
  const stamped = readMindMapSide(node?.data)
  if (stamped) return stamped

  const connections = options?.connections
  if (connections && connections.length > 0) {
    const parentOf = buildMindMapTreeParentMap(connections)
    const l1Id = l1AncestorId(nodeId, parentOf)
    if (l1Id) {
      const l1Node = options?.nodes?.find((item) => item.id === l1Id)
      const l1Stamped = readMindMapSide(l1Node?.data)
      if (l1Stamped) return l1Stamped
      const topicEdge = connections.find(
        (item) =>
          item.source === MINDMAP_TOPIC_ID &&
          item.target === l1Id &&
          !isMindMapAssociationConnection(item)
      )
      const fromHandle = mindMapSideFromHandle(topicEdge?.sourceHandle)
      if (fromHandle) return fromHandle
      const positionalL1 = parsePositionalMindMapBranchId(l1Id)
      if (positionalL1) return mindMapSideFromChar(positionalL1.side)
    }
  }

  const positional = parsePositionalMindMapBranchId(nodeId)
  if (positional) return mindMapSideFromChar(positional.side)
  return null
}

export function mindMapNodeDepth(
  nodeId: string,
  options?: {
    node?: NodeLike | null
    nodes?: readonly NodeLike[] | null
    connections?: readonly ConnectionLike[] | null
    nodeData?: NodeDataLike
  }
): number {
  const data = options?.nodeData ?? options?.node?.data
  const stamped = readMindMapDepth(data)
  if (stamped != null) return stamped

  if (options?.connections) {
    const walked = mindMapNodeDepthFromConnections(nodeId, options.connections)
    if (walked != null) return walked
  }

  const positional = parsePositionalMindMapBranchId(nodeId)
  return positional?.depth ?? 1
}

export function sortMindMapTopicChildIdsBySide(
  childIds: readonly string[],
  options?: {
    nodes?: readonly NodeLike[] | null
    connections?: readonly ConnectionLike[] | null
  }
): string[] {
  if (childIds.length <= 1) return [...childIds]
  const right: string[] = []
  const left: string[] = []
  const other: string[] = []
  for (const id of childIds) {
    const side = mindMapNodeSide(id, options)
    if (side === 'right') right.push(id)
    else if (side === 'left') left.push(id)
    else other.push(id)
  }
  if (right.length === 0 && left.length === 0) return [...childIds]
  return [...right, ...left, ...other]
}

export function mindMapLocationPathKey(
  nodeId: string,
  connections: readonly ConnectionLike[],
  options?: { nodes?: readonly NodeLike[] | null }
): string | null {
  if (nodeId === MINDMAP_TOPIC_ID) return MINDMAP_TOPIC_ID
  const side = mindMapNodeSide(nodeId, { connections, nodes: options?.nodes })
  if (!side) return null

  const parentOf = buildMindMapTreeParentMap(connections)
  const childMap = childrenFromParents(parentOf)

  const indices: number[] = []
  let current: string | undefined = nodeId
  while (current && current !== MINDMAP_TOPIC_ID) {
    const parent = parentOf.get(current)
    if (!parent) return null
    const siblings = childMap.get(parent) ?? []
    const idx = siblings.indexOf(current)
    if (idx < 0) return null
    indices.unshift(idx)
    current = parent
  }

  return `${mindMapSideToChar(side)}/${indices.join('/')}`
}

export function resolveMindMapSideFromIdOrData(
  nodeId: string | undefined,
  nodeOrData?: NodeLike | NodeDataLike
): MindMapSide | null {
  if (!nodeId) return null
  const node =
    nodeOrData && typeof nodeOrData === 'object' && 'id' in nodeOrData
      ? nodeOrData
      : { id: nodeId, data: nodeDataFromUnknown(nodeOrData) }
  return mindMapNodeSide(nodeId, { node })
}

export function mindMapBranchDataFields(side: MindMapSide, depth: number): Record<string, unknown> {
  return {
    [MINDMAP_SIDE_DATA_KEY]: side,
    [MINDMAP_DEPTH_DATA_KEY]: depth,
  }
}
