/**
 * Helpers and state for the hand-drawn concept map workflow:
 * 1. Clear the concept map canvas while retaining only an empty Focus Question banner.
 * 2. Show a non-blocking left-side prompt (no dimmed backdrop) while the user types
 *    directly inside the Focus Question box on the canvas.
 */
import { nextTick, ref } from 'vue'

import { eventBus } from '@/composables/core/useEventBus'
import { DEFAULT_MIND_MAP_THEME_ID } from '@/config/mindMapThemes'
import {
  NOVAK_FOCUS_BANNER_STYLE,
  resolveConceptMapThemePalette,
} from '@/config/novakConceptMapStyle'
import type { LocaleCode } from '@/i18n/locales'
import type { DiagramSession } from '@/stores/diagram/createDiagramSession'
import {
  getConceptMapFocusQuestionEmptyLabel,
  getConceptMapFocusQuestionPrefix,
  resolveConceptMapFocusQuestionLocale,
  stripConceptMapFocusQuestionPrefix,
} from '@/stores/diagram/diagramDefaultLabels'
import type { Connection, DiagramData, DiagramNode, NodeStyle } from '@/types'

export const HANDDRAWN_FOCUS_NODE_POSITION = { x: 315, y: 16 } as const

export type HanddrawnGuideStep = 'focus_question' | 'create_node' | 'drag_connect' | 'free_create'

export interface HanddrawnRectMetrics {
  left: number
  top: number
  width: number
  height: number
}

export interface HanddrawnPromptLayout {
  side: 'left' | 'right'
  cardLeft: number
  cardTop: number
  showArrow: boolean
  arrowPath: string
  anchorPoint: { x: number; y: number }
  tipPoint: { x: number; y: number }
  tipAngleDeg: number
}

const PROMPT_EDGE_PAD_PX = 16
const PROMPT_ARROW_GAP_PX = 76
const PROMPT_ARROW_TIP_INSET_PX = 11
const FINALE_CLUSTER_GAP_PX = 36
const CREATE_NODE_TARGET_WIDTH_PX = 188
const CREATE_NODE_TARGET_HEIGHT_PX = 54
const CREATE_NODE_TARGET_OFFSET_Y_PX = 92

/**
 * Computes a clean non-overlapping position for the Step 4 free-create card directly
 * beside the bounding box of the user's created concept nodes (preferring the left side
 * to match Steps 1–3, flipping cleanly to the right when left space is tight).
 */
export function computeHanddrawnClusterCardLayout(options: {
  clusterRect: HanddrawnRectMetrics
  containerSize: { width: number; height: number }
  cardSize: { width: number; height: number }
}): HanddrawnPromptLayout {
  const { clusterRect, containerSize, cardSize } = options
  const clusterCenterY = clusterRect.top + clusterRect.height / 2

  const preferredLeft = clusterRect.left - FINALE_CLUSTER_GAP_PX - cardSize.width
  const rightCandidate = clusterRect.left + clusterRect.width + FINALE_CLUSTER_GAP_PX

  let side: 'left' | 'right'
  let cardLeft: number

  if (preferredLeft >= PROMPT_EDGE_PAD_PX) {
    side = 'left'
    cardLeft = preferredLeft
  } else if (rightCandidate + cardSize.width <= containerSize.width - PROMPT_EDGE_PAD_PX) {
    side = 'right'
    cardLeft = rightCandidate
  } else {
    side = 'left'
    cardLeft = PROMPT_EDGE_PAD_PX
  }

  const maxTop = Math.max(
    PROMPT_EDGE_PAD_PX,
    containerSize.height - cardSize.height - PROMPT_EDGE_PAD_PX
  )
  const idealTop = clusterCenterY - cardSize.height / 2
  const cardTop = Math.round(Math.max(PROMPT_EDGE_PAD_PX, Math.min(maxTop, idealTop)))

  return {
    side,
    cardLeft: Math.round(cardLeft),
    cardTop,
    showArrow: false,
    arrowPath: '',
    anchorPoint: { x: 0, y: 0 },
    tipPoint: { x: 0, y: 0 },
    tipAngleDeg: 0,
  }
}

/**
 * Computes the blank-canvas double-click target zone centered beneath the Focus Question box
 * for Step 2 of the hand-drawn concept map guide.
 */
