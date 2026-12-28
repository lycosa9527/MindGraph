/**
 * Fold a legacy concept map (edge labels, topic node) into the Novak bipartite
 * canvas: concept boxes plus linking-phrase nodes.
 */
import {
  NOVAK_CONCEPT_NODE_STYLE,
  NOVAK_EDGE_STYLE,
  NOVAK_FOCUS_BANNER_STYLE,
  NOVAK_ROOT_NODE_STYLE,
} from '@/config/novakConceptMapStyle'
import type { Connection, DiagramNode } from '@/types'

import type { SpecLoaderResult } from './types'

function isLinkingPhraseNode(node: DiagramNode): boolean {
  return node.type === 'linking_phrase' || node.data?.novakRole === 'linking_phrase'
}

function isFocusQuestionNode(node: DiagramNode): boolean {
  return (
    node.id === 'focus-question' ||
    node.data?.novakRole === 'focus_question' ||
    node.id === 'topic' ||
    node.type === 'topic'
  )
}

function nodeCenter(node: DiagramNode): { x: number; y: number } {
  const x = node.position?.x ?? 0
  const y = node.position?.y ?? 0
  return { x: x + 60, y: y + 20 }
}

function hasLinkingPhraseNodes(nodes: readonly DiagramNode[]): boolean {
  return nodes.some(isLinkingPhraseNode)
}

/** True when a persist spec still uses labeled concept-to-concept edges. */
export function isLegacyConceptMapCanvas(result: SpecLoaderResult): boolean {
  if (hasLinkingPhraseNodes(result.nodes)) return false
  return result.connections.some((conn) => Boolean((conn.label ?? '').trim()))
}

function styleFocusAndConcepts(nodes: DiagramNode[]): DiagramNode[] {
  const topicIds = new Set(nodes.filter(isFocusQuestionNode).map((node) => node.id))
  const rootId =
    nodes.find((node) => node.data?.novakRole === 'root')?.id ??
    nodes.find((node) => !topicIds.has(node.id) && !isLinkingPhraseNode(node))?.id

  return nodes.map((node) => {
    if (isFocusQuestionNode(node)) {
      return {
        ...node,
        type: 'topic',
        style: { ...NOVAK_FOCUS_BANNER_STYLE, ...node.style },
        data: { ...node.data, novakRole: 'focus_question' },
      }
    }
    if (isLinkingPhraseNode(node)) {
      return {
        ...node,
        type: 'linking_phrase',
        data: { ...node.data, novakRole: 'linking_phrase' },
      }
    }
    const isRoot = node.id === rootId
    return {
      ...node,
      type: 'branch',
      style: { ...(isRoot ? NOVAK_ROOT_NODE_STYLE : NOVAK_CONCEPT_NODE_STYLE), ...node.style },
      data: {
        ...node.data,
        novakRole: isRoot ? 'root' : (node.data?.novakRole ?? 'concept'),
      },
    }
  })
}

/**
 * Convert labeled concept-to-concept edges into linking-phrase nodes.
 * Direct unlabeled edges stay as no-linking-phrase connections.
 */
export function foldLegacyConceptMapToNovak(result: SpecLoaderResult): SpecLoaderResult {
  if (hasLinkingPhraseNodes(result.nodes)) {
    return { ...result, nodes: styleFocusAndConcepts(result.nodes) }
  }

  const nodes = styleFocusAndConcepts([...result.nodes])
  const connections: Connection[] = []
  const byId = new Map(nodes.map((node) => [node.id, node]))

  result.connections.forEach((conn, index) => {
    const source = byId.get(conn.source)
    const target = byId.get(conn.target)
    const label = (conn.label ?? '').trim()
    if (!source || !target || !label) {
      connections.push({
        ...conn,
        style: { ...NOVAK_EDGE_STYLE, ...conn.style },
        noLinkingPhrase: !label,
        arrowheadLocked: true,
      })
      return
    }

    const phraseId = `lp-legacy-${index}`
    const sc = nodeCenter(source)
    const tc = nodeCenter(target)
    const phrase: DiagramNode = {
      id: phraseId,
      type: 'linking_phrase',
      text: label,
      position: {
        x: Math.round((sc.x + tc.x) / 2 - 40),
        y: Math.round((sc.y + tc.y) / 2 - 14),
      },
      data: { novakRole: 'linking_phrase' },
    }
    nodes.push(phrase)
    byId.set(phraseId, phrase)
    connections.push({
      id: `${conn.id || `conn-${index}`}-from`,
      source: conn.source,
      target: phraseId,
      arrowheadDirection: 'none',
      arrowheadLocked: true,
      style: { ...NOVAK_EDGE_STYLE },
    })
    connections.push({
      id: `${conn.id || `conn-${index}`}-to`,
      source: phraseId,
      target: conn.target,
      arrowheadDirection: conn.arrowheadDirection === 'none' ? 'none' : 'target',
      arrowheadLocked: true,
      style: { ...NOVAK_EDGE_STYLE },
    })
  })

  return { nodes, connections, metadata: result.metadata }
}

/** Compile a hand-drawn / leftover triple draft into a Novak persist spec. */
export function persistConceptMapFromLabels(
  topic: string,
  concepts: string[],
  relationships: Array<{ from: string; to: string; label: string }>
): Record<string, unknown> {
  const focus = topic.trim()
  const nodes: DiagramNode[] = [
    {
      id: 'focus-question',
      type: 'topic',
      text: focus,
      position: { x: 0, y: 0 },
      data: { novakRole: 'focus_question' },
    },
  ]
  const idByLabel = new Map<string, string>([[focus.toLowerCase(), 'focus-question']])
  concepts.forEach((raw, index) => {
    const label = raw.trim()
    if (!label) return
    const key = label.toLowerCase()
    if (idByLabel.has(key)) return
    const id = `c${index}`
    idByLabel.set(key, id)
    nodes.push({
      id,
      type: 'branch',
      text: label,
      position: { x: 0, y: 80 + index * 40 },
    })
  })
  const connections: Connection[] = []
  relationships.forEach((rel, index) => {
    const source = idByLabel.get(rel.from.trim().toLowerCase())
    const target = idByLabel.get(rel.to.trim().toLowerCase())
    if (!source || !target || source === target) return
    connections.push({
      id: `conn-${index}`,
      source,
      target,
      label: rel.label.trim(),
    })
  })
  const folded = foldLegacyConceptMapToNovak({ nodes, connections })
  return {
    type: 'concept_map',
    topic: focus,
    focus_question: focus,
    nodes: folded.nodes,
    connections: folded.connections,
  }
}
