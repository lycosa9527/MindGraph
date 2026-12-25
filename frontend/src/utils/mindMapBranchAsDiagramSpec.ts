/**
 * Build a standalone mind-map spec from one branch (or the topic) so the
 * subtree can be saved as its own library diagram.
 *
 * The new diagram uses the default rainbow template. Node colors from the
 * source map are not copied: every descendant of one branch shares that
 * branch's color, so promoting it would paint the whole new map one shade.
 */
import { DEFAULT_MIND_MAP_DIAGRAM_STYLE_ID } from '@/config/mindMapDiagramStyles'
import { syncMindMapConnectionStrokeColorsForCanvasMode } from '@/config/mindMapGeometry'
import { DEFAULT_MIND_MAP_THEME_ID } from '@/config/mindMapThemes'
import { applyRainbowMindMapColors } from '@/config/mindMapVibrantThemes'
import { findNodeIdByPathKey } from '@/stores/diagram/mindMapStylePreservation'
import {
  findBranchByNodeId,
  loadSpecForDiagramType,
  nodesAndConnectionsToMindMapSpec,
} from '@/stores/specLoader'
import { isLearningSheetBlankedNode } from '@/stores/specLoader/mindMapLearningSheet'
import { LEARNING_SHEET_BLANK_TEXT } from '@/stores/specLoader/utils'
import type {
  Connection,
  DiagramData,
  DiagramNode,
  MindMapAdornmentsByPath,
  MindMapSummarySpec,
} from '@/types'
import { cloneDiagramSpecJson } from '@/utils/cloneDiagramSpecJson'
import { withMindMapAssociationHandles } from '@/utils/mindMapAssociationLine'
import { MINDMAP_LEGACY_ID_DATA_KEY } from '@/utils/mindMapIdentityMigrate'
import {
  MINDMAP_TOPIC_ID,
  buildMindMapTreeChildrenMap,
  isLeftoverMindMapBranchId,
  isMindMapAssociationConnection,
  isMindMapBranchNode,
  isMindMapTopicId,
  mindMapLocationPathKey,
} from '@/utils/mindMapLocation'
import { findNodeIdByMindMapUid, readMindMapNodeUid } from '@/utils/mindMapNodeUid'
import { isMindMapSummaryNode } from '@/utils/mindMapSummary'

type MindMapBranchAsDiagramResult = {
  title: string
  spec: Record<string, unknown>
}

type SaveableNode = {
  id?: string
  type?: string
  data?: { nodeType?: string }
}

function cloneJson<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T
}

function nodeById(nodes: readonly DiagramNode[], nodeId: string): DiagramNode | undefined {
  return nodes.find((node) => node.id === nodeId)
}

function nodeKind(node: SaveableNode): string | undefined {
  return node.type ?? node.data?.nodeType
}

function collectSubtreeIds(rootId: string, childrenMap: Map<string, string[]>): Set<string> {
  const ids = new Set<string>([rootId])
  const queue = [rootId]
  for (let i = 0; i < queue.length; i += 1) {
    for (const childId of childrenMap.get(queue[i]) ?? []) {
      if (ids.has(childId)) continue
      ids.add(childId)
      queue.push(childId)
    }
  }
  return ids
}

function compactSpecFromRoot(data: DiagramData, rootId: string): Record<string, unknown> | null {
  const connections = data.connections ?? []
  const tree = nodesAndConnectionsToMindMapSpec(data.nodes, connections)

  if (isMindMapTopicId(rootId)) {
    return {
      topic: tree.topic,
      ...(tree.topicSecondary ? { topicSecondary: tree.topicSecondary } : {}),
      leftBranches: cloneJson(tree.leftBranches),
      rightBranches: cloneJson(tree.rightBranches),
      preserveLeftRight: true,
    }
  }

  const found = findBranchByNodeId(tree.rightBranches, tree.leftBranches, rootId, connections)
  if (!found) return null
  return {
    topic: found.branch.text,
    ...(found.branch.textSecondary ? { topicSecondary: found.branch.textSecondary } : {}),
    children: cloneJson(found.branch.children ?? []),
  }
}