export function computeHanddrawnCreateNodeTargetRect(options: {
  focusNodeRect: HanddrawnRectMetrics
  containerSize: { width: number; height: number }
}): HanddrawnRectMetrics {
  const { focusNodeRect, containerSize } = options
  const focusCenterX = focusNodeRect.left + focusNodeRect.width / 2
  const maxLeft = Math.max(
    PROMPT_EDGE_PAD_PX,
    containerSize.width - CREATE_NODE_TARGET_WIDTH_PX - PROMPT_EDGE_PAD_PX
  )
  const left = Math.round(
    Math.max(PROMPT_EDGE_PAD_PX, Math.min(maxLeft, focusCenterX - CREATE_NODE_TARGET_WIDTH_PX / 2))
  )

  const idealTop = focusNodeRect.top + focusNodeRect.height + CREATE_NODE_TARGET_OFFSET_Y_PX
  const maxTop = Math.max(
    focusNodeRect.top + focusNodeRect.height + 44,
    containerSize.height - CREATE_NODE_TARGET_HEIGHT_PX - 36
  )
  const top = Math.round(Math.min(maxTop, idealTop))

  return {
    left,
    top,
    width: CREATE_NODE_TARGET_WIDTH_PX,
    height: CREATE_NODE_TARGET_HEIGHT_PX,
  }
}

/**
 * Computes card placement right beside `nodeRect` (preferring its left side, flipping cleanly
 * to its right if space is tight) plus a graceful single-sweep cubic Bézier connector pointing
 * into `arrowTargetRect` (defaults to `nodeRect`, allowing Step 3 to keep the card steady beside
 * the concept node while aiming the arrow directly at the node's top drag handle).
 */
export function computeHanddrawnPromptLayout(options: {
  nodeRect: HanddrawnRectMetrics
  arrowTargetRect?: HanddrawnRectMetrics
  containerSize: { width: number; height: number }
  cardSize: { width: number; height: number }
}): HanddrawnPromptLayout {
  const { nodeRect, containerSize, cardSize } = options
  const arrowTarget = options.arrowTargetRect ?? nodeRect
  const nodeCenterY = nodeRect.top + nodeRect.height / 2
  const arrowTargetCenterY = arrowTarget.top + arrowTarget.height / 2

  const preferredLeft = nodeRect.left - PROMPT_ARROW_GAP_PX - cardSize.width
  const rightCandidate = nodeRect.left + nodeRect.width + PROMPT_ARROW_GAP_PX

  let side: 'left' | 'right'
  let cardLeft: number

  if (preferredLeft >= PROMPT_EDGE_PAD_PX) {
    side = 'left'
    cardLeft = preferredLeft
  } else if (rightCandidate + cardSize.width <= containerSize.width - PROMPT_EDGE_PAD_PX) {
    side = 'right'
    cardLeft = rightCandidate
  } else {
    side = 'left'
    cardLeft = PROMPT_EDGE_PAD_PX
  }

  const maxTop = Math.max(
    PROMPT_EDGE_PAD_PX,
    containerSize.height - cardSize.height - PROMPT_EDGE_PAD_PX
  )
  const idealTop = nodeCenterY - 12
  const cardTop = Math.round(Math.max(PROMPT_EDGE_PAD_PX, Math.min(maxTop, idealTop)))
  const roundedLeft = Math.round(cardLeft)

  const anchorY = cardTop + Math.min(54, Math.round(cardSize.height * 0.44))
  const startX = side === 'left' ? roundedLeft + cardSize.width : roundedLeft
  const endX =
    side === 'left'
      ? arrowTarget.left - PROMPT_ARROW_TIP_INSET_PX
      : arrowTarget.left + arrowTarget.width + PROMPT_ARROW_TIP_INSET_PX
  const endY = arrowTargetCenterY

  const horizontalSpan = side === 'left' ? endX - startX : startX - endX
  const showArrow = horizontalSpan >= 20

  const dir = side === 'left' ? 1 : -1
  const c1x = startX + dir * horizontalSpan * 0.48
  const c1y = anchorY
  const c2x = endX - dir * horizontalSpan * 0.34
  const c2y = endY + (anchorY - endY) * 0.2

  const tipAngleDeg = Math.round(((Math.atan2(endY - c2y, endX - c2x) * 180) / Math.PI) * 10) / 10

  const arrowPath = showArrow
    ? `M ${startX.toFixed(1)} ${anchorY.toFixed(1)} C ${c1x.toFixed(1)} ${c1y.toFixed(1)}, ${c2x.toFixed(1)} ${c2y.toFixed(1)}, ${endX.toFixed(1)} ${endY.toFixed(1)}`
    : ''

  return {
    side,
    cardLeft: roundedLeft,
    cardTop,
    showArrow,
    arrowPath,
    anchorPoint: { x: startX, y: anchorY },
    tipPoint: { x: endX, y: endY },
    tipAngleDeg,
  }
}

