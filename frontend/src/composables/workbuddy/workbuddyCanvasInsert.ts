/**
 * Type-specific insert actions for WorkBuddy, matching the ribbon insert menu.
 */
import { diagramInsertActions } from '@/canvas-ribbon/diagramInsertActions'
import { isMindMapDiagramType } from '@/canvas-ribbon/diagramRibbonCapabilities'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import { braceMapRootId } from '@/stores/diagram/braceMapParentResolve'
import type { DiagramNode } from '@/types'
import { takeBridgeMapStableId } from '@/utils/bridgeMapIdentity'
import { takeBubbleMapStableId } from '@/utils/bubbleMapIdentity'
import { takeCircleMapStableId } from '@/utils/circleMapIdentity'
import { takeMultiFlowMapStableId } from '@/utils/multiFlowMapIdentity'

import {
  ambiguousNodeMessage,
  lookupWorkbuddyNode,
  resolveWorkbuddyNode,
} from './workbuddyCanvasLookup'
import { listWorkbuddyNodeViews } from './workbuddyCanvasNodeMeta'
import type { WorkbuddyCommandResult } from './workbuddyCanvasTeaching'

type MultiFlowInsertNode = DiagramNode & { category?: 'causes' | 'effects' }

function fail(error: string, message?: string): WorkbuddyCommandResult {
  return { ok: false, error, message }
}

function ok(result?: Record<string, unknown>): WorkbuddyCommandResult {
  return { ok: true, result }
}

function spokenText(params: Record<string, unknown>, fallback: string): string {
  const raw = params.text ?? params.label
  return typeof raw === 'string' && raw.trim() ? raw.trim() : fallback
}

function pairTexts(
  params: Record<string, unknown>,
  fallbackLeft: string,
  fallbackRight: string
): [string, string] {
  const leftRaw = params.left ?? params.text ?? params.label
  const rightRaw = params.right ?? params.pair_text ?? params.pair
  const left = typeof leftRaw === 'string' && leftRaw.trim() ? leftRaw.trim() : fallbackLeft
  const right = typeof rightRaw === 'string' && rightRaw.trim() ? rightRaw.trim() : fallbackRight
  if (left.includes('|') && !(typeof rightRaw === 'string' && rightRaw.trim())) {
    const [first, second] = left.split('|')
    return [first.trim() || fallbackLeft, (second ?? '').trim() || fallbackRight]
  }
  return [left, right]
}

function claimedIds(): Set<string> {
  const store = useDiagramSession()
  return new Set((store.data?.nodes ?? []).map((node) => node.id).filter(Boolean))
}

function nextConceptId(): string {
  const store = useDiagramSession()
  let max = -1
  for (const node of store.data?.nodes ?? []) {
    const match = /^concept-(\d+)$/.exec(node.id)
    if (match) max = Math.max(max, Number.parseInt(match[1], 10))
  }
  return `concept-${max + 1}`
}

const INSERT_ALIASES: Record<string, string> = {
  child: 'child',
  sibling: 'sibling',
  similarity: 'similarity',
  similarities: 'similarity',
  相同点: 'similarity',
  difference: 'difference',
  differences: 'difference',
  不同点: 'difference',
  left_difference: 'left_difference',
  left_diff: 'left_difference',
  左不同点: 'left_difference',
  right_difference: 'right_difference',
  right_diff: 'right_difference',
  右不同点: 'right_difference',
  cause: 'cause',
  causes: 'cause',
  原因: 'cause',
  effect: 'effect',
  effects: 'effect',
  结果: 'effect',
  step: 'step',
  substep: 'substep',
  branch: 'branch',
  leaf: 'leaf',
  part: 'part',
  subpart: 'subpart',
  pair: 'pair',
  node: 'node',
}

function requestedInsertId(insertId: string, params: Record<string, unknown>): string {
  const raw =
    insertId ||
    (typeof params.insert === 'string' ? params.insert : '') ||
    (typeof params.insert_id === 'string' ? params.insert_id : '') ||
    (typeof params.category === 'string' ? params.category : '') ||
    (typeof params.role === 'string' ? params.role : '')
  const trimmed = raw.trim()
  if (!trimmed) return ''
  return INSERT_ALIASES[trimmed] ?? INSERT_ALIASES[trimmed.toLowerCase()] ?? trimmed
}

function inferInsertId(
  type: string | null | undefined,
  requested: string,
  params: Record<string, unknown>
): string {
  if (requested) return requested
  if (type === 'double_bubble_map') {
    const hasLeft = typeof params.left === 'string' && params.left.trim()
    const hasRight = typeof params.right === 'string' && params.right.trim()
    if (hasLeft || hasRight) return 'difference'
  }
  if (isMindMapDiagramType(type)) return 'child'
  const actions = diagramInsertActions(type)
  if (actions.length === 1) return actions[0]?.id ?? ''
  return ''
}

