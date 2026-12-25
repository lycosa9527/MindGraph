/**
 * Resolve WorkBuddy spoken node targets against the live diagram session.
 */
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import { resolveDoubleBubbleMapAliasId } from '@/utils/doubleBubbleMapIdentity'

import {
  type WorkbuddyNodeRole,
  type WorkbuddyNodeView,
  listWorkbuddyNodeViews,
} from './workbuddyCanvasNodeMeta'

export type WorkbuddyNodeHit = {
  id: string
  text: string
  role?: WorkbuddyNodeRole
}

const ROLE_ALIASES: Record<string, WorkbuddyNodeRole> = {
  topic: 'topic',
  left_topic: 'left_topic',
  right_topic: 'right_topic',
  similarity: 'similarity',
  similarities: 'similarity',
  相同点: 'similarity',
  left_difference: 'left_difference',
  left_diff: 'left_difference',
  leftdiff: 'left_difference',
  左不同点: 'left_difference',
  right_difference: 'right_difference',
  right_diff: 'right_difference',
  rightdiff: 'right_difference',
  右不同点: 'right_difference',
  attribute: 'attribute',
  context: 'context',
  category: 'category',
  leaf: 'leaf',
  whole: 'whole',
  part: 'part',
  subpart: 'subpart',
  step: 'step',
  substep: 'substep',
  event: 'event',
  cause: 'cause',
  causes: 'cause',
  effect: 'effect',
  effects: 'effect',
  pair_left: 'pair_left',
  pair_right: 'pair_right',
  branch: 'branch',
  concept: 'concept',
}

function nodeText(node: { text?: string; label?: string; data?: { label?: string } }): string {
  const raw = node.text || node.label || node.data?.label || ''
  return String(raw).trim()
}

function asHit(view: WorkbuddyNodeView): WorkbuddyNodeHit {
  return { id: view.id, text: view.text, role: view.role }
}

function wantedRole(params: Record<string, unknown>): WorkbuddyNodeRole | null {
  const raw = params.role ?? params.category ?? params.group
  if (typeof raw !== 'string' || !raw.trim()) return null
  return ROLE_ALIASES[raw.trim().toLowerCase()] ?? ROLE_ALIASES[raw.trim()] ?? null
}

function scopedViews(params: Record<string, unknown>): WorkbuddyNodeView[] {
  const views = listWorkbuddyNodeViews()
  const role = wantedRole(params)
  if (!role) return views
  return views.filter((view) => view.role === role)
}

export function listWorkbuddyNodes(): WorkbuddyNodeHit[] {
  return listWorkbuddyNodeViews().map(asHit)
}

function resolveAliasId(hint: string): string | null {
  const store = useDiagramSession()
  const nodes = store.data?.nodes ?? []
  if (store.type === 'double_bubble_map') {
    if (hint === 'left' || hint === 'left_topic' || hint === '左主题') return 'left-topic'
    if (hint === 'right' || hint === 'right_topic' || hint === '右主题') return 'right-topic'
    return resolveDoubleBubbleMapAliasId(hint, nodes)
  }
  return null
}

export function resolveWorkbuddyNode(params: Record<string, unknown>): WorkbuddyNodeHit | null {
  const views = scopedViews(params)
  const idRaw = params.node_id ?? params.nodeId
  if (typeof idRaw === 'string' && idRaw.trim()) {
    const hint = idRaw.trim()
    const alias = resolveAliasId(hint)
    const found =
      views.find((node) => node.id === hint) ??
      (alias ? views.find((node) => node.id === alias) : undefined) ??
      listWorkbuddyNodeViews().find((node) => node.id === hint || node.id === alias)
    return found ? asHit(found) : null
  }
  const nameRaw = params.node ?? params.parent ?? params.target ?? params.name ?? params.node_label
  if (typeof nameRaw !== 'string' || !nameRaw.trim()) {
    const store = useDiagramSession()
    const selected = store.selectedNodes[0]
    if (!selected) return null
    const selectedView = listWorkbuddyNodeViews().find((node) => node.id === selected)
    if (selectedView) return asHit(selectedView)
    const fallback = (store.data?.nodes ?? []).find((node) => node.id === selected)
    return fallback ? { id: selected, text: nodeText(fallback) } : { id: selected, text: '' }
  }
  const needle = nameRaw.trim()
  const alias = resolveAliasId(needle)
  if (alias) {
    const found = listWorkbuddyNodeViews().find((node) => node.id === alias)
    if (found) return asHit(found)
  }
  const roleHit = ROLE_ALIASES[needle.toLowerCase()] ?? ROLE_ALIASES[needle]
  if (roleHit) {
    const roleNodes = listWorkbuddyNodeViews().filter((node) => node.role === roleHit)
    if (roleNodes.length === 1) return asHit(roleNodes[0])
  }
  const lowered = needle.toLowerCase()
  const exact = views.filter((node) => node.text.toLowerCase() === lowered)
  if (exact.length === 1) return asHit(exact[0])
  const partial = views.filter((node) => node.text.toLowerCase().includes(lowered))
  if (partial.length === 1) return asHit(partial[0])
  return null
}

export function resolveWorkbuddyNodes(params: Record<string, unknown>): WorkbuddyNodeHit[] {
  const idsRaw = params.node_ids
  if (Array.isArray(idsRaw)) {
    const nodes = listWorkbuddyNodeViews()
    return idsRaw
      .filter((id): id is string => typeof id === 'string' && id.trim() !== '')
      .map((id) => nodes.find((node) => node.id === id.trim()))
      .filter((node): node is WorkbuddyNodeView => node != null)
      .map(asHit)
  }
  const one = resolveWorkbuddyNode(params)
  return one ? [one] : []
}
