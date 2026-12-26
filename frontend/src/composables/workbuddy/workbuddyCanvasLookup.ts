/**
 * Resolve WorkBuddy spoken node targets against the live diagram session.
 */
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import { resolveMindMapAliasId } from '@/utils/mindMapIdentityMigrate'
import { resolveThinkingMapAliasId } from '@/utils/thinkingMapIdentity'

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

export type WorkbuddyLookup =
  | { status: 'hit'; hit: WorkbuddyNodeHit }
  | { status: 'miss' }
  | { status: 'ambiguous'; candidates: WorkbuddyNodeHit[] }

const ROLE_ALIASES: Record<string, WorkbuddyNodeRole> = {
  topic: 'topic',
  主题: 'topic',
  中心: 'topic',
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
  特征: 'attribute',
  context: 'context',
  联想: 'context',
  category: 'category',
  分类: 'category',
  leaf: 'leaf',
  whole: 'whole',
  整体: 'whole',
  part: 'part',
  部分: 'part',
  subpart: 'subpart',
  子部分: 'subpart',
  step: 'step',
  步骤: 'step',
  substep: 'substep',
  子步骤: 'substep',
  event: 'event',
  事件: 'event',
  cause: 'cause',
  causes: 'cause',
  原因: 'cause',
  effect: 'effect',
  effects: 'effect',
  结果: 'effect',
  pair_left: 'pair_left',
  pair_right: 'pair_right',
  branch: 'branch',
  child: 'child',
  concept: 'concept',
  summary: 'summary',
  概要: 'summary',
  dimension: 'dimension',
  boundary: 'boundary',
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

function reservedAliasId(hint: string): string | null {
  const store = useDiagramSession()
  const key = hint.trim().toLowerCase()
  const type = store.type
  if (type === 'double_bubble_map') {
    if (key === 'left' || key === 'left_topic' || hint === '左主题') return 'left-topic'
    if (key === 'right' || key === 'right_topic' || hint === '右主题') return 'right-topic'
  }
  if (type === 'brace_map' && (key === 'whole' || key === 'topic' || hint === '整体')) {
    return 'brace-whole'
  }
  if (type === 'tree_map' && (key === 'topic' || hint === '主题')) return 'tree-topic'
  if (type === 'flow_map' && (key === 'topic' || hint === '主题')) return 'flow-topic'
  if (type === 'multi_flow_map' && (key === 'event' || key === 'topic' || hint === '事件')) {
    return 'event'
  }
  if (
    (type === 'circle_map' ||
      type === 'bubble_map' ||
      type === 'mindmap' ||
      type === 'mind_map' ||
      type === 'concept_map') &&
    (key === 'topic' || hint === '主题')
  ) {
    return 'topic'
  }
  if (
    (type === 'tree_map' || type === 'brace_map' || type === 'bridge_map') &&
    (key === 'dimension' || hint === '维度')
  ) {
    return 'dimension-label'
  }
  if (type === 'circle_map' && (key === 'boundary' || hint === '边界')) return 'outer-boundary'
  return null
}

function resolveAliasId(hint: string): string | null {
  const store = useDiagramSession()
  const nodes = store.data?.nodes ?? []
  const reserved = reservedAliasId(hint)
  if (reserved) return reserved
  const thinking = resolveThinkingMapAliasId(store.type, hint, nodes)
  if (thinking) return thinking
  if (store.type === 'mindmap' || store.type === 'mind_map') {
    return resolveMindMapAliasId(hint, nodes)
  }
  return null
}

function findById(hint: string): WorkbuddyNodeView | undefined {
  const views = listWorkbuddyNodeViews()
  const direct = views.find((node) => node.id === hint)
  if (direct) return direct
  const alias = resolveAliasId(hint)
  if (!alias) return undefined
  return views.find((node) => node.id === alias)
}

function idHint(params: Record<string, unknown>): string {
  const keys = ['node_id', 'nodeId', 'parent_id', 'parentId', 'target_id', 'targetId']
  for (const key of keys) {
    const value = params[key]
    if (typeof value === 'string' && value.trim()) return value.trim()
  }
  return ''
}

function nameHint(params: Record<string, unknown>): string {
  const keys = ['node', 'parent', 'target', 'name', 'node_label']
  for (const key of keys) {
    const value = params[key]
    if (typeof value === 'string' && value.trim()) return value.trim()
  }
  return ''
}

function uniqueOrAmbiguous(matches: WorkbuddyNodeView[]): WorkbuddyLookup {
  if (matches.length === 1) return { status: 'hit', hit: asHit(matches[0]) }
  if (matches.length > 1) return { status: 'ambiguous', candidates: matches.map(asHit) }
  return { status: 'miss' }
}

export function lookupWorkbuddyNode(params: Record<string, unknown>): WorkbuddyLookup {
  const views = scopedViews(params)
  const idRaw = idHint(params)
  if (idRaw) {
    const found = findById(idRaw)
    return found ? { status: 'hit', hit: asHit(found) } : { status: 'miss' }
  }
  const needle = nameHint(params)
  if (!needle) {
    const store = useDiagramSession()
    const selected = store.selectedNodes[0]
    if (!selected) return { status: 'miss' }
    const selectedView = listWorkbuddyNodeViews().find((node) => node.id === selected)
    if (selectedView) return { status: 'hit', hit: asHit(selectedView) }
    const fallback = (store.data?.nodes ?? []).find((node) => node.id === selected)
    return {
      status: 'hit',
      hit: fallback ? { id: selected, text: nodeText(fallback) } : { id: selected, text: '' },
    }
  }
  const asId = findById(needle)
  if (asId) return { status: 'hit', hit: asHit(asId) }
  const roleHit = ROLE_ALIASES[needle.toLowerCase()] ?? ROLE_ALIASES[needle]
  if (roleHit) {
    const roleNodes = listWorkbuddyNodeViews().filter((node) => node.role === roleHit)
    const scoped = uniqueOrAmbiguous(roleNodes)
    if (scoped.status !== 'miss') return scoped
  }
  const lowered = needle.toLowerCase()
  const exact = views.filter((node) => node.text.toLowerCase() === lowered)
  const exactHit = uniqueOrAmbiguous(exact)
  if (exactHit.status !== 'miss') return exactHit
  const partial = views.filter((node) => node.text.toLowerCase().includes(lowered))
  return uniqueOrAmbiguous(partial)
}

export function resolveWorkbuddyNode(params: Record<string, unknown>): WorkbuddyNodeHit | null {
  const lookup = lookupWorkbuddyNode(params)
  return lookup.status === 'hit' ? lookup.hit : null
}

export function hitOrLookupError(
  params: Record<string, unknown>
):
  | { ok: true; hit: WorkbuddyNodeHit }
  | { ok: false; error: 'node_not_found' | 'node_ambiguous'; message?: string } {
  const lookup = lookupWorkbuddyNode(params)
  if (lookup.status === 'hit') return { ok: true, hit: lookup.hit }
  if (lookup.status === 'ambiguous') {
    return { ok: false, error: 'node_ambiguous', message: ambiguousNodeMessage(lookup.candidates) }
  }
  return { ok: false, error: 'node_not_found' }
}

export function resolveWorkbuddyNodes(params: Record<string, unknown>): WorkbuddyNodeHit[] {
  const idsRaw = params.node_ids
  if (Array.isArray(idsRaw)) {
    const nodes = listWorkbuddyNodeViews()
    return idsRaw
      .filter((id): id is string => typeof id === 'string' && id.trim() !== '')
      .map((id) => findById(id.trim()) ?? nodes.find((node) => node.id === id.trim()))
      .filter((node): node is WorkbuddyNodeView => node != null)
      .map(asHit)
  }
  const one = resolveWorkbuddyNode(params)
  return one ? [one] : []
}

export function ambiguousNodeMessage(candidates: readonly WorkbuddyNodeHit[]): string {
  const listed = candidates
    .slice(0, 8)
    .map((node) => `${node.id} (${node.text || node.role || 'node'})`)
    .join(', ')
  return `Several nodes match. Pass node_id. Candidates: ${listed}`
}
