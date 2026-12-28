import {
  computeDefaultArrowheadForConceptMap,
  getConceptMapNodeCenter,
} from '@/composables/diagrams/conceptMapHandles'
import { resolveConceptMapEdgeStyle } from '@/config/novakConceptMapStyle'
import { useConceptMapRelationshipStore } from '@/stores/conceptMapRelationship'
import type { Connection } from '@/types'
import { normalizeTopicRootLabelIfNeeded } from '@/utils/conceptMapTopicRootEdge'
import {
  type AssociationChromePatch,
  applyAssociationChromePatch,
} from '@/utils/mindMapAssociationLine'
import { isMindMapAssociationConnection } from '@/utils/mindMapLocation'
import { safeRandomUUID } from '@/utils/safeRandomUUID'

import { collabForeignLockBlocksAnyId, emitCollabDeleteBlocked } from './collabHelpers'
import {
  insertConceptMapLinkingPhrase,
  shouldInsertConceptMapLinkingPhrase,
} from './conceptMapBipartiteConnection'
import { isDiagramPresentationReadOnly } from './presentationReadOnlyGuard'
import type { DiagramContext } from './types'

/**
 * Connection management slice.
 * Handles adding, labelling, and arrowhead toggling on connections.
 */
type AddConnectionExtra = Partial<
  Pick<
    Connection,
    | 'linkedFromConnectionId'
    | 'arrowheadDirection'
    | 'arrowheadLocked'
    | 'handlesLocked'
    | 'noLinkingPhrase'
    | 'curveOffset'
    | 'edgeType'
    | 'style'
    | 'sourceHandle'
    | 'targetHandle'
    | 'sourcePosition'
    | 'targetPosition'
  >
>

