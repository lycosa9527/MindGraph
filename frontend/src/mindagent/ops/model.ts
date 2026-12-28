export const nodeIds = ['coordinator', 'memory', 'retrieval', 'teaching', 'diagram'] as const
export type NodeId = (typeof nodeIds)[number]
export type PromptNode = Extract<NodeId, 'coordinator' | 'teaching' | 'diagram'>

export interface Mode {
  id: string
  en: string
  zh: string
}

export interface Cluster {
  model: string
  agents: Record<PromptNode, Mode[]>
  services: Exclude<NodeId, PromptNode>[]
}

export interface Decision {
  focus: string
  action: 'answer' | 'create_map' | 'edit_map'
  reason: 'planner' | 'explicit' | 'pending' | 'incompatible' | 'fallback'
  memory: boolean
  retrieval: boolean
}

export function isNode(id: string | null): id is NodeId {
  return nodeIds.some((node) => node === id)
}

export function hasPrompt(node: NodeId): node is PromptNode {
  return node === 'coordinator' || node === 'teaching' || node === 'diagram'
}

export interface Run {
  id: string
  started_at: string
  status: string
  version: number
}

export interface RunEvent {
  seq: number
  node: string
  parent: string | null
  status: string
  elapsed_ms: number
  input_tokens: number | null
  output_tokens: number | null
  count: number | null
  route?: Decision
}

export interface Release {
  version: number
  templates: Record<string, string>
  reason: string
  created_at: string
}

export interface Comparison {
  active: string
  draft: string
}

export function phase(status: string) {
  switch (status.toLowerCase()) {
    case 'start':
    case 'started':
    case 'pending':
    case 'queued':
    case 'running':
    case 'in_progress':
      return 'running'
    case 'done':
    case 'complete':
    case 'completed':
    case 'ok':
    case 'success':
    case 'succeeded':
      return 'succeeded'
    case 'failed':
    case 'error':
    case 'timeout':
      return 'failed'
    case 'canceled':
    case 'cancelled':
      return 'cancelled'
    case 'skipped':
      return 'skipped'
    default:
      return 'unknown'
  }
}

/** History and SSE can overlap; sequence numbers, not arrival order, drive replay. */
export function mergeEvents(previous: RunEvent[], next: RunEvent[]): RunEvent[] {
  const events = new Map(previous.map((event) => [event.seq, event]))
  for (const event of next) events.set(event.seq, event)
  return [...events.values()].sort((a, b) => a.seq - b.seq)
}

export function traceAt(events: RunEvent[], position: number) {
  const nodes = new Map<NodeId, RunEvent>()
  const links = new Map<string, { source: NodeId; target: NodeId }>()
  let decision:
    (Decision & { responder: 'teaching' | 'diagram'; mode: string; elapsed: number }) | undefined
  for (const event of events.slice(0, position)) {
    if (!isNode(event.node)) continue
    if (event.node === 'coordinator' && event.route) {
      const teaching = event.route.action === 'answer'
      decision = {
        ...event.route,
        responder: teaching ? 'teaching' : 'diagram',
        mode: teaching ? event.route.focus : event.route.action,
        elapsed: event.elapsed_ms,
      }
    }
    nodes.set(event.node, event)
    if (isNode(event.parent) && event.parent !== event.node && phase(event.status) !== 'skipped') {
      links.set(`${event.parent}-${event.node}`, { source: event.parent, target: event.node })
    }
  }
  return { nodes, links, decision }
}