function claimedNodeIds(): Set<string> {
  const store = useDiagramSession()
  return new Set((store.data?.nodes ?? []).map((node) => node.id).filter(Boolean))
}

function createdNodes(before: Set<string>): Record<string, unknown> {
  const created = listWorkbuddyNodeViews().filter((node) => !before.has(node.id))
  return {
    created,
    node_id: created[0]?.id ?? null,
    node_ids: created.map((node) => node.id),
  }
}

function insertOk(before: Set<string>, extra?: Record<string, unknown>): WorkbuddyCommandResult {
  return ok({ ...createdNodes(before), ...extra })
}

function parentLookup(params: Record<string, unknown>): WorkbuddyCommandResult | null {
  const hasParentHint =
    typeof params.parent_id === 'string' ||
    typeof params.parentId === 'string' ||
    typeof params.parent === 'string' ||
    typeof params.node_id === 'string' ||
    typeof params.node === 'string'
  if (!hasParentHint) return null
  const lookup = lookupWorkbuddyNode(params)
  if (lookup.status === 'ambiguous') {
    return fail('node_ambiguous', ambiguousNodeMessage(lookup.candidates))
  }
  return null
}

function viewById(nodeId: string | undefined) {
  if (!nodeId) return undefined
  return listWorkbuddyNodeViews().find((node) => node.id === nodeId)
}