export function useConnectionManagementSlice(ctx: DiagramContext) {
  function addConnection(
    sourceId: string,
    targetId: string,
    label?: string,
    extra?: AddConnectionExtra
  ): string | null {
    if (!ctx.data.value?.nodes || !ctx.data.value.connections) return null

    const sourceExists = ctx.data.value.nodes.some((n) => n.id === sourceId)
    const targetExists = ctx.data.value.nodes.some((n) => n.id === targetId)
    if (!sourceExists || !targetExists) return null

    if (shouldInsertConceptMapLinkingPhrase(ctx, sourceId, targetId, extra, label)) {
      return insertConceptMapLinkingPhrase(ctx, sourceId, targetId, label ?? '')
    }

    const duplicate = ctx.data.value.connections.some(
      (c) => c.source === sourceId && c.target === targetId
    )
    if (duplicate) return null

    const prefix = extra?.edgeType === 'association' ? 'assoc' : 'conn'
    const connId = `${prefix}-${Date.now()}-${safeRandomUUID().slice(0, 8)}`
    const conn: Connection = {
      id: connId,
      source: sourceId,
      target: targetId,
      label: label ?? '',
      ...extra,
    }
    if (ctx.type.value === 'concept_map') {
      const themeEdgeStyle = resolveConceptMapEdgeStyle(ctx.data.value._mindmap_theme)
      conn.style = {
        ...themeEdgeStyle,
        ...(conn.style ?? {}),
        strokeDasharray: undefined,
      }
      if (!conn.arrowheadLocked) {
        const sourceNode = ctx.data.value.nodes.find((n) => n.id === sourceId)
        const targetNode = ctx.data.value.nodes.find((n) => n.id === targetId)
        if (sourceNode && targetNode) {
          const sc = getConceptMapNodeCenter(sourceNode, ctx.nodeDimensions.value)
          const tc = getConceptMapNodeCenter(targetNode, ctx.nodeDimensions.value)
          conn.arrowheadDirection = computeDefaultArrowheadForConceptMap(sc, tc)
        }
      }
    }
    ctx.data.value.connections.push(conn)
    normalizeTopicRootLabelIfNeeded(conn, ctx.data.value.nodes)
    return connId
  }

  function updateConnectionLabel(connectionId: string, label: string): boolean {
    if (!ctx.data.value?.connections) return false

    const conn = ctx.data.value.connections.find((c) => c.id === connectionId)
    if (!conn) return false

    conn.label = label
    normalizeTopicRootLabelIfNeeded(conn, ctx.data.value.nodes)
    return true
  }

  function updateConnectionArrowheadsForNode(nodeId: string): void {
    if (ctx.type.value !== 'concept_map' || !ctx.data.value?.nodes || !ctx.data.value.connections)
      return

    const nodes = ctx.data.value.nodes
    const connections = ctx.data.value.connections.filter(
      (c) => c.source === nodeId || c.target === nodeId
    )
    for (const conn of connections) {
      if (conn.arrowheadLocked) continue
      const sourceNode = nodes.find((n) => n.id === conn.source)
      const targetNode = nodes.find((n) => n.id === conn.target)
      if (sourceNode && targetNode) {
        const sc = getConceptMapNodeCenter(sourceNode, ctx.nodeDimensions.value)
        const tc = getConceptMapNodeCenter(targetNode, ctx.nodeDimensions.value)
        conn.arrowheadDirection = computeDefaultArrowheadForConceptMap(sc, tc)
      }
    }
  }

  function removeConnection(connectionId: string): boolean {
    if (isDiagramPresentationReadOnly(ctx)) return false
    if (!ctx.data.value?.connections) return false

    const conns = ctx.data.value.connections
    const target = conns.find((c) => c.id === connectionId)
    if (!target) return false

    const isMindMap = ctx.type.value === 'mindmap' || ctx.type.value === 'mind_map'
    const canRemove =
      ctx.type.value === 'concept_map' || (isMindMap && isMindMapAssociationConnection(target))
    if (!canRemove) return false

    const toRemove = new Set<string>([connectionId])
    let growing = true
    while (growing) {
      growing = false
      for (const c of conns) {
        if (toRemove.has(c.id)) {
          continue
        }
        const parentId = c.linkedFromConnectionId
        if (parentId && toRemove.has(parentId)) {
          toRemove.add(c.id)
          growing = true
        }
      }
    }

    const endpointNodeIds = new Set<string>()
    for (const c of conns) {
      if (toRemove.has(c.id)) {
        endpointNodeIds.add(c.source)
        endpointNodeIds.add(c.target)
      }
    }

    if (collabForeignLockBlocksAnyId(ctx, endpointNodeIds)) {
      emitCollabDeleteBlocked()
      return false
    }

    if (ctx.emitDiagramEvents && !ctx.isReadonly.value) {
      const relStore = useConceptMapRelationshipStore()
      for (const id of toRemove) {
        relStore.clearConnection(id)
      }
    }

    ctx.data.value.connections = conns.filter((c) => !toRemove.has(c.id))

    if (ctx.selectedConnectionId.value && toRemove.has(ctx.selectedConnectionId.value)) {
      ctx.selectedConnectionId.value = null
    }

    ctx.pushHistory('Delete relationship')
    return true
  }

  function toggleConnectionArrowhead(
    connectionId: string,
    segment: 'sourceSegment' | 'targetSegment'
  ): boolean {
    if (!ctx.data.value?.connections) return false

    const conn = ctx.data.value.connections.find((c) => c.id === connectionId)
    if (!conn) return false

    const current = conn.arrowheadDirection ?? 'none'
    const clickedSource = segment === 'sourceSegment'
    const next: 'none' | 'source' | 'target' | 'both' =
      current === 'none'
        ? clickedSource
          ? 'source'
          : 'target'
        : current === 'source'
          ? 'target'
          : current === 'target'
            ? 'both'
            : 'none'
    conn.arrowheadDirection = next
    conn.arrowheadLocked = true
    ctx.pushHistory('Toggle arrowhead')
    return true
  }

  function updateConnectionChrome(connectionId: string, patch: AssociationChromePatch): boolean {
    if (isDiagramPresentationReadOnly(ctx)) return false
    if (!ctx.data.value?.connections) return false
    const conn = ctx.data.value.connections.find((item) => item.id === connectionId)
    if (!conn || !isMindMapAssociationConnection(conn)) return false
    applyAssociationChromePatch(conn, patch)
    ctx.pushHistory('Update association line')
    return true
  }

  function updateConceptMapConnectionCurveOffset(
    connectionId: string,
    curveOffset?: { x: number; y: number }
  ): boolean {
    if (isDiagramPresentationReadOnly(ctx)) return false
    if (ctx.type.value !== 'concept_map' || !ctx.data.value?.connections) return false
    const conn = ctx.data.value.connections.find((item) => item.id === connectionId)
    if (!conn) return false

    const hasCurve =
      curveOffset != null &&
      Number.isFinite(curveOffset.x) &&
      Number.isFinite(curveOffset.y) &&
      Math.hypot(curveOffset.x, curveOffset.y) >= 4

    if (hasCurve && curveOffset) {
      conn.curveOffset = {
        x: Math.round(curveOffset.x * 10) / 10,
        y: Math.round(curveOffset.y * 10) / 10,
      }
      ctx.pushHistory('Adjust curve')
    } else {
      if (!conn.curveOffset) return false
      delete conn.curveOffset
      ctx.pushHistory('Reset curve')
    }
    return true
  }

  return {
    addConnection,
    updateConnectionLabel,
    removeConnection,
    updateConnectionArrowheadsForNode,
    toggleConnectionArrowhead,
    updateConnectionChrome,
    updateConceptMapConnectionCurveOffset,
  }
}
