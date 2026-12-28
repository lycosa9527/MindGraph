/**
 * Expert Skeleton Concept Map (专家骨架图) workflow for Novak concept maps.
 *
 * Given a full concept map, keeps ONLY:
 *   - Focus Question banner
 *   - Level-0 Root concept
 *   - Level-1 branch anchor concepts (plus the linking phrases & edges from Root -> Level 1)
 *
 * All deeper (Level 2+) concept nodes are extracted into branch-grouped tabs whose
 * headers match the retained Level-1 nodes left-to-right, displayed in an AI-Brainstorm-style
 * left concept palette for drag-and-drop or click-to-add practice.
 */
import { nextTick, ref } from 'vue'

import { eventBus } from '@/composables/core/useEventBus'
import {
  findConceptMapFocusQuestionNode,
  isNonFocusConceptNode,
} from '@/composables/novakConceptMap/useHanddrawnConceptMap'
import { DEFAULT_MIND_MAP_THEME_ID } from '@/config/mindMapThemes'
import type { DiagramSession } from '@/stores/diagram/createDiagramSession'
import type { Connection, DiagramData, DiagramNode } from '@/types'

export interface ExpertSkeletonConceptItem {
  id: string
  originalNodeId: string
  text: string
  level: number
  branchId: string
}

export interface ExpertSkeletonBranch {
  /** Matches the retained Level-1 concept node id on canvas. */
  id: string
  /** Matches the retained Level-1 concept node label (e.g. "场与力的分析"). */
  name: string
  branchGroup: string | null
  items: ExpertSkeletonConceptItem[]
}

export interface ExpertSkeletonExtraction {
  focusNode: DiagramNode | undefined
  rootNode: DiagramNode
  level1Nodes: DiagramNode[]
  skeletonData: DiagramData
  branches: ExpertSkeletonBranch[]
  totalExtractedConcepts: number
}

export type ExpertSkeletonStartResult =
  | { ok: true; branchCount: number; conceptCount: number }
  | { ok: false; reason: 'not_concept_map' | 'insufficient_depth' }

function readNodeLevel(node: DiagramNode): number | null {
  const raw = (node.data as { level?: unknown } | undefined)?.level
  if (typeof raw === 'number' && Number.isFinite(raw)) return raw
  return null
}

function readNodeBranchGroup(node: DiagramNode): string | null {
  const raw = (node.data as { branchGroup?: unknown } | undefined)?.branchGroup
  if (typeof raw === 'string' && raw.trim() && raw.trim() !== 'root') {
    return raw.trim()
  }
  return null
}

function readNodeRole(node: DiagramNode): string | null {
  const raw = (node.data as { novakRole?: unknown } | undefined)?.novakRole
  return typeof raw === 'string' && raw.trim() ? raw.trim() : null
}

function isCrossLinkPhrase(node: DiagramNode | undefined): boolean {
  if (!node) return false
  return Boolean((node.data as { isCrossLink?: unknown } | undefined)?.isCrossLink)
}

function cloneData<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T
}

interface ConceptEdgeMeta {
  from: string
  to: string
  linkingPhraseId: string | null
  isCrossLink: boolean
}

function buildConceptAdjacency(
  conceptIds: ReadonlySet<string>,
  nodesById: ReadonlyMap<string, DiagramNode>,
  connections: readonly Connection[]
): ConceptEdgeMeta[] {
  const edges: ConceptEdgeMeta[] = []
  const incomingByLp = new Map<string, string[]>()
  const outgoingByLp = new Map<string, string[]>()

  for (const conn of connections) {
    const src = conn.source
    const tgt = conn.target
    if (!src || !tgt || src === tgt) continue
    const srcNode = nodesById.get(src)
    const tgtNode = nodesById.get(tgt)
    if (!srcNode || !tgtNode) continue

    if (conceptIds.has(src) && conceptIds.has(tgt)) {
      edges.push({
        from: src,
        to: tgt,
        linkingPhraseId: null,
        isCrossLink: false,
      })
      continue
    }

    if (conceptIds.has(src) && tgtNode.type === 'linking_phrase') {
      const list = incomingByLp.get(tgt) ?? []
      list.push(src)
      incomingByLp.set(tgt, list)
    } else if (srcNode.type === 'linking_phrase' && conceptIds.has(tgt)) {
      const list = outgoingByLp.get(src) ?? []
      list.push(tgt)
      outgoingByLp.set(src, list)
    }
  }

  for (const [lpId, srcs] of incomingByLp.entries()) {
    const tgts = outgoingByLp.get(lpId)
    if (!tgts || tgts.length === 0) continue
    const lpCross = isCrossLinkPhrase(nodesById.get(lpId))
    for (const s of srcs) {
      for (const t of tgts) {
        if (s === t) continue
        edges.push({
          from: s,
          to: t,
          linkingPhraseId: lpId,
          isCrossLink: lpCross,
        })
      }
    }
  }

  return edges
}