export function runWorkbuddyInsert(
  insertId: string,
  params: Record<string, unknown>
): WorkbuddyCommandResult {
  const store = useDiagramSession()
  const ambiguous = parentLookup(params)
  if (ambiguous) return ambiguous
  const parent = resolveWorkbuddyNode(params)
  if (parent) store.selectNodes([parent.id])
  const requested = requestedInsertId(insertId, params)
  const action = inferInsertId(store.type, requested, params)
  if (!action) {
    const allowed = diagramInsertActions(store.type).map((row) => row.id)
    return fail(
      'need_insert',
      `Pass insert as one of: ${allowed.join(', ')}. Double bubble also accepts left_difference / right_difference.`
    )
  }
  const ribbonAction =
    action === 'left_difference' || action === 'right_difference' ? 'difference' : action
  const allowed = diagramInsertActions(store.type).some((row) => row.id === ribbonAction)
  if (!allowed && ribbonAction !== 'child' && ribbonAction !== 'sibling') {
    return fail('unsupported_for_type')
  }
  const before = claimedNodeIds()

  if (isMindMapDiagramType(store.type)) {
    if (action === 'sibling') {
      const siblingId = parent?.id || store.selectedNodes[0]
      if (!siblingId) return fail('need_selection')
      const added = store.addMindMapSibling(siblingId, spokenText(params, '') || undefined)
      return added
        ? insertOk(before, { selected: store.selectedNodes[0] ?? null })
        : fail('insert_rejected')
    }
    const parentId = parent?.id || store.selectedNodes[0]
    if (!parentId || parentId === 'topic') {
      const added = store.addMindMapBranch(undefined, spokenText(params, '') || undefined)
      return added
        ? insertOk(before, { selected: store.selectedNodes[0] ?? null })
        : fail('insert_rejected')
    }
    const added = store.addMindMapChild(parentId, spokenText(params, '') || undefined)
    return added
      ? insertOk(before, { selected: store.selectedNodes[0] ?? null })
      : fail('insert_rejected')
  }

  if (store.type === 'tree_map') {
    if (action === 'leaf') {
      const hinted = parent?.id || store.selectedNodes[0]
      if (!hinted) return fail('need_selection')
      const hintedView = viewById(hinted)
      const categoryId =
        hintedView?.role === 'leaf' && hintedView.parent_id ? hintedView.parent_id : hinted
      if (viewById(categoryId)?.role !== 'category') {
        return fail('need_selection', 'Pass the category node_id as parent when inserting a leaf.')
      }
      const added = store.addTreeMapChild(categoryId, spokenText(params, '新项目'))
      return added ? insertOk(before) : fail('insert_rejected')
    }
    const added = store.addTreeMapCategory(spokenText(params, '新分类'))
    return added ? insertOk(before) : fail('insert_rejected')
  }

  if (store.type === 'brace_map') {
    const nodes = store.data?.nodes ?? []
    const connections = store.data?.connections ?? []
    const rootId = braceMapRootId(nodes, connections) || 'brace-whole'
    const parentId = parent?.id || store.selectedNodes[0] || rootId
    if (action === 'subpart') {
      const parentView = viewById(parentId)
      if (!parentView || parentView.role === 'whole' || parentView.role === 'dimension') {
        return fail('need_selection', 'Pass the part node_id as parent when inserting a subpart.')
      }
      const added = store.addBraceMapChildren(parentId, [spokenText(params, '子部分')])
      return added ? insertOk(before) : fail('insert_rejected')
    }
    const added = store.addBraceMapPart(parentId, spokenText(params, '部分'))
    return added ? insertOk(before) : fail('insert_rejected')
  }

  if (store.type === 'double_bubble_map') {
    if (action === 'difference' || action === 'left_difference' || action === 'right_difference') {
      const spoken = spokenText(params, '')
      let left: string
      let right: string
      if (action === 'left_difference') {
        left = spoken || (typeof params.left === 'string' ? params.left.trim() : '') || '不同点'
        right =
          (typeof params.right === 'string' && params.right.trim()) ||
          (typeof params.pair_text === 'string' && params.pair_text.trim()) ||
          '不同点'
      } else if (action === 'right_difference') {
        right = spoken || (typeof params.right === 'string' ? params.right.trim() : '') || '不同点'
        left =
          (typeof params.left === 'string' && params.left.trim()) ||
          (typeof params.pair_text === 'string' && params.pair_text.trim()) ||
          '不同点'
      } else {
        ;[left, right] = pairTexts(params, '不同点', '不同点')
      }
      const added = store.addDoubleBubbleMapNode('leftDiff', left, right)
      return added ? insertOk(before) : fail('insert_rejected')
    }
    const added = store.addDoubleBubbleMapNode('similarity', spokenText(params, '相同点'))
    return added ? insertOk(before) : fail('insert_rejected')
  }

  if (store.type === 'flow_map') {
    if (action === 'substep') {
      const hinted = parent?.id || store.selectedNodes[0]
      if (!hinted) return fail('need_selection')
      const hintedView = viewById(hinted)
      const stepId =
        hintedView?.role === 'substep' && hintedView.parent_id ? hintedView.parent_id : hinted
      const stepView = viewById(stepId)
      if (!stepView || stepView.role !== 'step') {
        return fail('need_selection', 'Pass the step node_id as parent when inserting a substep.')
      }
      const added = store.addFlowMapSubstep(
        stepView.text,
        spokenText(params, '子步骤'),
        stepView.index,
        stepView.id
      )
      return added ? insertOk(before) : fail('insert_rejected')
    }
    const added = store.addFlowMapStep(spokenText(params, '步骤'))
    return added ? insertOk(before) : fail('insert_rejected')
  }

  if (store.type === 'multi_flow_map') {
    const category = action === 'effect' ? 'effects' : 'causes'
    const node: MultiFlowInsertNode = {
      id: takeMultiFlowMapStableId(claimedIds()),
      text: spokenText(params, category === 'effects' ? '结果' : '原因'),
      type: 'flow',
      position: { x: 0, y: 0 },
      category,
    }
    store.addNode(node)
    return insertOk(before, { node_id: node.id })
  }

  if (store.type === 'circle_map' || store.type === 'bubble_map') {
    const id =
      store.type === 'circle_map'
        ? takeCircleMapStableId(claimedIds())
        : takeBubbleMapStableId(claimedIds())
    store.addNode({
      id,
      text: spokenText(params, store.type === 'circle_map' ? '联想' : '特征'),
      type: 'bubble',
      position: { x: 0, y: 0 },
    })
    return insertOk(before, { node_id: id })
  }

  if (store.type === 'bridge_map') {
    const [left, right] = pairTexts(params, '类比左', '类比右')
    const nodes = store.data?.nodes ?? []
    const pairNodes = nodes.filter((node) => typeof node.data?.pairIndex === 'number')
    let maxPairIndex = -1
    for (const node of pairNodes) {
      const pairIndex = node.data?.pairIndex
      if (typeof pairIndex === 'number' && pairIndex > maxPairIndex) maxPairIndex = pairIndex
    }
    const claimed = claimedIds()
    const leftId = takeBridgeMapStableId(claimed)
    claimed.add(leftId)
    const rightId = takeBridgeMapStableId(claimed)
    const pairIndex = maxPairIndex + 1
    store.addNode({
      id: leftId,
      text: left,
      type: 'branch',
      position: { x: 0, y: 0 },
      data: { pairIndex, position: 'left', diagramType: 'bridge_map' },
    })
    store.addNode({
      id: rightId,
      text: right,
      type: 'branch',
      position: { x: 0, y: 0 },
      data: { pairIndex, position: 'right', diagramType: 'bridge_map' },
    })
    return insertOk(before, { left_id: leftId, right_id: rightId })
  }

  if (store.type === 'concept_map') {
    const id = nextConceptId()
    store.addNode({
      id,
      text: spokenText(params, '概念'),
      type: 'branch',
      position: { x: 0, y: 0 },
    })
    return insertOk(before, { node_id: id })
  }

  return fail('unsupported_for_type')
}
