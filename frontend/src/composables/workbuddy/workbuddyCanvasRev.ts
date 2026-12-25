/**
 * Content revision for WorkBuddy optimistic concurrency (ETag / If-Match).
 * Layout positions and selection are omitted so view-only changes stay writable.
 */
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'

import { listWorkbuddyNodeViews } from './workbuddyCanvasNodeMeta'

function fnv1aHex(text: string): string {
  let hash = 0x811c9dc5
  for (let index = 0; index < text.length; index += 1) {
    hash ^= text.charCodeAt(index)
    hash = Math.imul(hash, 0x01000193)
  }
  return (hash >>> 0).toString(16).padStart(8, '0')
}

export function workbuddyCanvasRev(): string {
  const store = useDiagramSession()
  const nodes = listWorkbuddyNodeViews().map((node) => ({
    id: node.id,
    text: node.text,
    role: node.role,
    parent_id: node.parent_id ?? '',
    text_secondary: node.text_secondary ?? '',
  }))
  const connections = (store.data?.connections ?? []).map((edge) => ({
    id: edge.id,
    source: edge.source,
    target: edge.target,
    label: edge.label ?? '',
    edge_type: edge.edgeType ?? '',
  }))
  return fnv1aHex(
    JSON.stringify({
      diagram_type: store.type ?? '',
      title: store.effectiveTitle ?? store.title ?? '',
      nodes,
      connections,
    })
  )
}

export function readExpectedRev(params: Record<string, unknown>): string {
  const raw = params.expected_rev ?? params.rev ?? params.if_match
  return typeof raw === 'string' ? raw.trim() : ''
}