/**
 * Pure deterministic extractor: decomposes a full Novak concept map into:
 * 1. `skeletonData` containing only Focus Question + Root (L0) + Level-1 nodes + Root->L1 links.
 * 2. `branches` grouping all remaining Level 2+ concept nodes under their exact Level-1 branch.
 */
export function extractExpertSkeletonFromData(data: DiagramData): ExpertSkeletonExtraction | null {
  const nodes = data.nodes ?? []
  const connections = data.connections ?? []
  if (nodes.length === 0) return null

  const focusNode = findConceptMapFocusQuestionNode(nodes)
  const focusId = focusNode?.id ?? null
  const conceptNodes = nodes.filter((node) => isNonFocusConceptNode(node, focusId))
  if (conceptNodes.length < 3) return null

  const nodesById = new Map(nodes.map((node) => [node.id, node]))
  const conceptIds = new Set(conceptNodes.map((node) => node.id))
  const conceptEdges = buildConceptAdjacency(conceptIds, nodesById, connections)

  const inDegree = new Map<string, number>()
  const outDegree = new Map<string, number>()
  for (const id of conceptIds) {
    inDegree.set(id, 0)
    outDegree.set(id, 0)
  }
  for (const edge of conceptEdges) {
    if (edge.isCrossLink) continue
    outDegree.set(edge.from, (outDegree.get(edge.from) ?? 0) + 1)
    inDegree.set(edge.to, (inDegree.get(edge.to) ?? 0) + 1)
  }

  // 1. Identify Root Concept (Level 0)
  let rootNode =
    conceptNodes.find((node) => readNodeRole(node) === 'root' || readNodeLevel(node) === 0) ??
    undefined
  if (!rootNode) {
    const zeroIn = conceptNodes.filter((node) => (inDegree.get(node.id) ?? 0) === 0)
    const pool = zeroIn.length > 0 ? zeroIn : conceptNodes
    rootNode = [...pool].sort((a, b) => {
      const outDiff = (outDegree.get(b.id) ?? 0) - (outDegree.get(a.id) ?? 0)
      if (outDiff !== 0) return outDiff
      return (a.position?.y ?? 0) - (b.position?.y ?? 0)
    })[0]
  }
  if (!rootNode) return null

  // 2. Identify Level-1 Concept Nodes (direct children of root / explicit level === 1)
  const directChildrenOfRoot = new Set<string>()
  for (const edge of conceptEdges) {
    if (edge.from === rootNode.id && edge.to !== rootNode.id) {
      directChildrenOfRoot.add(edge.to)
    }
  }

  const hasExplicitLevels = conceptNodes.some((node) => {
    const lvl = readNodeLevel(node)
    return lvl !== null && lvl >= 1
  })

  const level1Set = new Set<string>()
  for (const node of conceptNodes) {
    if (node.id === rootNode.id) continue
    const lvl = readNodeLevel(node)
    if (hasExplicitLevels) {
      if (lvl === 1 || (lvl === null && directChildrenOfRoot.has(node.id))) {
        level1Set.add(node.id)
      }
    } else if (directChildrenOfRoot.has(node.id)) {
      level1Set.add(node.id)
    }
  }

  // Fallback if explicit levels had no level===1 nodes
  if (level1Set.size === 0) {
    for (const id of directChildrenOfRoot) {
      level1Set.add(id)
    }
  }
  if (level1Set.size === 0) return null

  const level1Nodes = conceptNodes
    .filter((node) => level1Set.has(node.id))
    .sort((a, b) => {
      const dx = (a.position?.x ?? 0) - (b.position?.x ?? 0)
      if (Math.abs(dx) > 1) return dx
      return (a.position?.y ?? 0) - (b.position?.y ?? 0)
    })

  // 3. Remaining deeper (Level 2+) concept nodes to extract into left panel
  const keptCoreIds = new Set<string>([rootNode.id, ...level1Nodes.map((n) => n.id)])
  if (focusNode) keptCoreIds.add(focusNode.id)

  const remainingConcepts = conceptNodes.filter((node) => !keptCoreIds.has(node.id))
  if (remainingConcepts.length === 0) return null

  // 4. Retain linking phrases bridging Root -> Level-1 nodes
  const keptLpIds = new Set<string>()
  for (const edge of conceptEdges) {
    if (edge.from === rootNode.id && level1Set.has(edge.to) && edge.linkingPhraseId) {
      keptLpIds.add(edge.linkingPhraseId)
    }
  }

  const keptNodeIds = new Set<string>([...keptCoreIds, ...keptLpIds])
  const skeletonNodes = cloneData(nodes.filter((node) => keptNodeIds.has(node.id)))
  const skeletonConnections = cloneData(
    connections.filter((conn) => keptNodeIds.has(conn.source) && keptNodeIds.has(conn.target))
  )

  const activeThemeId = data._mindmap_theme ?? DEFAULT_MIND_MAP_THEME_ID
  const skeletonData: DiagramData = {
    type: 'concept_map',
    nodes: skeletonNodes,
    connections: skeletonConnections,
    focus_question: data.focus_question ?? '',
    _mindmap_theme: activeThemeId,
    ...(data.languages ? { languages: cloneData(data.languages) } : {}),
    ...(data.metadata ? { metadata: cloneData(data.metadata) } : {}),
    ...(data.novak_meta ? { novak_meta: cloneData(data.novak_meta) } : {}),
    is_learning_sheet: false,
    isLearningSheet: false,
  }

  // 5. Assign every remaining concept node to its exact Level-1 branch
  // Tier 1: exact `branchGroup` match with a Level-1 node
  const l1IdByBranchGroup = new Map<string, string>()
  for (const l1 of level1Nodes) {
    const group = readNodeBranchGroup(l1)
    if (group && !l1IdByBranchGroup.has(group)) {
      l1IdByBranchGroup.set(group, l1.id)
    }
  }

  // Tier 2: multi-source downward backbone BFS from Level-1 nodes (ignoring cross-links)
  const backboneOut = new Map<string, string[]>()
  for (const edge of conceptEdges) {
    if (edge.isCrossLink) continue
    if (edge.from === rootNode.id || edge.to === rootNode.id) continue
    const fromNode = nodesById.get(edge.from)
    const toNode = nodesById.get(edge.to)
    const fromLevel = fromNode ? readNodeLevel(fromNode) : null
    const toLevel = toNode ? readNodeLevel(toNode) : null
    if (fromLevel !== null && toLevel !== null && fromLevel >= toLevel) continue
    const list = backboneOut.get(edge.from) ?? []
    list.push(edge.to)
    backboneOut.set(edge.from, list)
  }

  const bfsAssignedBranch = new Map<string, string>()
  const queue: Array<{ nodeId: string; branchId: string }> = level1Nodes.map((l1) => ({
    nodeId: l1.id,
    branchId: l1.id,
  }))
  for (const l1 of level1Nodes) {
    bfsAssignedBranch.set(l1.id, l1.id)
  }
  while (queue.length > 0) {
    const current = queue.shift()
    if (!current) break
    for (const nextId of backboneOut.get(current.nodeId) ?? []) {
      if (bfsAssignedBranch.has(nextId)) continue
      bfsAssignedBranch.set(nextId, current.branchId)
      queue.push({ nodeId: nextId, branchId: current.branchId })
    }
  }

  // Assign each remaining concept cleanly (Tier 1 -> Tier 2 -> Tier 3 horizontal proximity)
  const itemsByBranchId = new Map<string, DiagramNode[]>()
  for (const l1 of level1Nodes) {
    itemsByBranchId.set(l1.id, [])
  }

  for (const concept of remainingConcepts) {
    const group = readNodeBranchGroup(concept)
    let assignedBranchId: string | undefined = group ? l1IdByBranchGroup.get(group) : undefined
    if (!assignedBranchId) {
      assignedBranchId = bfsAssignedBranch.get(concept.id)
    }
    if (!assignedBranchId) {
      const cx = concept.position?.x ?? 0
      assignedBranchId = level1Nodes.reduce((nearest, candidate) => {
        const bestDist = Math.abs((nearest.position?.x ?? 0) - cx)
        const candDist = Math.abs((candidate.position?.x ?? 0) - cx)
        return candDist < bestDist ? candidate : nearest
      }).id
    }
    const bucket = itemsByBranchId.get(assignedBranchId)
    if (bucket) {
      bucket.push(concept)
    }
  }

  const branches: ExpertSkeletonBranch[] = level1Nodes.map((l1) => {
    const rawItems = itemsByBranchId.get(l1.id) ?? []
    const sorted = [...rawItems].sort((a, b) => {
      const la = readNodeLevel(a)
      const lb = readNodeLevel(b)
      if (la !== null && lb !== null) {
        if (la !== lb) return la - lb
        return (a.position?.x ?? 0) - (b.position?.x ?? 0)
      }
      const dy = (a.position?.y ?? 0) - (b.position?.y ?? 0)
      if (Math.abs(dy) > 40) return dy
      return (a.position?.x ?? 0) - (b.position?.x ?? 0)
    })

    const seenTexts = new Set<string>()
    const items: ExpertSkeletonConceptItem[] = []
    for (const node of sorted) {
      const label = (node.text ?? '').trim()
      if (!label) continue
      const norm = label.toLowerCase()
      if (seenTexts.has(norm)) continue
      seenTexts.add(norm)
      items.push({
        id: `skeleton-item-${l1.id}-${node.id}`,
        originalNodeId: node.id,
        text: label,
        level: readNodeLevel(node) ?? 2,
        branchId: l1.id,
      })
    }

    return {
      id: l1.id,
      name: (l1.text ?? '').trim() || l1.id,
      branchGroup: readNodeBranchGroup(l1),
      items,
    }
  })

  const totalExtractedConcepts = branches.reduce((sum, branch) => sum + branch.items.length, 0)
  if (totalExtractedConcepts === 0) return null

  return {
    focusNode,
    rootNode,
    level1Nodes,
    skeletonData,
    branches,
    totalExtractedConcepts,
  }
}