const isFocusPromptOpen = ref(false)
const activeFocusNodeId = ref<string | null>(null)
const activeGuideStep = ref<HanddrawnGuideStep>('focus_question')
const activeConceptNodeId = ref<string | null>(null)

export function openHanddrawnFocusPrompt(focusNodeId: string): void {
  activeFocusNodeId.value = focusNodeId
  activeConceptNodeId.value = null
  activeGuideStep.value = 'focus_question'
  isFocusPromptOpen.value = true
}

export function advanceHanddrawnGuideToCreateNode(): void {
  if (!isFocusPromptOpen.value) return
  activeConceptNodeId.value = null
  activeGuideStep.value = 'create_node'
}

export function advanceHanddrawnGuideToDragConnect(conceptNodeId: string): void {
  if (!isFocusPromptOpen.value) return
  activeConceptNodeId.value = conceptNodeId
  activeGuideStep.value = 'drag_connect'
}

export function advanceHanddrawnGuideToFreeCreate(): void {
  if (!isFocusPromptOpen.value) return
  activeConceptNodeId.value = null
  activeGuideStep.value = 'free_create'
}

export function closeHanddrawnFocusPrompt(): void {
  isFocusPromptOpen.value = false
  activeFocusNodeId.value = null
  activeConceptNodeId.value = null
  activeGuideStep.value = 'focus_question'
}

export function useHanddrawnFocusPrompt() {
  return {
    isOpen: isFocusPromptOpen,
    step: activeGuideStep,
    focusNodeId: activeFocusNodeId,
    targetConceptNodeId: activeConceptNodeId,
    openPrompt: openHanddrawnFocusPrompt,
    advanceToCreateNode: advanceHanddrawnGuideToCreateNode,
    advanceToDragConnect: advanceHanddrawnGuideToDragConnect,
    advanceToFreeCreate: advanceHanddrawnGuideToFreeCreate,
    closePrompt: closeHanddrawnFocusPrompt,
  }
}

export function isNonFocusConceptNode(node: DiagramNode, focusNodeId?: string | null): boolean {
  if (node.type === 'linking_phrase') return false
  if (focusNodeId && node.id === focusNodeId) return false
  if (node.id === 'focus-question' || node.id === 'topic') return false
  if (node.type === 'topic' || node.data?.novakRole === 'focus_question') return false
  return true
}

export function findFirstNonFocusConceptNode(
  nodes: readonly DiagramNode[] | undefined,
  focusNodeId?: string | null
): DiagramNode | undefined {
  if (!nodes || nodes.length === 0) return undefined
  return nodes.find((node) => isNonFocusConceptNode(node, focusNodeId))
}

export function hasNonFocusConceptMapNode(
  nodes: readonly DiagramNode[] | undefined,
  focusNodeId?: string | null
): boolean {
  return findFirstNonFocusConceptNode(nodes, focusNodeId) !== undefined
}

/**
 * Returns true when at least two non-focus concept nodes are connected either directly
 * (e.g. Ctrl+drag) or through a shared bipartite linking phrase node.
 */
export function hasConnectedConceptMapNodes(
  nodes: readonly DiagramNode[] | undefined,
  connections: readonly Connection[] | undefined,
  focusNodeId?: string | null
): boolean {
  if (!nodes || !connections || connections.length === 0) return false
  const conceptIds = new Set<string>()
  const linkingIds = new Set<string>()

  for (const node of nodes) {
    if (node.type === 'linking_phrase') {
      linkingIds.add(node.id)
      continue
    }
    if (isNonFocusConceptNode(node, focusNodeId)) {
      conceptIds.add(node.id)
    }
  }
  if (conceptIds.size < 2) return false

  for (const conn of connections) {
    if (conn.source !== conn.target && conceptIds.has(conn.source) && conceptIds.has(conn.target)) {
      return true
    }
  }

  const attachedByLinking = new Map<string, Set<string>>()
  for (const conn of connections) {
    if (conceptIds.has(conn.source) && linkingIds.has(conn.target)) {
      const set = attachedByLinking.get(conn.target) ?? new Set<string>()
      set.add(conn.source)
      attachedByLinking.set(conn.target, set)
    } else if (linkingIds.has(conn.source) && conceptIds.has(conn.target)) {
      const set = attachedByLinking.get(conn.source) ?? new Set<string>()
      set.add(conn.target)
      attachedByLinking.set(conn.source, set)
    }
  }
  for (const attached of attachedByLinking.values()) {
    if (attached.size >= 2) return true
  }
  return false
}

