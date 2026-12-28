/**
 * Apply Kitty / voice WebSocket diagram_update payloads using the same Pinia store
 * primitives as the editor (Vue Flow nodes + diagram slice helpers).
 */
import {
  BRANCH_NODE_HEIGHT,
  DEFAULT_CENTER_Y,
  DEFAULT_NODE_WIDTH,
  DEFAULT_PADDING,
} from '@/composables/diagrams/layoutConfig'
import {
  type InsertLabel,
  type InsertLabelInput,
  diagramInsertLabel,
  insertLabelFields,
} from '@/diagramBilingual/insertLabel'
import { i18n } from '@/i18n'
import { useDiagramStore } from '@/stores/diagram'
import { recalculateCircleMapLayout } from '@/stores/specLoader'
import type { Connection, DiagramNode, DiagramType } from '@/types'
import {
  isBridgeMapPairNode,
  readBridgePairIndex,
  takeBridgeMapStableId,
} from '@/utils/bridgeMapIdentity'
import { takeBubbleMapStableId } from '@/utils/bubbleMapIdentity'
import { takeCircleMapStableId } from '@/utils/circleMapIdentity'
import { conceptMapRelationshipRows, isConceptMapLinkingPhrase } from '@/utils/conceptMapPersist'
import {
  isFlowMapStepNode,
  readFlowStepIndex,
  resolveFlowMapAliasId,
} from '@/utils/flowMapIdentity'
import { resolveMindMapIdentityId } from '@/utils/mindMapIdentityMigrate'
import {
  isLeftoverMindMapBranchId,
  isMindMapL1,
  mindMapNodeDepth,
  sortMindMapTopicChildIdsBySide,
} from '@/utils/mindMapLocation'
import { readMultiFlowRole, takeMultiFlowMapStableId } from '@/utils/multiFlowMapIdentity'
import { resolveThinkingMapAliasId } from '@/utils/thinkingMapIdentity'
import {
  isTreeMapCategoryNode,
  isTreeMapLeafNode,
  readTreeCategoryIndex,
  readTreeLeafIndex,
} from '@/utils/treeMapIdentity'

function normalizedDiagramType(storeType: DiagramType | null): string {
  if (!storeType) return ''
  return storeType === 'mind_map' ? 'mindmap' : storeType
}

/** Map common backend underscore ids to live Vue Flow ids. */
export function resolveVoiceNodeId(
  diagramType: string,
  rawId: string,
  nodes: DiagramNode[]
): string | null {
  if (!rawId) return null
  const mindmap = diagramType === 'mindmap' || diagramType === 'mind_map'
  if (nodes.some((n) => n.id === rawId)) {
    if (!(mindmap && isLeftoverMindMapBranchId(rawId))) return rawId
  }
  const byAlias = resolveMindMapIdentityId(rawId, nodes)
  if (byAlias && !(mindmap && isLeftoverMindMapBranchId(byAlias))) return byAlias
  const flowAlias = resolveFlowMapAliasId(rawId, nodes)
  if (flowAlias) return flowAlias
  const thinkingAlias = resolveThinkingMapAliasId(diagramType, rawId, nodes)
  if (thinkingAlias) return thinkingAlias

  const m = /^([a-zA-Z][\w-]*)_(\d+)$/.exec(rawId)
  if (!m) return null
  const [, prefix, idx] = m

  const candidates: string[] = []
  switch (diagramType) {
    case 'circle_map':
      if (prefix === 'context') candidates.push(`context-${idx}`)
      break
    case 'bubble_map':
      if (prefix === 'attribute' || prefix === 'bubble') candidates.push(`bubble-${idx}`)
      break
    case 'flow_map':
      if (prefix === 'step' || prefix === 'flow') {
        const byIndex = nodes.find(
          (n) => isFlowMapStepNode(n) && readFlowStepIndex(n) === Number(idx)
        )
        if (byIndex) return byIndex.id
        candidates.push(`flow-step-${idx}`)
      }
      break
    case 'multi_flow_map':
      if (prefix === 'cause') candidates.push(`cause-${idx}`)
      if (prefix === 'effect') candidates.push(`effect-${idx}`)
      if (prefix === 'step') candidates.push(`cause-${idx}`)
      break
    case 'brace_map':
      if (prefix === 'part') candidates.push(`brace-part-${idx}`)
      if (prefix === 'subpart') candidates.push(`brace-subpart-${idx}`)
      break
    case 'tree_map':
      if (prefix === 'item' || prefix === 'category')
        candidates.push(`tree-leaf-${idx}-0`, `tree-cat-${idx}`)
      break
    case 'double_bubble_map':
      if (prefix === 'similarity' || prefix === 'node') candidates.push(`similarity-${idx}`)
      if (prefix === 'left' || prefix === 'left_difference') candidates.push(`left-diff-${idx}`)
      if (prefix === 'right' || prefix === 'right_difference') candidates.push(`right-diff-${idx}`)
      break
    case 'concept_map':
      if (prefix === 'concept') candidates.push(`concept-${idx}`, `c${idx}`)
      break
    default:
      break
  }

  for (const c of candidates) {
    const resolved = resolveThinkingMapAliasId(diagramType, c, nodes)
    if (resolved) return resolved
    if (nodes.some((n) => n.id === c)) return c
  }
  return null
}