// ── Shared reactive Expert Skeleton panel session ─────────────────────────────

const isPanelOpen = ref(false)
const skeletonBranches = ref<ExpertSkeletonBranch[]>([])
const activeBranchId = ref<string>('')
const originalFullDataSnapshot = ref<DiagramData | null>(null)

export function closeExpertSkeletonPanel(): void {
  isPanelOpen.value = false
}

export function resetExpertSkeletonSession(): void {
  isPanelOpen.value = false
  skeletonBranches.value = []
  activeBranchId.value = ''
  originalFullDataSnapshot.value = null
}

export function setExpertSkeletonActiveBranch(branchId: string): void {
  if (skeletonBranches.value.some((b) => b.id === branchId)) {
    activeBranchId.value = branchId
  }
}

export function useExpertSkeletonMap() {
  return {
    isOpen: isPanelOpen,
    branches: skeletonBranches,
    activeBranchId,
    originalSnapshot: originalFullDataSnapshot,
    setActiveBranch: setExpertSkeletonActiveBranch,
    closePanel: closeExpertSkeletonPanel,
    resetSession: resetExpertSkeletonSession,
  }
}

/**
 * Converts the current full concept map into an Expert Skeleton Map on the canvas
 * (retaining Focus Question + Root + Level-1 nodes + Root->L1 links) and opens
 * the left-side concept palette grouped by each retained Level-1 direction.
 */
