/**
 * Read Novak persist concept maps: focus banner, concept nodes, linking phrases.
 */
import type { Connection, DiagramNode } from '@/types'

type PersistNode = {
  id?: unknown
  type?: unknown
  text?: unknown
  label?: unknown
  data?: unknown
}

function asRecord(value: unknown): Record<string, unknown> | null {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return null
  return value as Record<string, unknown>
}

function nodeText(node: PersistNode): string {
  const text = typeof node.text === 'string' ? node.text.trim() : ''
  if (text) return text
  return typeof node.label === 'string' ? node.label.trim() : ''
}

export function isConceptMapLinkingPhrase(node: PersistNode | DiagramNode): boolean {
  if (node.type === 'linking_phrase') return true
  const data = asRecord(node.data)
  return data?.novakRole === 'linking_phrase'
}

export function isConceptMapFocusNode(node: PersistNode | DiagramNode): boolean {
  if (node.id === 'focus-question' || node.id === 'topic' || node.type === 'topic') return true
  const data = asRecord(node.data)
  return data?.novakRole === 'focus_question'
}

export function isConceptMapPersistSpec(spec: Record<string, unknown>): boolean {
  return Array.isArray(spec.nodes) && spec.nodes.length > 0
}

export function conceptMapConceptLabels(spec: Record<string, unknown>): string[] {
  if (!isConceptMapPersistSpec(spec)) {
    const concepts = spec.concepts
    if (!Array.isArray(concepts)) return []
    return concepts
      .map((item) => {
        if (typeof item === 'string') return item.trim()
        const record = asRecord(item)
        const text = record?.text ?? record?.label
        return typeof text === 'string' ? text.trim() : ''
      })
      .filter((text) => text.length > 0)
  }
  const labels: string[] = []
  for (const raw of spec.nodes as unknown[]) {
    const node = asRecord(raw)
    if (!node) continue
    if (isConceptMapFocusNode(node) || isConceptMapLinkingPhrase(node)) continue
    const text = nodeText(node)
    if (text) labels.push(text)
  }
  return labels
}

export type ConceptMapRelationshipRow = {
  from: string
  to: string
  label: string
  from_id: string
  to_id: string
  phrase_id: string
}

export function conceptMapRelationshipRows(
  spec: Record<string, unknown>
): ConceptMapRelationshipRow[] {
  if (!isConceptMapPersistSpec(spec)) {
    const raw = spec.relationships
    if (!Array.isArray(raw)) return []
    return raw
      .map((item) => {
        const record = asRecord(item)
        if (!record) return null
        const from = typeof record.from === 'string' ? record.from.trim() : ''
        const to = typeof record.to === 'string' ? record.to.trim() : ''
        if (!from || !to) return null
        const label = typeof record.label === 'string' ? record.label.trim() : ''
        return { from, to, label, from_id: '', to_id: '', phrase_id: '' }
      })
      .filter((row): row is ConceptMapRelationshipRow => row !== null)
  }

  const nodes = (spec.nodes as unknown[])
    .map((raw) => asRecord(raw))
    .filter((node): node is Record<string, unknown> => node !== null)
  const byId = new Map<string, Record<string, unknown>>()
  for (const node of nodes) {
    if (typeof node.id === 'string' && node.id) byId.set(node.id, node)
  }
  const neighbors = new Map<string, string[]>()
  const connections = Array.isArray(spec.connections) ? spec.connections : []
  for (const raw of connections) {
    const edge = asRecord(raw)
    if (!edge) continue
    const source = typeof edge.source === 'string' ? edge.source : ''
    const target = typeof edge.target === 'string' ? edge.target : ''
    if (!source || !target) continue
    neighbors.set(source, [...(neighbors.get(source) ?? []), target])
    neighbors.set(target, [...(neighbors.get(target) ?? []), source])
  }

  const rows: ConceptMapRelationshipRow[] = []
  for (const node of nodes) {
    if (!isConceptMapLinkingPhrase(node) || typeof node.id !== 'string') continue
    const conceptIds = (neighbors.get(node.id) ?? []).filter((other) => {
      const neighbor = byId.get(other)
      return neighbor != null && !isConceptMapLinkingPhrase(neighbor)
    })
    if (conceptIds.length < 2) continue
    const fromNode = byId.get(conceptIds[0])
    const toNode = byId.get(conceptIds[1])
    if (!fromNode || !toNode) continue
    rows.push({
      from: nodeText(fromNode),
      to: nodeText(toNode),
      label: nodeText(node),
      from_id: conceptIds[0],
      to_id: conceptIds[1],
      phrase_id: node.id,
    })
  }
  return rows
}

export function conceptMapRelationshipsFromSpec(
  spec: Record<string, unknown>
): Array<{ from: string; to: string; label: string }> {
  return conceptMapRelationshipRows(spec).map(({ from, to, label }) => ({ from, to, label }))
}

export function conceptMapRelationshipsFromCanvas(
  nodes: DiagramNode[],
  connections: Connection[]
): ConceptMapRelationshipRow[] {
  return conceptMapRelationshipRows({ nodes, connections })
}

export function conceptMapPairAlreadyLinked(
  nodes: DiagramNode[],
  connections: Connection[],
  sourceId: string,
  targetId: string
): boolean {
  if (connections.some((conn) => conn.source === sourceId && conn.target === targetId)) {
    return true
  }
  if (connections.some((conn) => conn.source === targetId && conn.target === sourceId)) {
    return true
  }
  return conceptMapRelationshipRows({ nodes, connections }).some(
    (row) =>
      (row.from_id === sourceId && row.to_id === targetId) ||
      (row.from_id === targetId && row.to_id === sourceId)
  )
}