function topLevelMindmapBranchIds(nodes: DiagramNode[], connections: Connection[] = []): string[] {
  const topicConns = connections.filter((c) => c.source === 'topic')
  if (topicConns.length > 0) {
    const childIds = topicConns.map((c) => c.target).filter((id) => isMindMapL1(id, connections))
    return sortMindMapTopicChildIdsBySide(childIds, { nodes, connections })
  }
  const childIds = nodes
    .filter(
      (n) => n.id !== 'topic' && mindMapNodeDepth(n.id, { node: n, nodes, connections }) === 1
    )
    .map((n) => n.id)
  return sortMindMapTopicChildIdsBySide(childIds, { nodes })
}

function mindmapChildIdAt(
  store: ReturnType<typeof useDiagramStore>,
  parentBranchId: string,
  childIndex: number
): string | null {
  const conns = store.data?.connections?.filter((c) => c.source === parentBranchId) ?? []
  const targets = conns.map((c) => c.target)
  return targets[childIndex] ?? null
}

function conceptNodeIdByText(
  nodes: DiagramNode[],
  label: string,
  excludeIds = new Set<string>()
): string | null {
  const t0 = label.trim().toLowerCase()
  if (!t0) return null
  const hit = nodes.find(
    (n) =>
      !excludeIds.has(n.id) &&
      !isConceptMapLinkingPhrase(n) &&
      (n.text?.trim().toLowerCase() === t0 ||
        (typeof n.data?.label === 'string' && n.data.label.trim().toLowerCase() === t0))
  )
  return hit?.id ?? null
}

function braceMapBraceRootId(nodes: DiagramNode[], connections: Connection[]): string {
  const targetIds = new Set(connections.map((c) => c.target))
  const root =
    nodes.find((n) => n.type === 'topic')?.id ??
    nodes.find((n) => n.id === 'brace-whole')?.id ??
    nodes.find((n) => n.id !== undefined && !targetIds.has(n.id))?.id
  return root ?? 'brace-whole'
}

function braceMapOrderedPartIds(nodes: DiagramNode[], connections: Connection[]): string[] {
  const rootId = braceMapBraceRootId(nodes, connections)
  return connections
    .filter((c) => c.source === rootId)
    .map((c) => c.target)
    .filter((id) => id !== 'dimension-label')
}

function braceMapResolvePartParentId(
  nodes: DiagramNode[],
  orderedParts: string[],
  partIdx: number
): string | null {
  const ordered = orderedParts[partIdx]
  if (ordered && nodes.some((n) => n.id === ordered)) return ordered
  const legacyId = `brace-part-${partIdx}`
  const resolved = resolveThinkingMapAliasId('brace_map', legacyId, nodes)
  if (resolved) return resolved
  if (nodes.some((n) => n.id === legacyId)) return legacyId
  return ordered ?? null
}

