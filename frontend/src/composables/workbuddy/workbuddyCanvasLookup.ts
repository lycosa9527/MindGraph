/**
 * Resolve WorkBuddy spoken node targets against the live diagram session.
 */
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'

export type WorkbuddyNodeHit = {
  id: string
  text: string
}

function nodeText(node: { text?: string; label?: string; data?: { label?: string } }): string {
  const raw = node.text || node.label || node.data?.label || ''
  return String(raw).trim()
}

export function listWorkbuddyNodes(): WorkbuddyNodeHit[] {
  const store = useDiagramSession()
  const nodes = store.data?.nodes ?? []
  return nodes
    .filter((node) => typeof node.id === 'string' && node.id)
    .map((node) => ({ id: node.id, text: nodeText(node) }))
}

export function resolveWorkbuddyNode(params: Record<string, unknown>): WorkbuddyNodeHit | null {
  const nodes = listWorkbuddyNodes()
  const idRaw = params.node_id ?? params.nodeId
  if (typeof idRaw === 'string' && idRaw.trim()) {
    return nodes.find((node) => node.id === idRaw.trim()) ?? null
  }
  const nameRaw = params.node ?? params.target ?? params.name ?? params.text ?? params.node_label
  if (typeof nameRaw !== 'string' || !nameRaw.trim()) {
    const store = useDiagramSession()
    const selected = store.selectedNodes[0]
    if (!selected) return null
    return nodes.find((node) => node.id === selected) ?? { id: selected, text: '' }
  }
  const needle = nameRaw.trim().toLowerCase()
  const exact = nodes.filter((node) => node.text.toLowerCase() === needle)
  if (exact.length === 1) return exact[0]
  const partial = nodes.filter((node) => node.text.toLowerCase().includes(needle))
  if (partial.length === 1) return partial[0]
  return null
}

export function resolveWorkbuddyNodes(params: Record<string, unknown>): WorkbuddyNodeHit[] {
  const idsRaw = params.node_ids
  if (Array.isArray(idsRaw)) {
    const nodes = listWorkbuddyNodes()
    return idsRaw
      .filter((id): id is string => typeof id === 'string' && id.trim() !== '')
      .map((id) => nodes.find((node) => node.id === id.trim()))
      .filter((node): node is WorkbuddyNodeHit => node != null)
  }
  const one = resolveWorkbuddyNode(params)
  return one ? [one] : []
}
