/**
 * Insert a Novak linking-phrase node when a concept-map connection is drawn
 * between two concept boxes.
 */
import {
  computeDefaultArrowheadForConceptMap,
  getConceptMapNodeCenter,
} from '@/composables/diagrams/conceptMapHandles'
import { resolveConceptMapEdgeStyle } from '@/config/novakConceptMapStyle'
import { i18n } from '@/i18n'
import type { Connection, DiagramNode } from '@/types'
import { conceptMapPairAlreadyLinked, isConceptMapLinkingPhrase } from '@/utils/conceptMapPersist'
import { safeRandomUUID } from '@/utils/safeRandomUUID'

import type { DiagramContext } from './types'

export function shouldInsertConceptMapLinkingPhrase(
  ctx: DiagramContext,
  sourceId: string,
  targetId: string,
  extra?: { noLinkingPhrase?: boolean },
  label?: string
): boolean {
  if (ctx.type.value !== 'concept_map' || extra?.noLinkingPhrase) return false
  if (!(label ?? '').trim()) return false
  const nodes = ctx.data.value?.nodes
  if (!nodes) return false
  const source = nodes.find((node) => node.id === sourceId)
  const target = nodes.find((node) => node.id === targetId)
  if (!source || !target) return false
  return !isConceptMapLinkingPhrase(source) && !isConceptMapLinkingPhrase(target)
}

export function insertConceptMapLinkingPhrase(
  ctx: DiagramContext,
  sourceId: string,
  targetId: string,
  label: string
): string | null {
  const data = ctx.data.value
  if (!data?.nodes || !data.connections) return null
  if (conceptMapPairAlreadyLinked(data.nodes, data.connections, sourceId, targetId)) {
    return null
  }

  const source = data.nodes.find((node) => node.id === sourceId)
  const target = data.nodes.find((node) => node.id === targetId)
  if (!source || !target) return null

  const sc = getConceptMapNodeCenter(source, ctx.nodeDimensions.value)
  const tc = getConceptMapNodeCenter(target, ctx.nodeDimensions.value)
  const phraseId = `linking-${Date.now()}-${safeRandomUUID().slice(0, 8)}`
  const phraseText = label.trim() || String(i18n.global.t('canvas.diagram.relationshipPlaceholder'))
  const phrase: DiagramNode = {
    id: phraseId,
    type: 'linking_phrase',
    text: phraseText,
    position: {
      x: Math.round((sc.x + tc.x) / 2 - 40),
      y: Math.round((sc.y + tc.y) / 2 - 14),
    },
    data: { novakRole: 'linking_phrase' },
  }
  data.nodes.push(phrase)

  const edgeStyle = resolveConceptMapEdgeStyle(data._mindmap_theme)
  const fromId = `conn-${Date.now()}-${safeRandomUUID().slice(0, 8)}`
  const toId = `conn-${Date.now()}-${safeRandomUUID().slice(0, 8)}`
  const fromEdge: Connection = {
    id: fromId,
    source: sourceId,
    target: phraseId,
    label: '',
    arrowheadDirection: 'none',
    arrowheadLocked: true,
    style: { ...edgeStyle },
  }
  const toEdge: Connection = {
    id: toId,
    source: phraseId,
    target: targetId,
    label: '',
    arrowheadDirection: computeDefaultArrowheadForConceptMap(sc, tc) === 'none' ? 'none' : 'target',
    arrowheadLocked: true,
    style: { ...edgeStyle },
  }
  data.connections.push(fromEdge, toEdge)
  return toId
}