function braceMapResolveChildIdByIndex(
  nodes: DiagramNode[],
  connections: Connection[],
  orderedParts: string[],
  partIdx: number,
  childIdx: number
): string | null {
  const parentId = braceMapResolvePartParentId(nodes, orderedParts, partIdx)
  if (!parentId) return null
  const childrenIds = connections.filter((c) => c.source === parentId).map((c) => c.target)
  const byOrder = childrenIds[childIdx]
  if (byOrder && nodes.some((n) => n.id === byOrder)) return byOrder
  const legacyId = `brace-subpart-${partIdx}-${childIdx}`
  const resolved = resolveThinkingMapAliasId('brace_map', legacyId, nodes)
  if (resolved) return resolved
  if (nodes.some((n) => n.id === legacyId)) return legacyId
  return null
}

function voiceFlowMapDefaultSubsteps(
  store: ReturnType<typeof useDiagramStore>
): [InsertLabel, InsertLabel] {
  const languages = store.data?.languages
  const stepCount = store.data?.nodes?.filter((n) => n.type === 'flow').length ?? 0
  const stepNum = stepCount + 1
  return [
    diagramInsertLabel(languages, 'canvas.toolbar.substepDefault1', { n: stepNum }),
    diagramInsertLabel(languages, 'canvas.toolbar.substepDefault2', { n: stepNum }),
  ]
}

function voiceAddBridgeMapAnalogyPair(
  store: ReturnType<typeof useDiagramStore>,
  leftText: string,
  rightText: InsertLabelInput
): boolean {
  const nodes = store.data?.nodes
  if (!nodes) return false
  const pairNodes = nodes.filter((n) => isBridgeMapPairNode(n))
  let maxPairIndex = -1
  for (const node of pairNodes) {
    const pi = readBridgePairIndex(node)
    if (pi > maxPairIndex) maxPairIndex = pi
  }
  const newPairIndex = maxPairIndex + 1
  const centerY = DEFAULT_CENTER_Y
  const verticalGap = 5
  const nodeWidth = DEFAULT_NODE_WIDTH
  const nodeHeight = BRANCH_NODE_HEIGHT
  const startX = DEFAULT_PADDING + 100 + 10

  let nextX = startX
  if (pairNodes.length > 0) {
    const rightmostX = pairNodes.reduce((mx, n) => Math.max(mx, n.position?.x ?? 0), 0)
    nextX = rightmostX + nodeWidth + 50
  }

  const claimed = new Set(nodes.map((n) => n.id).filter(Boolean))
  store.addNode({
    id: takeBridgeMapStableId(claimed),
    text: leftText,
    type: 'branch',
    position: { x: nextX, y: centerY - verticalGap - nodeHeight },
    data: { pairIndex: newPairIndex, position: 'left', diagramType: 'bridge_map' },
  })
  store.addNode({
    id: takeBridgeMapStableId(claimed),
    ...insertLabelFields(rightText),
    type: 'branch',
    position: { x: nextX, y: centerY + verticalGap },
    data: { pairIndex: newPairIndex, position: 'right', diagramType: 'bridge_map' },
  })
  store.pushHistory(i18n.global.t('canvas.toolbar.addAnalogyPairHistory'))
  return true
}