export function startExpertSkeletonMap(diagramStore: DiagramSession): ExpertSkeletonStartResult {
  if (diagramStore.type !== 'concept_map' || !diagramStore.data) {
    return { ok: false, reason: 'not_concept_map' }
  }

  const extraction = extractExpertSkeletonFromData(diagramStore.data)
  if (!extraction) {
    return { ok: false, reason: 'insufficient_depth' }
  }

  originalFullDataSnapshot.value = cloneData(diagramStore.data)
  diagramStore.seedHistoryBaselineIfEmpty()
  diagramStore.setLearningSheetShowAnswers(false)
  diagramStore.clearLearningSheetPreservation()

  diagramStore.updateDiagram({ type: 'concept_map', data: extraction.skeletonData })
  diagramStore.setLearningSheetMode(false)
  diagramStore.clearSelection()
  diagramStore.clearNodeDimensions()
  diagramStore.pushHistory('Apply expert skeleton map')

  skeletonBranches.value = extraction.branches
  activeBranchId.value = extraction.branches[0]?.id ?? ''
  isPanelOpen.value = true

  const fitNodeIds = extraction.skeletonData.nodes.map((node) => node.id)
  void nextTick(() => {
    eventBus.emit('view:fit_to_nodes_requested', {
      nodeIds: fitNodeIds,
      animate: true,
      duration: 320,
      maxZoom: 1.25,
      padding: 0.24,
      topRatio: 0.14,
      userInitiated: true,
    })
  })

  return {
    ok: true,
    branchCount: extraction.branches.length,
    conceptCount: extraction.totalExtractedConcepts,
  }
}

