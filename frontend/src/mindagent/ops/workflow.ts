import { type NodeId, nodeIds, phase, type traceAt } from './model'

export type Step = NodeId | 'userPrompt' | 'context' | 'finalOutput'
export type Trace = ReturnType<typeof traceAt>
type State = ReturnType<typeof phase>

export function isStep(id: string): id is Step {
  return (
    id === 'userPrompt' ||
    id === 'context' ||
    id === 'finalOutput' ||
    nodeIds.some((node) => node === id)
  )
}

// Positions are card centers. The small join keeps the optional context paths
// separate from the choice between a teaching response and a diagram proposal.
export function workflowLayout(vertical: boolean) {
  const centers: Record<Step, [number, number]> = vertical
    ? {
        userPrompt: [0, 0],
        coordinator: [0, 116],
        memory: [-112, 248],
        retrieval: [112, 248],
        context: [0, 342],
        teaching: [-112, 436],
        diagram: [112, 436],
        finalOutput: [0, 568],
      }
    : {
        userPrompt: [0, 0],
        coordinator: [224, 0],
        memory: [460, -119],
        retrieval: [460, 119],
        context: [618, 0],
        teaching: [776, -92],
        diagram: [776, 92],
        finalOutput: [1012, 0],
      }
  return Object.entries(centers).map(([id, [x, y]]) => ({
    id,
    type: 'trace',
    position: { x: x - (id === 'context' ? 14 : 88), y: y - (id === 'context' ? 14 : 48) },
  }))
}

export function nodeState({ nodes, decision }: Trace, id: NodeId): State {
  const recorded = nodes.get(id)
  if (recorded) return phase(recorded.status)
  if (!decision || id === 'coordinator') return 'unknown'
  const planned = id === 'memory' || id === 'retrieval' ? decision[id] : decision.responder === id
  return planned ? 'unknown' : 'skipped'
}

/** Project only the replay cursor's events onto the fixed data-flow diagram. */
export function workflowAt({ nodes, links }: Trace) {
  const state = (id: NodeId) => phase(nodes.get(id)?.status ?? '')
  const reached = (id: NodeId) => links.has(`coordinator-${id}`) && state(id) !== 'skipped'
  const contexts = ['memory', 'retrieval'] as const
  const responses = ['teaching', 'diagram'] as const
  const response = responses.find(reached)
  const coordinator = state('coordinator')
  const stopped = coordinator === 'failed' || coordinator === 'cancelled'
  const output: State = stopped
    ? coordinator
    : coordinator === 'succeeded' && response && state(response) === 'succeeded'
      ? 'succeeded'
      : 'unknown'
  const input = nodes.has('coordinator') ? 'succeeded' : 'unknown'
  const routes: { source: Step; target: Step; state: State }[] = []
  function connect(source: Step, target: Step, status: State = 'unknown') {
    routes.push({ source, target, state: status })
  }

  connect('userPrompt', 'coordinator', input)
  for (const id of contexts) {
    connect('coordinator', id, reached(id) ? state(id) : 'unknown')
    connect(id, 'context', reached(id) && state(id) === 'succeeded' ? 'succeeded' : 'unknown')
  }
  // Both lookups are optional. Only highlight the bypass once a responder starts.
  connect('coordinator', 'context', response && !contexts.some(reached) ? 'succeeded' : 'unknown')
  for (const id of responses) {
    connect('context', id, reached(id) ? state(id) : 'unknown')
    // A completed specialist is not a delivered reply until the turn commits.
    connect(id, 'finalOutput', id === response && state(id) === 'succeeded' ? output : 'unknown')
  }
  return { routes, input, output, response }
}