export function applyVoiceDiagramUpdateCenter(
  store: ReturnType<typeof useDiagramStore>,
  data: Record<string, unknown>
): boolean {
  const dt = normalizedDiagramType(store.type)
  if (!store.data?.nodes) return false

  let ok = false
  if (dt === 'double_bubble_map') {
    const left = data.left as string | undefined
    const right = data.right as string | undefined
    if (left && right) {
      if (store.updateNode('left-topic', { text: left })) ok = true
      if (store.updateNode('right-topic', { text: right })) ok = true
    }
  } else if (dt === 'flow_map') {
    const title = (data.title as string) || (data.new_text as string) || (data.text as string)
    if (title !== undefined && store.updateNode('flow-topic', { text: title })) ok = true
  } else if (dt === 'multi_flow_map') {
    const ev = (data.event as string) || (data.new_text as string) || (data.text as string)
    if (ev !== undefined && store.updateNode('event', { text: ev })) ok = true
  } else if (dt === 'brace_map') {
    const whole = (data.whole as string) || (data.new_text as string) || (data.text as string)
    if (whole !== undefined && store.updateNode('brace-whole', { text: whole })) ok = true
  } else if (dt === 'bridge_map') {
    const dimension =
      (data.dimension as string) || (data.new_text as string) || (data.text as string)
    if (dimension !== undefined && store.updateNode('dimension-label', { text: dimension })) {
      ok = true
    }
  } else if (dt === 'tree_map') {
    const main = (data.new_text as string) || (data.text as string) || (data.topic as string)
    if (main !== undefined && store.updateNode('tree-topic', { text: main })) ok = true
  } else if (dt === 'mindmap' || dt === 'mind_map') {
    const topic = (data.new_text as string) || (data.text as string)
    if (topic !== undefined && store.updateNode('topic', { text: topic })) ok = true
  } else {
    const newText = (data.new_text as string) || (data.text as string)
    if (newText !== undefined && store.updateNode('topic', { text: newText })) ok = true
  }

  if (ok) store.pushHistory('Update center via voice')
  return ok
}