export function findConceptMapFocusQuestionNode(
  nodes: readonly DiagramNode[] | undefined
): DiagramNode | undefined {
  if (!nodes || nodes.length === 0) return undefined
  return nodes.find(
    (node) =>
      node.id === 'focus-question' ||
      node.data?.novakRole === 'focus_question' ||
      node.id === 'topic' ||
      node.type === 'topic'
  )
}

function resolveFocusBannerStyle(themeId: string | null | undefined): NodeStyle {
  const palette = resolveConceptMapThemePalette(themeId)
  if (!palette) {
    return { ...NOVAK_FOCUS_BANNER_STYLE }
  }
  return {
    ...NOVAK_FOCUS_BANNER_STYLE,
    backgroundColor: palette.topicBackgroundColor,
    borderColor: palette.topicBorderColor,
    textColor: palette.topicTextColor,
  }
}

export function buildEmptyHanddrawnFocusNode(
  existingFocus: DiagramNode | undefined,
  themeId: string | null | undefined,
  lang: LocaleCode
): DiagramNode {
  const emptyLabel = getConceptMapFocusQuestionEmptyLabel(lang)
  return {
    id: existingFocus?.id ?? 'focus-question',
    type: 'topic',
    text: emptyLabel,
    position: { ...HANDDRAWN_FOCUS_NODE_POSITION },
    style: resolveFocusBannerStyle(themeId),
    data: { novakRole: 'focus_question' },
  }
}

/**
 * Selects the Focus Question node on the canvas and opens inline editing directly
 * inside the box so the user can type immediately.
 */
export function focusHanddrawnFocusQuestionNode(
  diagramStore: DiagramSession,
  focusNodeId?: string | null
): boolean {
  const targetNode =
    (focusNodeId ? diagramStore.data?.nodes?.find((node) => node.id === focusNodeId) : undefined) ??
    findConceptMapFocusQuestionNode(diagramStore.data?.nodes)
  if (!targetNode) return false

  diagramStore.selectNodes(targetNode.id)
  eventBus.emit('node:edit_requested', { nodeId: targetNode.id })
  return true
}

/**
 * Clears all concept nodes, linking phrases, and connections from the canvas,
 * keeping only the Focus Question banner cleared down to its bare heading
 * (e.g. "焦点问题" with no prior question content).
 */
export function clearCanvasForHanddrawnConceptMap(
  diagramStore: DiagramSession,
  lang: LocaleCode
): DiagramNode {
  diagramStore.seedHistoryBaselineIfEmpty()

  const activeThemeId = diagramStore.data?._mindmap_theme ?? DEFAULT_MIND_MAP_THEME_ID
  const existingFocus = findConceptMapFocusQuestionNode(diagramStore.data?.nodes)
  const focusNode = buildEmptyHanddrawnFocusNode(existingFocus, activeThemeId, lang)

  diagramStore.setLearningSheetShowAnswers(false)
  diagramStore.clearLearningSheetPreservation()

  const nextData: DiagramData = {
    type: 'concept_map',
    nodes: [focusNode],
    connections: [],
    focus_question: '',
    _mindmap_theme: activeThemeId,
    is_learning_sheet: false,
    isLearningSheet: false,
  }

  diagramStore.updateDiagram({ type: 'concept_map', data: nextData })
  diagramStore.setLearningSheetMode(false)
  diagramStore.clearSelection()
  diagramStore.clearNodeDimensions()
  diagramStore.initTitle(focusNode.text)
  diagramStore.pushHistory('Start hand-drawn concept map')

  void nextTick(() => {
    eventBus.emit('view:fit_to_nodes_requested', {
      nodeIds: [focusNode.id],
      animate: true,
      duration: 320,
      maxZoom: 1.15,
      padding: 0.35,
      topRatio: 0.14,
      userInitiated: true,
    })
  })
  return focusNode
}

