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

import { resolveWorkbuddyNode } from './workbuddyCanvasLookup'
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

function defaultInsertId(type: string | null | undefined, requested: string): string {
  if (requested && requested !== 'child') return requested
  const first = diagramInsertActions(type)[0]?.id
  return first || requested || 'child'
}

export function runWorkbuddyInsert(
  insertId: string,
  params: Record<string, unknown>
): WorkbuddyCommandResult {
  const store = useDiagramSession()
  const parent = resolveWorkbuddyNode(params)
  if (parent) store.selectNodes([parent.id])
  const action = defaultInsertId(store.type, insertId)
  const allowed = diagramInsertActions(store.type).some((row) => row.id === action)
  if (!allowed && action !== 'child' && action !== 'sibling') {
    return fail('unsupported_for_type')
  }

  if (isMindMapDiagramType(store.type)) {
    if (action === 'sibling') {
      const siblingId = parent?.id || store.selectedNodes[0]
      if (!siblingId) return fail('need_selection')
      const added = store.addMindMapSibling(siblingId, spokenText(params, '') || undefined)
      return added ? ok({ selected: store.selectedNodes[0] ?? null }) : fail('insert_rejected')
    }
    const parentId = parent?.id || store.selectedNodes[0]
    if (!parentId || parentId === 'topic') {
      const added = store.addMindMapBranch(undefined, spokenText(params, '') || undefined)
      return added ? ok({ selected: store.selectedNodes[0] ?? null }) : fail('insert_rejected')
    }
    const added = store.addMindMapChild(parentId, spokenText(params, '') || undefined)
    return added ? ok({ selected: store.selectedNodes[0] ?? null }) : fail('insert_rejected')
  }

  if (store.type === 'tree_map') {
    if (action === 'leaf') {
      const categoryId = parent?.id || store.selectedNodes[0]
      if (!categoryId) return fail('need_selection')
      const added = store.addTreeMapChild(categoryId, spokenText(params, '新项目'))
      return added ? ok() : fail('insert_rejected')
    }
    const added = store.addTreeMapCategory(spokenText(params, '新分类'))
    return added ? ok() : fail('insert_rejected')
  }

  if (store.type === 'brace_map') {
    const nodes = store.data?.nodes ?? []
    const connections = store.data?.connections ?? []
    const rootId = braceMapRootId(nodes, connections) || 'topic'
    const parentId = parent?.id || store.selectedNodes[0] || rootId
    if (action === 'subpart') {
      const added = store.addBraceMapChildren(parentId, [spokenText(params, '子部分')])
      return added ? ok() : fail('insert_rejected')
    }
    const added = store.addBraceMapPart(parentId, spokenText(params, '部分'))
    return added ? ok() : fail('insert_rejected')
  }

  if (store.type === 'double_bubble_map') {
    if (action === 'difference') {
      const [left, right] = pairTexts(params, '不同点', '不同点')
      const added = store.addDoubleBubbleMapNode('leftDiff', left, right)
      return added ? ok() : fail('insert_rejected')
    }
    const added = store.addDoubleBubbleMapNode('similarity', spokenText(params, '相同点'))
    return added ? ok() : fail('insert_rejected')
  }

  if (store.type === 'flow_map') {
    if (action === 'substep') {
      const step =
        parent?.text || store.data?.nodes?.find((node) => node.id === store.selectedNodes[0])?.text
      if (!step) return fail('need_selection')
      const added = store.addFlowMapSubstep(step, spokenText(params, '子步骤'))
      return added ? ok() : fail('insert_rejected')
    }
    const added = store.addFlowMapStep(spokenText(params, '步骤'))
    return added ? ok() : fail('insert_rejected')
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
    return ok({ node_id: node.id })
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
    return ok({ node_id: id })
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
    return ok({ left_id: leftId, right_id: rightId })
  }

  if (store.type === 'concept_map') {
    const id = nextConceptId()
    store.addNode({
      id,
      text: spokenText(params, '概念'),
      type: 'branch',
      position: { x: 0, y: 0 },
    })
    return ok({ node_id: id })
  }

  return fail('unsupported_for_type')
}
