/**
 * Relationship lines stored on an imported spec use path keys (`r/0`, `l/2`).
 * Layout assigns real node ids, so the lines are attached after the tree exists.
 */
import type { Connection, DiagramNode } from '@/types'
import { computeMindMapAssociationHandles } from '@/utils/mindMapAssociationLine'
import { MIND_MAP_ASSOCIATION_EDGE_TYPE, mindMapLocationPathKey } from '@/utils/mindMapLocation'

interface ImportedAssociation {
  sourcePath: string
  targetPath: string
  label?: string
}

function isAssociation(raw: unknown): raw is ImportedAssociation {
  if (!raw || typeof raw !== 'object') return false
  const record = raw as Record<string, unknown>
  return typeof record.sourcePath === 'string' && typeof record.targetPath === 'string'
}

function pathIndex(
  nodes: readonly DiagramNode[],
  connections: readonly Connection[]
): Map<string, string> {
  const index = new Map<string, string>()
  for (const node of nodes) {
    if (!node.id || node.type === 'summary') continue
    const path =
      node.id === 'topic' ? 'topic' : mindMapLocationPathKey(node.id, connections, { nodes })
    if (path) index.set(path, node.id)
  }
  return index
}

export function materializeImportedMindMapAssociations(
  data: { nodes: DiagramNode[]; connections: Connection[] },
  raw: unknown
): void {
  if (!Array.isArray(raw)) return
  const ids = pathIndex(data.nodes, data.connections)
  raw.filter(isAssociation).forEach((link, index) => {
    const sourceId = ids.get(link.sourcePath)
    const targetId = ids.get(link.targetPath)
    if (!sourceId || !targetId || sourceId === targetId) return
    const sourceNode = data.nodes.find((node) => node.id === sourceId)
    const targetNode = data.nodes.find((node) => node.id === targetId)
    if (!sourceNode || !targetNode) return
    const duplicate = data.connections.some(
      (connection) =>
        connection.edgeType === MIND_MAP_ASSOCIATION_EDGE_TYPE &&
        ((connection.source === sourceId && connection.target === targetId) ||
          (connection.source === targetId && connection.target === sourceId))
    )
    if (duplicate) return
    const handles = computeMindMapAssociationHandles(sourceNode, targetNode, {
      nodes: data.nodes,
      connections: data.connections,
    })
    const label = typeof link.label === 'string' ? link.label : ''
    data.connections.push({
      id: `assoc-import-${index + 1}`,
      source: sourceId,
      target: targetId,
      label,
      edgeType: MIND_MAP_ASSOCIATION_EDGE_TYPE,
      style: { strokeColor: '#64748b', strokeWidth: 2, strokeDasharray: '6 4' },
      ...handles,
    })
  })
}