function loadedIdForOldNode(oldNode: DiagramNode, loadedNodes: DiagramNode[]): string | null {
  if (isMindMapTopicId(oldNode.id)) return MINDMAP_TOPIC_ID
  const storedUid = readMindMapNodeUid(oldNode)
  const uid = storedUid ?? (isLeftoverMindMapBranchId(oldNode.id) ? null : oldNode.id)
  if (uid) {
    const byUid = findNodeIdByMindMapUid(loadedNodes, uid)
    if (byUid) return byUid
  }
  for (const node of loadedNodes) {
    if (node.data?.[MINDMAP_LEGACY_ID_DATA_KEY] === oldNode.id) return node.id
  }
  return null
}

function mapOldIdsToNewIds(
  data: DiagramData,
  rootId: string,
  subtreeIds: Set<string>,
  loadedNodes: DiagramNode[]
): Map<string, string> {
  const idMap = new Map<string, string>()
  idMap.set(rootId, MINDMAP_TOPIC_ID)
  for (const oldId of subtreeIds) {
    if (oldId === rootId) continue
    const oldNode = nodeById(data.nodes, oldId)
    if (!oldNode) continue
    const newId = loadedIdForOldNode(oldNode, loadedNodes)
    if (newId) idMap.set(oldId, newId)
  }
  return idMap
}

function remapPathKey(
  oldPath: string,
  oldNodes: DiagramNode[],
  oldConnections: Connection[],
  idMap: Map<string, string>,
  newNodes: DiagramNode[],
  newConnections: Connection[]
): string | null {
  const oldId = findNodeIdByPathKey(oldNodes, oldConnections, oldPath)
  if (!oldId) return null
  const newId = idMap.get(oldId)
  if (!newId) return null
  return mindMapLocationPathKey(newId, newConnections, { nodes: newNodes })
}

function remapAdornments(
  data: DiagramData,
  subtreeIds: Set<string>,
  idMap: Map<string, string>,
  newNodes: DiagramNode[],
  newConnections: Connection[]
): MindMapAdornmentsByPath {
  const raw = data._mindmap_adornments
  if (!raw || typeof raw !== 'object') return {}
  const oldConnections = data.connections ?? []
  const next: MindMapAdornmentsByPath = {}
  for (const [key, adornment] of Object.entries(raw)) {
    const oldId =
      subtreeIds.has(key) || key === MINDMAP_TOPIC_ID
        ? key
        : findNodeIdByPathKey(data.nodes, oldConnections, key)
    if (!oldId || !subtreeIds.has(oldId)) continue
    const newId = idMap.get(oldId)
    if (!newId) continue
    const newPath = mindMapLocationPathKey(newId, newConnections, { nodes: newNodes })
    if (newPath) next[newPath] = cloneJson(adornment)
  }
  return next
}

function remapCollapsedPaths(
  paths: readonly string[] | undefined,
  data: DiagramData,
  subtreeIds: Set<string>,
  idMap: Map<string, string>,
  newNodes: DiagramNode[],
  newConnections: Connection[]
): string[] {
  if (!paths?.length) return []
  const oldConnections = data.connections ?? []
  const next: string[] = []
  for (const oldPath of paths) {
    const oldId = findNodeIdByPathKey(data.nodes, oldConnections, oldPath)
    if (!oldId || !subtreeIds.has(oldId) || isMindMapTopicId(idMap.get(oldId) ?? '')) continue
    const newPath = remapPathKey(
      oldPath,
      data.nodes,
      oldConnections,
      idMap,
      newNodes,
      newConnections
    )
    if (newPath && newPath !== MINDMAP_TOPIC_ID) next.push(newPath)
  }
  return next
}

