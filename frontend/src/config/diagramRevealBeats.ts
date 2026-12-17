/**
 * Whole-diagram entrances that follow each diagram's own nodes.
 * A ring (bubble, circle) stays clockwise. These beats are for the rest.
 */
import { treeMapRevealPlan } from '@/composables/training/glassesPlay'
import type { DiagramNode } from '@/types'
import {
  BRACE_DIMENSION_LABEL_ID,
  BRACE_WHOLE_NODE_ID,
  readBraceGroupIndex,
} from '@/utils/braceMapIdentity'
import { findBridgePairSide } from '@/utils/bridgeMapIdentity'
import { BRIDGE_DIMENSION_LABEL_ID, readBridgePairIndex } from '@/utils/bridgeMapIdentity'
import {
  FLOW_TOPIC_NODE_ID,
  flowMapChildBelongsToStep,
  isFlowMapStepNode,
  readFlowStepIndex,
  readFlowSubstepIndex,
} from '@/utils/flowMapIdentity'
import {
  MINDMAP_TOPIC_ID,
  buildMindMapTreeChildrenMap,
  isMindMapBranchNode,
  readMindMapSide,
} from '@/utils/mindMapLocation'
import {
  MULTI_FLOW_EVENT_NODE_ID,
  isMultiFlowCauseNode,
  isMultiFlowEffectNode,
  readMultiFlowIndex,
} from '@/utils/multiFlowMapIdentity'

export type RevealBeat = readonly string[]

type BeatLink = { source: string; target: string }

/** Node ids that appear together, in play order. Null means this reveal is not a beat sequence. */
export function revealBeats(
  reveal: string,
  nodes: readonly DiagramNode[],
  links: readonly BeatLink[]
): RevealBeat[] | null {
  if (reveal === 'tree-groups' || reveal === 'tree-categories') return treeBeats(nodes, reveal)
  if (reveal === 'brace-groups' || reveal === 'brace-parts') return braceBeats(nodes, links, reveal)
  if (reveal === 'flow-steps' || reveal === 'flow-detail') return flowBeats(nodes, reveal)
  if (reveal === 'multi-stages') return multiFlowBeats(nodes)
  if (reveal === 'bridge-pairs' || reveal === 'bridge-sides') return bridgeBeats(nodes, reveal)
  if (reveal === 'mind-branches' || reveal === 'mind-levels') return mindBeats(nodes, links, reveal)
  if (reveal === 'concept-out') return conceptBeats(nodes, links)
  return null
}

function treeBeats(nodes: readonly DiagramNode[], reveal: string): RevealBeat[] {
  const plan = treeMapRevealPlan(nodes)
  const groups = plan.groups.map((group) => [group.categoryId, ...group.memberIds])
  if (reveal === 'tree-groups') return [plan.opening, ...groups]
  const heads = plan.groups.map((group) => [group.categoryId])
  const members = plan.groups.flatMap((group) => (group.memberIds.length ? [group.memberIds] : []))
  return [plan.opening, ...heads, ...members]
}

function braceBeats(
  nodes: readonly DiagramNode[],
  links: readonly BeatLink[],
  reveal: string
): RevealBeat[] {
  const whole = nodes.find(
    (node) => node.id === BRACE_WHOLE_NODE_ID || node.type === 'topic' || node.type === 'whole'
  )
  const opening = [whole?.id, dimensionId(nodes, BRACE_DIMENSION_LABEL_ID)].filter(
    (id): id is string => Boolean(id)
  )
  const skip = new Set(opening)
  const parts = (whole?.id ? childrenOf(whole.id, links) : [])
    .filter((id) => !skip.has(id))
    .map((id) => nodes.find((node) => node.id === id))
    .filter((node): node is DiagramNode => Boolean(node))
    .sort(
      (left, right) =>
        readBraceGroupIndex(left) - readBraceGroupIndex(right) || left.id.localeCompare(right.id)
    )
  const groups = parts.map((part) => [part.id, ...subtree(part.id, links, skip)])
  if (reveal === 'brace-groups') return [opening, ...groups]
  return [
    opening,
    ...parts.map((part) => [part.id]),
    ...groups.flatMap((group) => (group.length > 1 ? [group.slice(1)] : [])),
  ]
}

function flowBeats(nodes: readonly DiagramNode[], reveal: string): RevealBeat[] {
  const topic = nodes.find((node) => node.id === FLOW_TOPIC_NODE_ID || node.type === 'topic')
  const steps = nodes
    .filter((node) => isFlowMapStepNode(node))
    .sort(
      (left, right) =>
        readFlowStepIndex(left) - readFlowStepIndex(right) || left.id.localeCompare(right.id)
    )
  const groups = steps.map((step) => [
    step.id,
    ...nodes
      .filter((node) => flowMapChildBelongsToStep(node, step))
      .sort(
        (left, right) =>
          readFlowSubstepIndex(left) - readFlowSubstepIndex(right) ||
          left.id.localeCompare(right.id)
      )
      .flatMap((node) => (node.id ? [node.id] : [])),
  ])
  const opening = topic?.id ? [topic.id] : []
  if (reveal === 'flow-steps') return [opening, ...groups]
  return [
    opening,
    ...steps.flatMap((step) => (step.id ? [[step.id]] : [])),
    ...groups.flatMap((group) => (group.length > 1 ? [group.slice(1)] : [])),
  ]
}