export function applyVoiceDiagramAddNodes(
  store: ReturnType<typeof useDiagramStore>,
  payloads: unknown[]
): number {
  const dt = normalizedDiagramType(store.type)
  if (!store.data?.nodes) return 0

  let count = 0
  for (const raw of payloads) {
    if (typeof raw !== 'object' || raw === null) continue
    const p = raw as Record<string, unknown>
    const textRaw = p.text ?? p.new_text
    const text = typeof textRaw === 'string' ? textRaw : ''

    if (dt === 'mindmap' || dt === 'mind_map') {
      const branchIdx = typeof p.branch_index === 'number' ? p.branch_index : undefined
      const childIdx = typeof p.child_index === 'number' ? p.child_index : undefined
      const parentId = typeof p.parent_id === 'string' ? p.parent_id.trim() : ''
      const afterNodeId = typeof p.after_node_id === 'string' ? p.after_node_id.trim() : ''
      const insertIndex =
        typeof p.insert_index === 'number' && p.insert_index >= 0 ? p.insert_index : undefined
      const sideRaw = typeof p.side === 'string' ? p.side.trim().toLowerCase() : ''
      const explicitSide = sideRaw === 'left' || sideRaw === 'right' ? sideRaw : null
      const voiceAdd = { openInlineEdit: false }
      if (afterNodeId && text) {
        if (store.addMindMapSibling(afterNodeId, text, 'below', voiceAdd)) count++
      } else if (parentId !== '' && insertIndex !== undefined && text) {
        if (
          store.addMindMapSibling(parentId, text, 'below', {
            parentId,
            insertIndex,
            ...voiceAdd,
          })
        ) {
          count++
        }
      } else if (branchIdx !== undefined && childIdx !== undefined && text) {
        const parents = topLevelMindmapBranchIds(store.data.nodes, store.data.connections ?? [])
        const parentFromIndex = parents[branchIdx]
        if (parentFromIndex && store.addMindMapChild(parentFromIndex, text, voiceAdd)) count++
      } else if (parentId !== '' && text) {
        if (store.addMindMapChild(parentId, text, voiceAdd)) count++
      } else if (text) {
        if (store.addMindMapBranch(explicitSide, text, undefined, voiceAdd)) count++
      }
      continue
    }

    if (dt === 'flow_map') {
      const stepIdx = typeof p.step_index === 'number' ? p.step_index : undefined
      const subIdx = typeof p.substep_index === 'number' ? p.substep_index : undefined
      const suffix = voiceFlowMapDefaultSubsteps(store)
      if (stepIdx !== undefined && text) {
        const stepNode = store.data.nodes.find(
          (n) => isFlowMapStepNode(n) && readFlowStepIndex(n) === stepIdx
        )
        const stepLabel = stepNode?.text?.trim() ?? ''
        if (subIdx !== undefined) {
          if (stepLabel && store.addFlowMapSubstep(stepLabel, text, stepIdx, stepNode?.id)) count++
        } else if (store.addFlowMapStep(text, suffix)) {
          count++
        }
      } else if (text && store.addFlowMapStep(text, suffix)) {
        count++
      }
      continue
    }

    if (dt === 'tree_map') {
      const catIdx = typeof p.category_index === 'number' ? p.category_index : undefined
      const itemIdx = typeof p.item_index === 'number' ? p.item_index : undefined
      if (catIdx !== undefined && text) {
        const cat = store.data.nodes.find(
          (n) => isTreeMapCategoryNode(n) && readTreeCategoryIndex(n) === catIdx
        )
        if (itemIdx !== undefined) {
          if (cat?.id && store.addTreeMapChild(cat.id, text)) count++
        } else if (store.addTreeMapCategory(text)) count++
      } else if (text && store.addTreeMapCategory(text)) {
        count++
      }
      continue
    }

    if (dt === 'brace_map') {
      const partIdx = typeof p.part_index === 'number' ? p.part_index : undefined
      const subIdxRaw = p.subpart_index ?? p.substep_index
      const subIdx = typeof subIdxRaw === 'number' ? subIdxRaw : undefined
      const conns = store.data.connections ?? []
      const braceRoot = braceMapBraceRootId(store.data.nodes, conns)
      const orderedParts = braceMapOrderedPartIds(store.data.nodes, conns)
      if (partIdx !== undefined && subIdx !== undefined && text) {
        const parentId = braceMapResolvePartParentId(store.data.nodes, orderedParts, partIdx)
        if (parentId && store.addBraceMapPart(parentId, text)) count++
      } else if (partIdx !== undefined && text) {
        let parentId: string | null = null
        if (partIdx >= 0) {
          parentId = braceMapResolvePartParentId(store.data.nodes, orderedParts, partIdx)
        }
        const attachTo = parentId ?? braceRoot
        if (store.addBraceMapPart(attachTo, text)) count++
      } else if (text && store.addBraceMapPart(braceRoot, text)) {
        count++
      }
      continue
    }

    if (dt === 'double_bubble_map') {
      const cat = String(p.category ?? '')
      const hist = i18n.global.t('canvas.toolbar.addNodeHistory')
      if (cat === 'similarity' || cat === 'similarities') {
        if (store.addDoubleBubbleMapNode('similarity', text || '…')) {
          count++
          store.pushHistory(hist)
        }
      } else if (cat === 'left_difference' || cat === 'left_diff' || cat === 'left') {
        const rightT = typeof p.right === 'string' ? p.right : text
        if (store.addDoubleBubbleMapNode('leftDiff', text || '…', rightT)) {
          count++
          store.pushHistory(hist)
        }
      } else if (cat === 'right_difference' || cat === 'right_diff' || cat === 'right') {
        const leftT = typeof p.left === 'string' ? p.left : ''
        if (store.addDoubleBubbleMapNode('rightDiff', leftT || ' ', text || '…')) {
          count++
          store.pushHistory(hist)
        }
      } else if (text) {
        if (store.addDoubleBubbleMapNode('similarity', text)) {
          count++
          store.pushHistory(hist)
        }
      }
      continue
    }

    if (dt === 'circle_map' && text) {
      const claimed = new Set(store.data.nodes.map((n) => n.id).filter(Boolean))
      store.addNode({
        id: takeCircleMapStableId(claimed),
        text,
        type: 'bubble',
        position: { x: 0, y: 0 },
      })
      store.data.nodes = recalculateCircleMapLayout(store.data.nodes, store.nodeDimensions)
      count++
      store.pushHistory(i18n.global.t('canvas.toolbar.addNodeHistory'))
      continue
    }

    if (dt === 'multi_flow_map' && text) {
      const cat = String(p.category ?? '')
      const selected =
        typeof p.node_id === 'string' ? store.data.nodes.find((n) => n.id === p.node_id) : undefined
      const isEffect =
        cat === 'effect' ||
        cat === 'effects' ||
        readMultiFlowRole(selected ?? { id: String(p.node_id ?? '') }) === 'effect'
      const claimed = new Set(store.data.nodes.map((n) => n.id).filter(Boolean))
      store.addNode({
        id: takeMultiFlowMapStableId(claimed),
        text,
        type: 'flow',
        position: { x: 0, y: 0 },
        ...(isEffect ? { category: 'effects' } : { category: 'causes' }),
      } as DiagramNode & { category?: string })
      count++
      store.pushHistory(
        isEffect
          ? i18n.global.t('canvas.toolbar.addEffectHistory')
          : i18n.global.t('canvas.toolbar.addCauseHistory')
      )
      continue
    }

    if (dt === 'concept_map') {
      const fromL = typeof p.from === 'string' ? p.from : ''
      const toL = typeof p.to === 'string' ? p.to : ''
      const edgeLabel = typeof p.label === 'string' ? p.label : ''
      const nameRaw = typeof p.name === 'string' ? p.name : ''
      const conceptLabel = (text.trim() || nameRaw.trim()).trim()
      if (fromL.trim() && toL.trim()) {
        const exclude = new Set<string>()
        const sourceId = conceptNodeIdByText(store.data.nodes, fromL, exclude)
        if (sourceId) exclude.add(sourceId)
        const targetId = conceptNodeIdByText(store.data.nodes, toL, exclude)
        const relLabel =
          edgeLabel.trim() || String(i18n.global.t('canvas.diagram.relationshipPlaceholder'))
        if (sourceId && targetId && store.addConnection(sourceId, targetId, relLabel)) {
          count++
          store.pushHistory('Add relationship')
        }
      } else if (conceptLabel) {
        store.addNode({
          id: '',
          text: conceptLabel,
          type: 'branch',
          position: { x: 0, y: 0 },
        })
        count++
        store.pushHistory('Add concept')
      }
      continue
    }

    if (dt === 'bubble_map' && text) {
      const claimed = new Set(store.data.nodes.map((n) => n.id).filter(Boolean))
      store.addNode({
        id: takeBubbleMapStableId(claimed),
        text,
        type: 'bubble',
        position: { x: 0, y: 0 },
      })
      count++
      store.pushHistory(i18n.global.t('canvas.toolbar.addAttributeHistory'))
      continue
    }

    if (dt === 'bridge_map') {
      const labelL = (typeof p.left === 'string' ? p.left : '').trim()
      const labelR = (typeof p.right === 'string' ? p.right : '').trim()
      const body = text.trim()
      if (!labelL && !labelR && !body) continue
      const pairLeft = labelL || body || labelR
      const pairRight =
        labelR ||
        labelL ||
        body ||
        diagramInsertLabel(store.data?.languages, 'canvas.toolbar.newItemB')
      if (voiceAddBridgeMapAnalogyPair(store, pairLeft, pairRight)) count++
      continue
    }
  }

  return count
}