/**
 * Places selected concept items from a branch tab onto the canvas directly beneath
 * that branch's Level-1 node in a clean, non-overlapping row.
 */
export function addSkeletonConceptsToCanvas(
  diagramStore: DiagramSession,
  branchId: string,
  items: readonly ExpertSkeletonConceptItem[]
): string[] {
  if (diagramStore.type !== 'concept_map' || !diagramStore.data?.nodes || items.length === 0) {
    return []
  }

  const nodes = diagramStore.data.nodes
  const anchorNode = nodes.find((node) => node.id === branchId)
  const baseX = anchorNode?.position?.x ?? 360
  const baseY = (anchorNode?.position?.y ?? 200) + 120

  // Shift downward if nodes already occupy the target row beneath this branch anchor.
  const existingNearX = nodes.filter(
    (node) =>
      node.type !== 'linking_phrase' &&
      node.id !== branchId &&
      Math.abs((node.position?.x ?? 0) - baseX) < 220 &&
      (node.position?.y ?? 0) >= baseY - 24
  )
  const startY =
    existingNearX.length > 0
      ? Math.max(...existingNearX.map((node) => node.position?.y ?? baseY)) + 74
      : baseY

  const createdIds: string[] = []
  const spacingX = 164
  const rowStartX = Math.round(baseX - ((items.length - 1) * spacingX) / 2)

  items.forEach((item, index) => {
    const col = index % 3
    const row = Math.floor(index / 3)
    const x = rowStartX + col * spacingX
    const y = startY + row * 74
    diagramStore.addNode({
      id: '',
      text: item.text,
      type: 'branch',
      position: { x, y },
    })
    const latestNodes = diagramStore.data?.nodes ?? []
    const newId = latestNodes[latestNodes.length - 1]?.id
    if (newId) {
      createdIds.push(newId)
    }
  })

  if (createdIds.length > 0) {
    diagramStore.pushHistory('Add concepts from expert skeleton')
    diagramStore.selectNodes(createdIds[createdIds.length - 1])
  }
  return createdIds
}

/** Restores the full original concept map captured before entering Expert Skeleton mode. */
export function restoreFullMapFromExpertSkeleton(diagramStore: DiagramSession): boolean {
  const snapshot = originalFullDataSnapshot.value
  if (!snapshot || diagramStore.type !== 'concept_map') {
    return false
  }
  diagramStore.updateDiagram({ type: 'concept_map', data: cloneData(snapshot) })
  diagramStore.clearSelection()
  diagramStore.clearNodeDimensions()
  diagramStore.pushHistory('Restore full concept map from expert skeleton')
  resetExpertSkeletonSession()

  void nextTick(() => {
    eventBus.emit('view:fit_to_canvas_requested', { animate: true, userInitiated: true })
  })
  return true
}

/**
 * Exits Expert Skeleton mode cleanly, restoring the complete original concept map
 * whenever a pre-skeleton snapshot is available.
 */
export function exitExpertSkeletonMap(diagramStore: DiagramSession): boolean {
  const restored = restoreFullMapFromExpertSkeleton(diagramStore)
  if (!restored) {
    resetExpertSkeletonSession()
  }
  return restored
}