function multiFlowBeats(nodes: readonly DiagramNode[]): RevealBeat[] {
  const event = nodes.find((node) => node.id === MULTI_FLOW_EVENT_NODE_ID || node.type === 'topic')
  const causes = ranked(
    nodes.filter((node) => isMultiFlowCauseNode(node)),
    readMultiFlowIndex
  )
  const effects = ranked(
    nodes.filter((node) => isMultiFlowEffectNode(node)),
    readMultiFlowIndex
  )
  return [[event?.id].filter((id): id is string => Boolean(id)), ...causes, ...effects]
}

function bridgeBeats(nodes: readonly DiagramNode[], reveal: string): RevealBeat[] {
  const label = dimensionId(nodes, BRIDGE_DIMENSION_LABEL_ID)
  const indexes = [
    ...new Set(
      nodes.flatMap((node) => {
        const index = readBridgePairIndex(node)
        return index >= 0 ? [index] : []
      })
    ),
  ].sort((left, right) => left - right)
  const pairs = indexes.flatMap((index) => {
    const left = findBridgePairSide(nodes, index, 'left')?.id
    const right = findBridgePairSide(nodes, index, 'right')?.id
    const pair = [left, right].filter((id): id is string => Boolean(id))
    return pair.length ? [pair] : []
  })
  const opening = label ? [label] : []
  if (reveal === 'bridge-pairs') return [opening, ...pairs]
  return [opening, ...pairs.flatMap((pair) => pair.map((id) => [id]))]
}

function mindBeats(
  nodes: readonly DiagramNode[],
  links: readonly BeatLink[],
  reveal: string
): RevealBeat[] {
  const topic = nodes.find((node) => node.id === MINDMAP_TOPIC_ID || node.type === 'topic')
  const children = buildMindMapTreeChildrenMap(links)
  const mains = (topic?.id ? (children.get(topic.id) ?? []) : [])
    .map((id, index) => ({ id, index, node: nodes.find((item) => item.id === id) }))
    .filter((row) => isMindMapBranchNode(row.node))
    .sort((left, right) => sideRank(left.node) - sideRank(right.node) || left.index - right.index)
  const groups = mains.map((row) => [row.id, ...descendants(row.id, children)])
  const opening = topic?.id ? [topic.id] : []
  if (reveal === 'mind-branches') return [opening, ...groups]
  return [
    opening,
    ...mains.map((row) => [row.id]),
    ...groups.flatMap((group) => (group.length > 1 ? [group.slice(1)] : [])),
  ]
}

function conceptBeats(nodes: readonly DiagramNode[], links: readonly BeatLink[]): RevealBeat[] {
  const ids = nodes.flatMap((node) => (node.id && node.type !== 'label' ? [node.id] : []))
  const known = new Set(ids)
  const topics = nodes.flatMap((node) => (node.type === 'topic' && node.id ? [node.id] : []))
  const roots = topics.length
    ? topics
    : ids.filter((id) => !links.some((link) => link.target === id && known.has(link.source)))
  const queue = [...(roots.length ? roots : ids.slice(0, 1))]
  const seen = new Set<string>()
  const order: string[] = []
  while (queue.length) {
    const id = queue.shift()
    if (!id || seen.has(id) || !known.has(id)) continue
    seen.add(id)
    order.push(id)
    for (const link of links) {
      if (link.source === id) queue.push(link.target)
    }
  }
  for (const id of ids) if (!seen.has(id)) order.push(id)
  return order.map((id) => [id])
}

function dimensionId(nodes: readonly DiagramNode[], id: string): string | undefined {
  return nodes.some((node) => node.id === id) ? id : undefined
}

function childrenOf(source: string, links: readonly BeatLink[]): string[] {
  const ids: string[] = []
  for (const link of links) {
    if (link.source === source && !ids.includes(link.target)) ids.push(link.target)
  }
  return ids
}

function subtree(id: string, links: readonly BeatLink[], skip: ReadonlySet<string>): string[] {
  const out: string[] = []
  const walk = (current: string) => {
    for (const child of childrenOf(current, links)) {
      if (skip.has(child) || out.includes(child)) continue
      out.push(child)
      walk(child)
    }
  }
  walk(id)
  return out
}

function descendants(id: string, children: ReadonlyMap<string, string[]>): string[] {
  const out: string[] = []
  const walk = (current: string) => {
    for (const child of children.get(current) ?? []) {
      if (out.includes(child)) continue
      out.push(child)
      walk(child)
    }
  }
  walk(id)
  return out
}

function sideRank(node: DiagramNode | undefined): number {
  const side = readMindMapSide(node?.data)
  if (side === 'right') return 0
  if (side === 'left') return 1
  return 2
}

function ranked(nodes: DiagramNode[], indexOf: (node: DiagramNode) => number): RevealBeat[] {
  return nodes
    .filter((node) => node.id)
    .sort(
      (left, right) =>
        indexOf(left) - indexOf(right) || (left.id || '').localeCompare(right.id || '')
    )
    .map((node) => [node.id])
}