function remapSummaries(
  summaries: MindMapSummarySpec[] | undefined,
  data: DiagramData,
  subtreeIds: Set<string>,
  idMap: Map<string, string>,
  newNodes: DiagramNode[],
  newConnections: Connection[]
): MindMapSummarySpec[] {
  if (!summaries?.length) return []
  const oldConnections = data.connections ?? []
  const next: MindMapSummarySpec[] = []
  for (const summary of summaries) {
    const remapped: string[] = []
    let keep = summary.coveredPaths.length > 0
    for (const oldPath of summary.coveredPaths) {
      const oldId = findNodeIdByPathKey(data.nodes, oldConnections, oldPath)
      if (!oldId || !subtreeIds.has(oldId)) {
        keep = false
        break
      }
      const newPath = remapPathKey(
        oldPath,
        data.nodes,
        oldConnections,
        idMap,
        newNodes,
        newConnections
      )
      if (!newPath) {
        keep = false
        break
      }
      remapped.push(newPath)
    }
    if (!keep) continue
    next.push({ ...cloneJson(summary), coveredPaths: remapped })
  }
  return next
}

function remapAssociations(
  data: DiagramData,
  subtreeIds: Set<string>,
  idMap: Map<string, string>,
  newNodes: DiagramNode[],
  newConnections: Connection[]
): Connection[] {
  const next: Connection[] = []
  for (const connection of data.connections ?? []) {
    if (!isMindMapAssociationConnection(connection)) continue
    if (!subtreeIds.has(connection.source) || !subtreeIds.has(connection.target)) continue
    const source = idMap.get(connection.source)
    const target = idMap.get(connection.target)
    if (!source || !target) continue
    next.push(
      withMindMapAssociationHandles(
        { ...cloneJson(connection), source, target },
        newNodes,
        newConnections
      )
    )
  }
  return next
}

function applyDefaultMindMapTemplate(
  spec: Record<string, unknown>,
  nodes: DiagramNode[],
  connections: Connection[]
): void {
  spec._mindmap_theme = DEFAULT_MIND_MAP_THEME_ID
  spec._mindmap_diagram_style = DEFAULT_MIND_MAP_DIAGRAM_STYLE_ID
  applyRainbowMindMapColors(nodes, connections)
  syncMindMapConnectionStrokeColorsForCanvasMode(connections, nodes, 'v2')
}

function hiddenAnswersFromNodes(nodes: readonly DiagramNode[]): string[] {
  const answers: string[] = []
  for (const node of nodes) {
    const stored = node.data?.hiddenAnswer
    if (typeof stored !== 'string') continue
    const answer = stored.trim()
    if (answer && !answers.includes(answer)) answers.push(answer)
  }
  return answers
}

function markLearningSheetForLoad(data: DiagramData, spec: Record<string, unknown>): void {
  const record = data as Record<string, unknown>
  if (record.isLearningSheet === true || record.is_learning_sheet === true) {
    spec.is_learning_sheet = true
  }
  if (
    spec.is_learning_sheet === true &&
    (record.learningSheetShowAnswers === false || record.learning_sheet_show_answers === false)
  ) {
    spec.learning_sheet_show_answers = false
  }
}

function applyKeptExtras(data: DiagramData, spec: Record<string, unknown>): void {
  if (data.languages) spec.languages = cloneJson(data.languages)
  markLearningSheetForLoad(data, spec)
}

function blankPromotedTopicIfHidden(root: DiagramNode, nodes: DiagramNode[]): void {
  if (!isLearningSheetBlankedNode(root)) return
  const topic = nodeById(nodes, MINDMAP_TOPIC_ID)
  if (!topic) return
  const answer = String(root.data?.hiddenAnswer ?? '').trim()
  if (!answer) return
  const answerSecondary =
    typeof root.data?.hiddenAnswerSecondary === 'string'
      ? root.data.hiddenAnswerSecondary.trim()
      : ''
  topic.text = LEARNING_SHEET_BLANK_TEXT
  if (answerSecondary) topic.textSecondary = ''
  topic.data = {
    ...topic.data,
    hidden: true,
    hiddenAnswer: answer,
    ...(answerSecondary ? { hiddenAnswerSecondary: answerSecondary, labelSecondary: '' } : {}),
    label: LEARNING_SHEET_BLANK_TEXT,
  }
}