export function applyVoiceDiagramUpdateNodes(
  store: ReturnType<typeof useDiagramStore>,
  updates: unknown[]
): number {
  const dt = normalizedDiagramType(store.type)
  if (!store.data?.nodes) return 0

  let nOk = 0
  for (const raw of updates) {
    if (typeof raw !== 'object' || raw === null) continue
    const o = raw as Record<string, unknown>
    const rawId = (o.node_id as string) || (o.id as string)
    const text = (o.text as string) ?? (o.new_text as string)
    if (!rawId || text === undefined) continue
    const resolved =
      resolveVoiceNodeId(dt, rawId, store.data.nodes) ??
      resolveVoiceNodeId(dt, String(rawId), store.data.nodes)
    const id = resolved ?? rawId
    if (store.updateNode(id, { text })) nOk++
  }
  if (nOk > 0) store.pushHistory(`Update ${nOk} node(s) via voice`)
  return nOk
}

export function applyVoiceDiagramRemoveNodes(
  store: ReturnType<typeof useDiagramStore>,
  payload: unknown[]
): number {
  const dt = normalizedDiagramType(store.type)
  if (!store.data?.nodes) return 0

  let removed = 0
  let removedNeedHistory = 0

  for (const raw of payload) {
    if (typeof raw === 'number') continue

    if (typeof raw === 'object' && raw !== null) {
      const o = raw as Record<string, unknown>

      if (dt === 'concept_map' && typeof o.relationship_index === 'number') {
        const idx = o.relationship_index
        const rows = conceptMapRelationshipRows({
          nodes: store.data.nodes,
          connections: store.data.connections ?? [],
        })
        const phraseId = rows[idx]?.phrase_id
        if (phraseId && store.removeNode(phraseId)) {
          removed++
          removedNeedHistory++
        }
        continue
      }

      if (
        dt === 'tree_map' &&
        typeof o.category_index === 'number' &&
        typeof o.item_index === 'number'
      ) {
        const leaf = store.data.nodes.find(
          (n) =>
            isTreeMapLeafNode(n) &&
            readTreeCategoryIndex(n) === o.category_index &&
            readTreeLeafIndex(n) === o.item_index
        )
        if (leaf) removed += store.removeTreeMapNodes([leaf.id])
        continue
      }

      if (dt === 'brace_map' && typeof o.part_index === 'number') {
        const conns = store.data.connections ?? []
        const orderedParts = braceMapOrderedPartIds(store.data.nodes, conns)
        const pi = o.part_index
        const si = typeof o.subpart_index === 'number' ? o.subpart_index : null
        let removeId: string | null
        if (si !== null) {
          removeId = braceMapResolveChildIdByIndex(store.data.nodes, conns, orderedParts, pi, si)
        } else {
          removeId = braceMapResolvePartParentId(store.data.nodes, orderedParts, pi)
        }
        if (!removeId) {
          const leftover = si !== null ? `brace-subpart-${pi}-${si}` : `brace-part-${pi}`
          removeId = resolveThinkingMapAliasId('brace_map', leftover, store.data.nodes)
        }
        if (!removeId) continue
        const nRemoved = store.removeBraceMapNodes([removeId])
        removed += nRemoved
        removedNeedHistory += nRemoved
        continue
      }

      if (
        (dt === 'mindmap' || dt === 'mind_map') &&
        typeof o.branch_index === 'number' &&
        typeof o.child_index === 'number'
      ) {
        const parents = topLevelMindmapBranchIds(store.data.nodes, store.data.connections ?? [])
        const pid = parents[o.branch_index]
        if (pid) {
          const cid = mindmapChildIdAt(store, pid, o.child_index)
          if (cid) removed += store.removeMindMapNodes([cid])
        }
        continue
      }
    }

    const rawId =
      typeof raw === 'string'
        ? raw
        : typeof raw === 'object' && raw !== null
          ? ((raw as Record<string, unknown>).node_id as string) ||
            ((raw as Record<string, unknown>).id as string)
          : null
    if (!rawId) continue

    const resolved = resolveVoiceNodeId(dt, rawId, store.data.nodes) ?? rawId

    if (dt === 'mindmap' || dt === 'mind_map') {
      removed += store.removeMindMapNodes([resolved])
      continue
    }
    if (dt === 'tree_map') {
      removed += store.removeTreeMapNodes([resolved])
      continue
    }
    if (dt === 'brace_map') {
      const nRemoved = store.removeBraceMapNodes([resolved])
      removed += nRemoved
      removedNeedHistory += nRemoved
      continue
    }
    if (dt === 'double_bubble_map') {
      const outcome = store.removeDoubleBubbleMapNodes([resolved])
      removed += outcome.deleted
      removedNeedHistory += outcome.deleted
      continue
    }

    if (store.removeNode(resolved)) {
      removed++
      removedNeedHistory++
      if (dt === 'circle_map') {
        store.data.nodes = recalculateCircleMapLayout(store.data.nodes, store.nodeDimensions)
      }
    }
  }

  if (removedNeedHistory > 0) {
    store.pushHistory(`Voice delete (${removedNeedHistory})`)
  }
  return removed
}
