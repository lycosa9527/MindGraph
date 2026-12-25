/**
 * Type-specific node delete for WorkBuddy, matching the canvas toolbar.
 */
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import { readBridgePairIndex } from '@/utils/bridgeMapIdentity'
import { isCircleMapContextNode } from '@/utils/circleMapIdentity'
import { readDoubleBubbleRole } from '@/utils/doubleBubbleMapIdentity'
import { isTreeMapCategoryNode, isTreeMapLeafNode } from '@/utils/treeMapIdentity'

import type { WorkbuddyCommandResult } from './workbuddyCanvasTeaching'

function fail(error: string, message?: string): WorkbuddyCommandResult {
  return { ok: false, error, message }
}

function ok(result?: Record<string, unknown>): WorkbuddyCommandResult {
  return { ok: true, result }
}

export function runWorkbuddyDelete(nodeId: string): WorkbuddyCommandResult {
  const store = useDiagramSession()
  const node = store.data?.nodes.find((item) => item.id === nodeId)
  if (!node) return fail('node_not_found')

  if (store.type === 'double_bubble_map') {
    if (!readDoubleBubbleRole(node)) {
      return fail('delete_rejected', 'Double-bubble topics stay on the canvas.')
    }
    const outcome = store.removeDoubleBubbleMapNodes([nodeId])
    if (outcome.deleted > 0) return ok({ node_id: nodeId, deleted: outcome.deleted })
    return fail('delete_rejected', 'Keep at least one similarity and one difference.')
  }

  if (store.type === 'tree_map') {
    if (!isTreeMapCategoryNode(node) && !isTreeMapLeafNode(node)) {
      return fail('delete_rejected', 'The tree topic stays on the canvas.')
    }
    const deleted = store.removeTreeMapNodes([nodeId])
    return deleted > 0 ? ok({ node_id: nodeId, deleted }) : fail('delete_rejected')
  }

  if (store.type === 'brace_map') {
    if (nodeId === 'brace-whole' || nodeId === 'dimension-label') {
      return fail('delete_rejected', 'The brace whole stays on the canvas.')
    }
    const deleted = store.removeBraceMapNodes([nodeId])
    return deleted > 0 ? ok({ node_id: nodeId, deleted }) : fail('delete_rejected')
  }

  if (store.type === 'bubble_map') {
    const deleted = store.removeBubbleMapNodes([nodeId])
    return deleted > 0 ? ok({ node_id: nodeId, deleted }) : fail('delete_rejected')
  }

  if (store.type === 'circle_map') {
    if (!isCircleMapContextNode(node)) {
      return fail('delete_rejected', 'The circle topic stays on the canvas.')
    }
    return store.removeNode(nodeId) ? ok({ node_id: nodeId }) : fail('delete_rejected')
  }

  if (store.type === 'multi_flow_map') {
    if (nodeId === 'event') return fail('delete_rejected', 'The event stays on the canvas.')
    return store.removeNode(nodeId) ? ok({ node_id: nodeId }) : fail('delete_rejected')
  }

  if (store.type === 'flow_map') {
    if (nodeId === 'flow-topic') {
      return fail('delete_rejected', 'The flow topic stays on the canvas.')
    }
    return store.removeNode(nodeId) ? ok({ node_id: nodeId }) : fail('delete_rejected')
  }

  if (store.type === 'concept_map') {
    if (nodeId === 'topic') {
      return fail('delete_rejected', 'The concept-map topic stays on the canvas.')
    }
    return store.removeNode(nodeId) ? ok({ node_id: nodeId }) : fail('delete_rejected')
  }

  if (store.type === 'mindmap' || store.type === 'mind_map') {
    if (nodeId === 'topic') {
      return fail('delete_rejected', 'The mind-map topic stays on the canvas.')
    }
    const deleted = store.removeMindMapNodes([nodeId])
    return deleted > 0 ? ok({ node_id: nodeId, deleted }) : fail('delete_rejected')
  }

  if (store.type === 'bridge_map') {
    if (nodeId === 'dimension-label') {
      return fail('delete_rejected', 'The dimension label stays on the canvas.')
    }
    const pairIndex = readBridgePairIndex(node)
    if (pairIndex < 0) return fail('delete_rejected')
    const pairNodes = (store.data?.nodes ?? []).filter(
      (item) => readBridgePairIndex(item) === pairIndex
    )
    let deleted = 0
    for (const item of pairNodes) {
      if (store.removeNode(item.id)) deleted++
    }
    return deleted > 0 ? ok({ node_id: nodeId, deleted }) : fail('delete_rejected')
  }

  return store.removeNode(nodeId) ? ok({ node_id: nodeId }) : fail('delete_rejected')
}