export function canSaveMindMapNodeAsDiagram(node: SaveableNode | null | undefined): boolean {
  if (!node?.id) return false
  const kind = nodeKind(node)
  if (isMindMapSummaryNode({ id: node.id, type: kind }) || kind === 'boundary') return false
  return isMindMapTopicId(node.id) || isMindMapBranchNode({ id: node.id, type: kind })
}

export function diagramDataFromMindMapSaveSpec(
  spec: Record<string, unknown> | null | undefined
): DiagramData | null {
  if (!spec || !Array.isArray(spec.nodes) || spec.nodes.length === 0) return null
  if (!Array.isArray(spec.connections)) return null
  return spec as unknown as DiagramData
}

function branchDiagramTitle(data: DiagramData, nodeId: string): string {
  const node = nodeById(data.nodes, nodeId)
  const text = String(node?.text ?? '').trim()
  if (text) return text
  const hidden = node?.data?.hiddenAnswer
  return typeof hidden === 'string' ? hidden.trim() : ''
}

/**
 * Promote `nodeId` and its descendants to a new mind-map spec.
 * The original diagram is left unchanged.
 */
export function buildMindMapBranchAsDiagramSpec(
  data: DiagramData | null | undefined,
  nodeId: string
): MindMapBranchAsDiagramResult | null {
  if (!data?.nodes?.length) return null
  const root = nodeById(data.nodes, nodeId)
  if (!root || !canSaveMindMapNodeAsDiagram(root)) return null

  const connections = data.connections ?? []
  const compact = compactSpecFromRoot(data, nodeId)
  if (!compact) return null

  markLearningSheetForLoad(data, compact)
  const loaded = loadSpecForDiagramType(compact, 'mind_map', { mindMapCanvasMode: 'v2' })
  if (loaded.nodes.length === 0) return null
  blankPromotedTopicIfHidden(root, loaded.nodes)

  const childrenMap = buildMindMapTreeChildrenMap(connections)
  const subtreeIds = collectSubtreeIds(nodeId, childrenMap)
  const idMap = mapOldIdsToNewIds(data, nodeId, subtreeIds, loaded.nodes)
  const remappedCollapsed = remapCollapsedPaths(
    data._collapsed_paths,
    data,
    subtreeIds,
    idMap,
    loaded.nodes,
    loaded.connections
  )
  const remappedAdornments = remapAdornments(
    data,
    subtreeIds,
    idMap,
    loaded.nodes,
    loaded.connections
  )
  const remappedSummaries = remapSummaries(
    data._mindmap_summaries,
    data,
    subtreeIds,
    idMap,
    loaded.nodes,
    loaded.connections
  )
  const remappedAssociations = remapAssociations(
    data,
    subtreeIds,
    idMap,
    loaded.nodes,
    loaded.connections
  )

  const spec: Record<string, unknown> = {
    type: 'mind_map',
    nodes: loaded.nodes,
    connections: [...loaded.connections, ...remappedAssociations],
  }
  applyKeptExtras(data, spec)
  applyDefaultMindMapTemplate(spec, loaded.nodes, spec.connections as Connection[])
  if (remappedCollapsed.length > 0) spec._collapsed_paths = remappedCollapsed
  if (Object.keys(remappedAdornments).length > 0) spec._mindmap_adornments = remappedAdornments
  if (remappedSummaries.length > 0) spec._mindmap_summaries = remappedSummaries
  if (spec.is_learning_sheet === true) {
    const hiddenAnswers = hiddenAnswersFromNodes(loaded.nodes)
    if (hiddenAnswers.length > 0) spec.hiddenAnswers = hiddenAnswers
  }

  return { title: branchDiagramTitle(data, nodeId), spec: cloneDiagramSpecJson(spec) }
}