/**
 * Writes a focus question into the Focus Question banner, diagram metadata, and title.
 */
export function applyHanddrawnFocusQuestion(
  diagramStore: DiagramSession,
  rawQuestion: string,
  lang: LocaleCode
): boolean {
  const body = stripConceptMapFocusQuestionPrefix(rawQuestion).trim()
  if (!body) return false

  const resolvedLang = resolveConceptMapFocusQuestionLocale(body, lang)
  const fullText = `${getConceptMapFocusQuestionPrefix(resolvedLang)}${body}`
  let focusNode = findConceptMapFocusQuestionNode(diagramStore.data?.nodes)

  if (!focusNode) {
    const activeThemeId = diagramStore.data?._mindmap_theme ?? DEFAULT_MIND_MAP_THEME_ID
    focusNode = {
      ...buildEmptyHanddrawnFocusNode(undefined, activeThemeId, lang),
      text: fullText,
    }
    const existingNodes = diagramStore.data?.nodes ?? []
    const existingConnections = diagramStore.data?.connections ?? []
    diagramStore.updateDiagram({
      type: 'concept_map',
      data: {
        ...(diagramStore.data ?? { type: 'concept_map', nodes: [], connections: [] }),
        nodes: [focusNode, ...existingNodes],
        connections: existingConnections,
        focus_question: body,
      },
    })
  } else {
    diagramStore.updateNode(focusNode.id, { text: fullText })
    diagramStore.setConceptMapFocusQuestion(body)
  }

  diagramStore.initTitle(fullText)
  diagramStore.pushHistory('Set hand-drawn concept map focus question')
  eventBus.emit('view:fit_to_nodes_requested', {
    nodeIds: [focusNode.id],
    animate: true,
    maxZoom: 1.2,
    padding: 0.4,
    userInitiated: true,
  })
  return true
}

/**
 * Forks a new concept node connected from an existing linking phrase node (`lp -> newConcept`),
 * placing it cleanly beside any existing outgoing sibling concepts so 1:N branches stay uncluttered.
 */
export function createBranchConceptFromLinkingPhrase(
  diagramStore: DiagramSession,
  linkingPhraseId: string,
  defaultConceptText: string
): string | null {
  if (diagramStore.type !== 'concept_map' || !diagramStore.data?.nodes) return null
  const nodes = diagramStore.data.nodes
  const lpNode = nodes.find((node) => node.id === linkingPhraseId && node.type === 'linking_phrase')
  if (!lpNode) return null

  const lpX = lpNode.position?.x ?? 320
  const lpY = lpNode.position?.y ?? 220

  // Inspect existing outgoing concept targets from this linking phrase to pick a clean sibling slot.
  const outgoingTargetIds = new Set(
    (diagramStore.data.connections ?? [])
      .filter((conn) => conn.source === linkingPhraseId)
      .map((conn) => conn.target)
  )
  const outgoingTargets = nodes.filter(
    (node) => outgoingTargetIds.has(node.id) && node.type !== 'linking_phrase'
  )

  let nextX: number
  let nextY: number
  if (outgoingTargets.length > 0) {
    const rightmost = outgoingTargets.reduce((best, curr) =>
      (curr.position?.x ?? 0) > (best.position?.x ?? 0) ? curr : best
    )
    const rightmostWidth = diagramStore.nodeDimensions[rightmost.id]?.width ?? 120
    nextX = Math.round((rightmost.position?.x ?? lpX) + rightmostWidth + 48)
    nextY = Math.round(rightmost.position?.y ?? lpY + 96)
  } else {
    nextX = Math.round(lpX - 20)
    nextY = Math.round(lpY + 96)
  }

  diagramStore.addNode({
    id: '',
    text: defaultConceptText,
    type: 'branch',
    position: { x: nextX, y: nextY },
  })
  const updatedNodes = diagramStore.data.nodes
  const newId = updatedNodes[updatedNodes.length - 1]?.id
  if (!newId || newId === linkingPhraseId) return null

  diagramStore.addConnection(linkingPhraseId, newId, '', {
    arrowheadDirection: 'target',
    arrowheadLocked: true,
  })
  diagramStore.pushHistory('Add branch concept from linking phrase')

  void nextTick(() => {
    diagramStore.selectNodes(newId)
    eventBus.emit('node:edit_requested', { nodeId: newId })
  })
  return newId
}
