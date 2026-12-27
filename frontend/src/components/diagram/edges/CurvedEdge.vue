<script setup lang="ts">
/**
 * CurvedEdge - Curved connection edge for mind maps, tree maps, and concept maps
 * Uses bezier curves for smooth connections
 * Concept map: relationship labels editable on double-click; click segments to toggle arrowheads
 */
import { computed, inject, nextTick, onUnmounted, ref, toValue, watch } from 'vue'

import { EdgeLabelRenderer, type EdgeProps, getBezierPath, useVueFlow } from '@vue-flow/core'

import { ElIcon } from 'element-plus'

import { Menu } from '@element-plus/icons-vue'

import MindMapAssociationEdgeChrome from '@/components/diagram/edges/MindMapAssociationEdgeChrome.vue'
import { eventBus } from '@/composables/core/useEventBus'
import { useLanguage } from '@/composables/core/useLanguage'
import { useTheme } from '@/composables/core/useTheme'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import { getPositionsFromAngle } from '@/composables/diagramCanvas/conceptMapLinkPreviewGeometry'
import {
  type FloatingEdgeLink,
  type FloatingNodeBox,
  clipRayToRect,
  computeConceptMapEdgePath,
} from '@/composables/diagrams/conceptMapFloatingEdge'
import { CONCEPT_MAP_GENERATING_KEY } from '@/composables/editor/useConceptMapRelationship'
import {
  associationCurveOffsetForEdge,
  associationLineHoverId,
  associationLinePendingEditId,
  setAssociationLineHover,
} from '@/composables/mindMap/useMindMapAssociationLine'
import { diagramPresentationReadOnlyRef } from '@/composables/presentation/presentationDiagramEdit'
import { NOVAK_CONCEPT_EDGE_WIDTH, NOVAK_CONCEPT_STROKE_COLOR } from '@/config/novakConceptMapStyle'
import { useConceptMapRelationshipStore } from '@/stores/conceptMapRelationship'
import type { DiagramType, MindGraphEdgeData } from '@/types'
import { splitBezierPathAtMidpoint } from '@/utils/bezierSplit'
import { isTopicToRootConceptConnection } from '@/utils/conceptMapTopicRootEdge'
import { focusHtmlControl } from '@/utils/focusHtmlControl'
import { mindMapAssociationCurveFromEnds } from '@/utils/mindMapAssociationLine'
import { isMindMapBranchId, mindMapNodeSide } from '@/utils/mindMapLocation'
import { diagramEdgeStrokeStyle } from '@/utils/thinkingMapChrome'
import {
  thinkingMapAdaptiveTextColor,
  thinkingMapSolidThemeStroke,
} from '@/utils/thinkingMapConnectionStroke'

const props = defineProps<EdgeProps<MindGraphEdgeData>>()

const generatingConnectionIds = inject<{ value: Set<string> }>(
  CONCEPT_MAP_GENERATING_KEY,
  ref(new Set<string>())
)

const diagramStore = useDiagramSession()
const { t, currentLanguage } = useLanguage()
const {
  edges: vueFlowEdges,
  nodes: vueFlowNodes,
  screenToFlowCoordinate,
} = useVueFlow(diagramStore.vueFlowId)

const CONCEPT_CURVE_SNAP_PX = 8
const CONCEPT_EDGE_HOVER_LEAVE_MS = 180
const conceptCurveDragOffset = ref<{ x: number; y: number } | null>(null)
const conceptCurveDragPointerId = ref<number | null>(null)
const conceptCurveDragChordMid = ref<{ x: number; y: number } | null>(null)
const conceptCurveDragMoved = ref(false)
const conceptEdgeHovered = ref(false)
let conceptEdgeHoverTimer: ReturnType<typeof setTimeout> | null = null
let conceptCurveEscCleanup: (() => void) | null = null

function onConceptEdgeHoverEnter() {
  if (!isConceptMap.value) return
  if (conceptEdgeHoverTimer !== null) {
    clearTimeout(conceptEdgeHoverTimer)
    conceptEdgeHoverTimer = null
  }
  conceptEdgeHovered.value = true
}

function onConceptEdgeHoverLeave() {
  if (!isConceptMap.value) return
  if (conceptEdgeHoverTimer !== null) {
    clearTimeout(conceptEdgeHoverTimer)
  }
  conceptEdgeHoverTimer = setTimeout(() => {
    conceptEdgeHovered.value = false
    conceptEdgeHoverTimer = null
  }, CONCEPT_EDGE_HOVER_LEAVE_MS)
}

const isMindMap = computed(() => {
  const dt = props.data?.diagramType as DiagramType | undefined
  return dt === 'mindmap' || dt === 'mind_map'
})

function mindMapBranchSide(nodeId: string | undefined): 'left' | 'right' | null {
  if (!nodeId) return null
  return mindMapNodeSide(nodeId, {
    nodes: diagramStore.data?.nodes,
    connections: diagramStore.data?.connections,
  })
}

const topicSideSiblingEdges = computed(() => {
  if (!isMindMap.value || props.source !== 'topic') return []
  const mySide = mindMapBranchSide(props.target)
  if (!mySide) return []
  return vueFlowEdges.value.filter((edge) => {
    if (edge.source !== 'topic') return false
    if (edge.data?.isAssociation) return false
    return mindMapBranchSide(edge.target) === mySide
  })
})

const useStraightTopicSideLine = computed(
  () =>
    isMindMap.value &&
    !props.data?.isAssociation &&
    props.source === 'topic' &&
    topicSideSiblingEdges.value.length === 1
)

const isEdgeSelected = computed(() => diagramStore.selectedConnectionId === props.id)

const relationshipPlaceholder = computed(() => t('diagram.relationshipPlaceholder', '输入关系...'))

const isConceptMap = computed(() => (props.data?.diagramType as DiagramType) === 'concept_map')
const isAssociation = computed(() => props.data?.isAssociation === true)
const isRelationshipLabel = computed(() => isConceptMap.value || isAssociation.value)

/** Bipartite Novak edge connecting to/from a dedicated LinkingPhraseNode. */
const isBipartiteLinkingEdge = computed(() => {
  if (!isConceptMap.value) return false
  const nodes = diagramStore.data?.nodes
  if (!nodes?.length) return false
  const src = nodes.find((n) => n.id === props.source)
  const tgt = nodes.find((n) => n.id === props.target)
  return src?.type === 'linking_phrase' || tgt?.type === 'linking_phrase'
})

/** Direct concept-to-concept edge created via Ctrl+drag without any linking phrase. */
const isNoLinkingPhraseEdge = computed(
  () => isConceptMap.value && props.data?.noLinkingPhrase === true
)

const showEdgeLabel = computed(
  () =>
    props.data?.label !== undefined &&
    !isLinkedFromRelationship.value &&
    !isNoLinkingPhraseEdge.value &&
    showAssociationLabel.value &&
    (!isBipartiteLinkingEdge.value || Boolean(props.data?.label?.trim()))
)

/** Topic → default root concept (“根概念”): label is fixed; no inline edit */
const isTopicRootLabelLocked = computed(() => {
  if (!isConceptMap.value) return false
  return isTopicToRootConceptConnection(
    { source: props.source, target: props.target },
    diagramStore.data?.nodes
  )
})

const { theme } = useTheme({
  diagramType: computed(() => props.data?.diagramType as DiagramType),
})

const relationshipColor = computed(() => {
  if (!isConceptMap.value) return undefined
  const themeId = diagramStore.data?._mindmap_theme
  if (thinkingMapSolidThemeStroke(themeId)) {
    return thinkingMapAdaptiveTextColor(themeId, '#666666')
  }
  return theme.value?.relationshipColor || '#666666'
})

const isEditing = ref(false)
const editText = ref('')
const inputRef = ref<HTMLInputElement | null>(null)
const hasAssociationLabelText = computed(() => Boolean(props.data?.label?.trim()))
const showAssociationLabel = computed(
  () =>
    !isAssociation.value ||
    hasAssociationLabelText.value ||
    isEditing.value ||
    associationLineHoverId.value === props.id
)

watch(
  () => props.data?.label,
  (val) => {
    editText.value = val || ''
  },
  { immediate: true }
)

watch(
  associationLinePendingEditId,
  (id) => {
    if (id !== props.id) return
    associationLinePendingEditId.value = null
    startEditing()
  },
  { immediate: true }
)

function startEditing() {
  if (!isRelationshipLabel.value || isTopicRootLabelLocked.value) return
  isEditing.value = true
  editText.value = props.data?.label || ''
  if (isConceptMap.value) useConceptMapRelationshipStore().clearAll()
  nextTick(() => {
    if (isEditing.value) {
      focusHtmlControl(inputRef.value)
    }
  })
}

function saveLabel() {
  if (!isRelationshipLabel.value || isTopicRootLabelLocked.value) return
  isEditing.value = false
  const trimmed = editText.value.trim()
  if (trimmed !== (props.data?.label || '')) {
    diagramStore.updateConnectionLabel(props.id, trimmed)
    diagramStore.pushHistory('Update relationship')
    if (trimmed === '' && isConceptMap.value) {
      eventBus.emit('concept_map:label_cleared', {
        connectionId: props.id,
        sourceId: props.source,
        targetId: props.target,
      })
    }
  }
}

function handleKeydown(event: KeyboardEvent) {
  if (event.key === 'Enter') {
    saveLabel()
  }
  if (event.key === 'Escape') {
    isEditing.value = false
    editText.value = props.data?.label || ''
  }
}

function handleLabelClick(e: MouseEvent) {
  if (!isRelationshipLabel.value) return
  if (isEditing.value) return
  if (e.ctrlKey || e.metaKey) {
    e.preventDefault()
    e.stopPropagation()
    diagramStore.removeConceptMapConnection(props.id)
    return
  }
  diagramStore.selectConnection(props.id)
  if (isAssociation.value) startEditing()
}

function onConceptMapCurveHitClick(e: MouseEvent) {
  if (!isConceptMap.value) return
  if (e.ctrlKey || e.metaKey) {
    e.preventDefault()
    e.stopPropagation()
    diagramStore.removeConceptMapConnection(props.id)
    return
  }
  diagramStore.selectConnection(props.id)
}

function onRelLinkHandlePointerDown(e: PointerEvent) {
  if (!isConceptMap.value) {
    return
  }
  if (e.button !== 0) {
    return
  }
  if (!e.isPrimary) {
    return
  }
  e.preventDefault()
  e.stopPropagation()
  const p = path.value
  eventBus.emit('concept_map:link_handle_pointer_start', {
    pointerId: e.pointerId,
    clientX: e.clientX,
    clientY: e.clientY,
    connectionId: props.id,
    labelX: p.labelX,
    labelY: p.labelY,
    relSource: props.source,
    relTarget: props.target,
  })
}

// Curvature per diagram type: mindmap uses tighter curves (like double bubble map differences)
const curvature = computed(() => {
  if (isAssociation.value) return 0.45
  const dt = props.data?.diagramType as DiagramType | undefined
  if (dt === 'mindmap' || dt === 'mind_map') return 0.12
  return 0.25
})

/**
 * When this edge was created by dragging from a relationship label, route the bezier
 * visually FROM that parent label's midpoint instead of the anchor node handle.
 * Uses the parent edge's actual Vue Flow handle positions so the start point matches
 * exactly where the parent label is rendered — no hardcoded node-dimension approximation.
 */
const linkedSourcePos = computed(() => {
  if (!isConceptMap.value) return null
  const parentId = props.data?.linkedFromConnectionId as string | undefined
  if (!parentId) return null
  const parentEdge = vueFlowEdges.value.find((e) => e.id === parentId)
  if (!parentEdge) return null
  return {
    x: (parentEdge.sourceX + parentEdge.targetX) / 2,
    y: (parentEdge.sourceY + parentEdge.targetY) / 2,
  }
})

// Calculate bezier path
const path = computed(() => {
  if (useStraightTopicSideLine.value) {
    const edgePath = `M ${props.sourceX} ${props.sourceY} L ${props.targetX} ${props.sourceY}`
    return {
      edgePath,
      labelX: (props.sourceX + props.targetX) / 2,
      labelY: props.sourceY,
    }
  }

  if (isAssociation.value) {
    const side =
      mindMapBranchSide(props.source) ??
      mindMapBranchSide(props.target) ??
      (props.sourcePosition === 'right' && props.targetPosition === 'right' ? 'right' : 'left')
    const nodes = diagramStore.data?.nodes ?? []
    const heights = diagramStore.mindMapNodeHeights as Record<string, number>
    const dims = diagramStore.nodeDimensions as Record<string, { height?: number }>
    const flowHeight = (nodeId: string): number | undefined =>
      vueFlowNodes.value.find((node) => node.id === nodeId)?.dimensions?.height
    const stored = diagramStore.data?.connections?.find((item) => item.id === props.id)
    return mindMapAssociationCurveFromEnds(
      { x: props.sourceX, y: props.sourceY },
      { x: props.targetX, y: props.targetY },
      side,
      nodes.find((node) => node.id === props.source),
      nodes.find((node) => node.id === props.target),
      {
        sourceHeight:
          heights[props.source] ?? dims[props.source]?.height ?? flowHeight(props.source),
        targetHeight:
          heights[props.target] ?? dims[props.target]?.height ?? flowHeight(props.target),
        diagramStyleId: diagramStore.data?._mindmap_diagram_style,
        curveOffset: associationCurveOffsetForEdge(
          props.id,
          stored?.curveOffset ?? props.data?.curveOffset
        ),
      }
    )
  }

  const linked = linkedSourcePos.value
  if (isConceptMap.value) {
    const storeNodes = diagramStore.data?.nodes ?? []
    const dims = diagramStore.nodeDimensions
    const vfById = new Map(vueFlowNodes.value.map((n) => [n.id, n]))
    const storeById = new Map(storeNodes.map((n) => [n.id, n]))

    const resolveFloatingBox = (nodeId: string): FloatingNodeBox | null => {
      const vf = vfById.get(nodeId)
      const sn = storeById.get(nodeId)
      if (!vf && !sn) return null
      const isPhrase =
        vf?.type === 'linking_phrase' ||
        sn?.type === 'linking_phrase' ||
        sn?.data?.novakRole === 'linking_phrase'
      const pos = vf?.computedPosition ?? vf?.position ?? sn?.position ?? { x: 0, y: 0 }
      const vfW = vf?.dimensions?.width
      const vfH = vf?.dimensions?.height
      const measured = dims[nodeId]
      const estW = typeof sn?.data?.estimatedWidth === 'number' ? sn.data.estimatedWidth : undefined
      const estH =
        typeof sn?.data?.estimatedHeight === 'number' ? sn.data.estimatedHeight : undefined
      const width =
        (vfW && vfW > 0 ? vfW : undefined) ??
        measured?.width ??
        sn?.style?.width ??
        estW ??
        (isPhrase ? 80 : 120)
      const height =
        (vfH && vfH > 0 ? vfH : undefined) ??
        measured?.height ??
        sn?.style?.height ??
        estH ??
        (isPhrase ? 26 : 40)
      const rawBranch = sn?.data?.branchGroup
      const branchGroup =
        typeof rawBranch === 'string' && rawBranch.trim().length > 0 ? rawBranch.trim() : undefined
      return {
        id: nodeId,
        x: pos.x,
        y: pos.y,
        width,
        height,
        isLinkingPhrase: isPhrase,
        isCrossLink: sn?.data?.isCrossLink === true,
        isRoot:
          !isPhrase &&
          (sn?.data?.novakRole === 'root' || (sn?.type !== 'topic' && sn?.data?.level === 0)),
        branchGroup,
      }
    }

    if (linked) {
      const tgtBox = resolveFloatingBox(props.target)
      const endPt = tgtBox
        ? clipRayToRect(
            tgtBox,
            linked.x,
            linked.y,
            tgtBox.isLinkingPhrase ? 4 : 0,
            tgtBox.isLinkingPhrase ? 3 : 0
          )
        : { x: props.targetX, y: props.targetY }
      return {
        edgePath: `M${linked.x},${linked.y} L${endPt.x},${endPt.y}`,
        labelX: (linked.x + endPt.x) / 2,
        labelY: (linked.y + endPt.y) / 2,
        chordMidX: (linked.x + endPt.x) / 2,
        chordMidY: (linked.y + endPt.y) / 2,
      }
    }

    const allLinks: FloatingEdgeLink[] = vueFlowEdges.value.map((e) => {
      const dir = normalizeDirection(e.data?.arrowheadDirection ?? e.data?.arrowheadSegments)
      return {
        id: e.id,
        source: e.source,
        target: e.target,
        hasSourceArrow: dir === 'source' || dir === 'both',
        hasTargetArrow: dir === 'target' || dir === 'both',
      }
    })
    const currentDir = normalizeDirection(
      props.data?.arrowheadDirection ?? props.data?.arrowheadSegments
    )
    const storedConn = diagramStore.data?.connections?.find((c) => c.id === props.id)
    const effectiveCurveOffset =
      conceptCurveDragOffset.value ?? storedConn?.curveOffset ?? props.data?.curveOffset
    const computedPath = computeConceptMapEdgePath(
      {
        id: props.id,
        source: props.source,
        target: props.target,
        hasSourceArrow: currentDir === 'source' || currentDir === 'both',
        hasTargetArrow: currentDir === 'target' || currentDir === 'both',
        curveOffset: effectiveCurveOffset,
      },
      resolveFloatingBox,
      allLinks
    )
    if (computedPath) {
      return {
        edgePath: computedPath.edgePath,
        labelX: computedPath.midX,
        labelY: computedPath.midY,
        chordMidX: computedPath.chordMidX,
        chordMidY: computedPath.chordMidY,
      }
    }

    return {
      edgePath: `M${props.sourceX},${props.sourceY} L${props.targetX},${props.targetY}`,
      labelX: (props.sourceX + props.targetX) / 2,
      labelY: (props.sourceY + props.targetY) / 2,
      chordMidX: (props.sourceX + props.targetX) / 2,
      chordMidY: (props.sourceY + props.targetY) / 2,
    }
  }

  let effectiveSrcX = props.sourceX
  let effectiveSrcY = props.sourceY
  let effectiveSrcPos = props.sourcePosition
  if (linked) {
    effectiveSrcX = linked.x
    effectiveSrcY = linked.y
    const dx = props.targetX - linked.x
    const dy = props.targetY - linked.y
    effectiveSrcPos = getPositionsFromAngle(dx, dy).source
  }
  const [edgePath, labelX, labelY] = getBezierPath({
    sourceX: effectiveSrcX,
    sourceY: effectiveSrcY,
    sourcePosition: effectiveSrcPos,
    targetX: props.targetX,
    targetY: props.targetY,
    targetPosition: props.targetPosition,
    curvature: curvature.value,
  })
  // Diagnostic: trace curve connection points for mind map (enable via window.__DEBUG_CURVE_LENGTH__ = true)
  const dt = props.data?.diagramType as DiagramType | undefined
  const debugCurve = (window as unknown as { __DEBUG_CURVE_LENGTH__?: boolean })
    .__DEBUG_CURVE_LENGTH__
  if (import.meta.env.DEV && (dt === 'mindmap' || dt === 'mind_map') && debugCurve) {
    const span = Math.abs(props.targetX - props.sourceX)
    if (props.source === 'topic') {
      const side = mindMapBranchSide(props.target) ?? 'right'
      console.log('[CurveDebug] topic-to-branch', {
        target: props.target,
        side,
        sourceX: props.sourceX,
        targetX: props.targetX,
        sourcePosition: props.sourcePosition,
        targetPosition: props.targetPosition,
        horizontalSpan: span,
      })
    } else if (
      isMindMapBranchId(props.source, diagramStore.data?.nodes) &&
      isMindMapBranchId(props.target, diagramStore.data?.nodes)
    ) {
      const side = mindMapBranchSide(props.source) ?? 'right'
      console.log('[CurveDebug] branch-to-child', {
        source: props.source,
        target: props.target,
        side,
        sourceX: props.sourceX,
        targetX: props.targetX,
        sourcePosition: props.sourcePosition,
        targetPosition: props.targetPosition,
        horizontalSpan: span,
      })
    }
  }
  return { edgePath, labelX, labelY }
})

const isMindMapEdge = computed(() => {
  const dt = props.data?.diagramType as DiagramType | undefined
  return dt === 'mindmap' || dt === 'mind_map'
})

const edgeStyle = computed(() => ({
  ...diagramEdgeStrokeStyle(
    props.data?.diagramType,
    props.data?.style?.strokeColor,
    props.data?.style?.strokeWidth,
    isConceptMap.value ? NOVAK_CONCEPT_STROKE_COLOR : '#94a3b8',
    isConceptMap.value ? NOVAK_CONCEPT_EDGE_WIDTH : 2
  ),
  strokeDasharray: isConceptMap.value ? 'none' : props.data?.style?.strokeDasharray || 'none',
  ...(isMindMapEdge.value ? { strokeLinecap: 'round' as const } : {}),
}))

const HIT_AREA_STROKE = 16
const hitAreaStyle = computed(() => ({
  stroke: 'transparent',
  strokeWidth: HIT_AREA_STROKE,
  fill: 'none',
}))

const isGenerating = computed(
  () => isConceptMap.value && generatingConnectionIds.value.has(props.id)
)

/** True when this edge was created from a relationship-label drag — no label, fixed arrow. */
const isLinkedFromRelationship = computed(
  () => isConceptMap.value && !!(props.data?.linkedFromConnectionId as string | undefined)
)

// Concept map: split path into two segments for clickable arrowhead toggles
// Edges routed from a relationship label use a single fixed-arrow path instead.
const pathSegments = computed(() => {
  if (!isConceptMap.value || isLinkedFromRelationship.value) return null
  const result = splitBezierPathAtMidpoint(path.value.edgePath)
  return result
})

type ArrowheadDirection = 'none' | 'source' | 'target' | 'both'
function normalizeDirection(val: unknown): ArrowheadDirection {
  if (val === 'source' || val === 'target' || val === 'both') return val
  if (val === true) return 'target'
  const raw = val as Record<string, unknown> | undefined
  if (!raw) return 'none'
  const hasTarget =
    raw.targetSegment === true ||
    raw.targetSegment === 'forward' ||
    raw.targetSegment === 'backward'
  const hasSource =
    raw.sourceSegment === true ||
    raw.sourceSegment === 'forward' ||
    raw.sourceSegment === 'backward'
  if (hasSource && hasTarget) return 'both'
  if (hasTarget) return 'target'
  if (hasSource) return 'source'
  return 'none'
}
const arrowheadDirection = computed<ArrowheadDirection>(() => {
  const raw = props.data?.arrowheadDirection ?? props.data?.arrowheadSegments
  return normalizeDirection(raw)
})
const drawTargetArrowhead = computed(
  () => (props.data as { drawTargetArrowhead?: boolean })?.drawTargetArrowhead ?? true
)
const drawSourceArrowheadFlag = computed(
  () => (props.data as { drawSourceArrowhead?: boolean })?.drawSourceArrowhead ?? true
)

const conceptMapMarkerId = computed(() => `arrow-concept-${props.id}`)
const conceptMapMarkerBackwardId = computed(() => `arrow-concept-backward-${props.id}`)

function handleSegmentClick(segment: 'sourceSegment' | 'targetSegment') {
  if (!isConceptMap.value) return
  diagramStore.selectConnection(props.id)
  diagramStore.toggleConnectionArrowhead(props.id, segment)
}

function handleSegment1Click(e: MouseEvent) {
  if (!isConceptMap.value) return
  if (e.ctrlKey || e.metaKey) {
    e.preventDefault()
    e.stopPropagation()
    diagramStore.removeConceptMapConnection(props.id)
    return
  }
  handleSegmentClick('sourceSegment')
}

function handleSegment2Click(e: MouseEvent) {
  if (!isConceptMap.value) return
  if (e.ctrlKey || e.metaKey) {
    e.preventDefault()
    e.stopPropagation()
    diagramStore.removeConceptMapConnection(props.id)
    return
  }
  handleSegmentClick('targetSegment')
}

const showSourceArrow = computed(
  () =>
    (arrowheadDirection.value === 'source' || arrowheadDirection.value === 'both') &&
    drawSourceArrowheadFlag.value
)
const showTargetArrow = computed(
  () =>
    (arrowheadDirection.value === 'target' || arrowheadDirection.value === 'both') &&
    drawTargetArrowhead.value
)
const sourceMarkerStart = computed(() =>
  showSourceArrow.value ? `url(#${conceptMapMarkerBackwardId.value})` : undefined
)
const targetMarkerEnd = computed(() =>
  showTargetArrow.value ? `url(#${conceptMapMarkerId.value})` : undefined
)

const canEditConceptCurve = computed(
  () =>
    isConceptMap.value &&
    !isLinkedFromRelationship.value &&
    !diagramPresentationReadOnlyRef.value &&
    !toValue(diagramStore.isReadonly)
)
const isDraggingConceptCurve = computed(() => conceptCurveDragPointerId.value !== null)
const hasManualConceptCurve = computed(() => {
  const stored = diagramStore.data?.connections?.find((c) => c.id === props.id)?.curveOffset
  const offset = conceptCurveDragOffset.value ?? stored ?? props.data?.curveOffset
  return Boolean(offset && Math.hypot(offset.x, offset.y) >= 2)
})
const showConceptCurveHandle = computed(
  () =>
    canEditConceptCurve.value &&
    (isEdgeSelected.value || conceptEdgeHovered.value || isDraggingConceptCurve.value)
)
const conceptCurveHandleTitle = computed(() => {
  if (currentLanguage.value === 'zh') return '拖动弯曲连线，双击恢复默认'
  if (currentLanguage.value === 'zh-tw') return '拖動彎曲連線，雙擊恢復預設'
  return 'Drag to bend curve, double-click to reset'
})
const conceptCurveHandleStyle = computed(() => {
  const yOffset = showEdgeLabel.value ? 20 : 0
  return {
    transform: `translate(-50%, -50%) translate(${path.value.labelX}px, ${path.value.labelY + yOffset}px)`,
    '--concept-curve-stroke': String(edgeStyle.value.stroke),
  }
})

function cleanupConceptCurveDragListeners() {
  if (conceptCurveEscCleanup) {
    conceptCurveEscCleanup()
    conceptCurveEscCleanup = null
  }
}

function resetConceptCurveDragState() {
  cleanupConceptCurveDragListeners()
  conceptCurveDragPointerId.value = null
  conceptCurveDragChordMid.value = null
  conceptCurveDragOffset.value = null
  conceptCurveDragMoved.value = false
}

function onConceptCurveHandlePointerDown(e: PointerEvent) {
  if (!canEditConceptCurve.value || e.button !== 0 || !e.isPrimary) return
  e.preventDefault()
  e.stopPropagation()
  const p = path.value as {
    labelX: number
    labelY: number
    chordMidX?: number
    chordMidY?: number
  }
  conceptCurveDragPointerId.value = e.pointerId
  conceptCurveDragChordMid.value = {
    x: p.chordMidX ?? p.labelX,
    y: p.chordMidY ?? p.labelY,
  }
  conceptCurveDragMoved.value = false
  if (e.currentTarget instanceof HTMLElement) {
    e.currentTarget.setPointerCapture(e.pointerId)
  }
  const onEsc = (kb: KeyboardEvent) => {
    if (kb.key === 'Escape') {
      resetConceptCurveDragState()
    }
  }
  window.addEventListener('keydown', onEsc, true)
  conceptCurveEscCleanup = () => {
    window.removeEventListener('keydown', onEsc, true)
  }
}

function onConceptCurveHandlePointerMove(e: PointerEvent) {
  if (conceptCurveDragPointerId.value !== e.pointerId || !conceptCurveDragChordMid.value) return
  e.preventDefault()
  e.stopPropagation()
  const flowPos = screenToFlowCoordinate({ x: e.clientX, y: e.clientY })
  const dx = flowPos.x - conceptCurveDragChordMid.value.x
  const dy = flowPos.y - conceptCurveDragChordMid.value.y
  conceptCurveDragMoved.value = true
  if (Math.hypot(dx, dy) < CONCEPT_CURVE_SNAP_PX) {
    conceptCurveDragOffset.value = { x: 0, y: 0 }
  } else {
    conceptCurveDragOffset.value = { x: dx, y: dy }
  }
}

function onConceptCurveHandlePointerUp(e: PointerEvent) {
  if (conceptCurveDragPointerId.value !== e.pointerId) return
  if (e.pointerType === 'mouse' && e.button !== 0) return
  e.preventDefault()
  e.stopPropagation()
  if (e.currentTarget instanceof HTMLElement && e.currentTarget.hasPointerCapture(e.pointerId)) {
    e.currentTarget.releasePointerCapture(e.pointerId)
  }
  const moved = conceptCurveDragMoved.value
  const offset = conceptCurveDragOffset.value
  resetConceptCurveDragState()
  if (!moved) return
  if (offset && Math.hypot(offset.x, offset.y) >= CONCEPT_CURVE_SNAP_PX) {
    diagramStore.updateConceptMapConnectionCurveOffset(props.id, offset)
  } else {
    diagramStore.updateConceptMapConnectionCurveOffset(props.id, undefined)
  }
}

function onConceptCurveHandlePointerCancel(e: PointerEvent) {
  if (conceptCurveDragPointerId.value !== e.pointerId) return
  if (e.currentTarget instanceof HTMLElement && e.currentTarget.hasPointerCapture(e.pointerId)) {
    e.currentTarget.releasePointerCapture(e.pointerId)
  }
  resetConceptCurveDragState()
}

function onConceptCurveHandleDoubleClick() {
  if (!canEditConceptCurve.value) return
  resetConceptCurveDragState()
  diagramStore.updateConceptMapConnectionCurveOffset(props.id, undefined)
}

onUnmounted(() => {
  cleanupConceptCurveDragListeners()
  if (conceptEdgeHoverTimer !== null) {
    clearTimeout(conceptEdgeHoverTimer)
    conceptEdgeHoverTimer = null
  }
})
</script>

<template>
  <!-- Concept map: two segments with clickable arrowhead toggles -->
  <template v-if="isConceptMap && pathSegments">
    <defs>
      <!-- Forward: right-pointing triangle tip sits flush on the node border -->
      <marker
        :id="conceptMapMarkerId"
        markerWidth="10"
        markerHeight="10"
        refX="9.5"
        refY="5"
        orient="auto"
        markerUnits="userSpaceOnUse"
      >
        <path
          d="M0,0 L0,10 L10,5 z"
          :fill="edgeStyle.stroke"
        />
      </marker>
      <!-- Backward: left-pointing mirror tip sits flush on the source border -->
      <marker
        :id="conceptMapMarkerBackwardId"
        markerWidth="10"
        markerHeight="10"
        refX="0.5"
        refY="5"
        orient="auto"
        markerUnits="userSpaceOnUse"
      >
        <path
          d="M10,0 L10,10 L0,5 z"
          :fill="edgeStyle.stroke"
        />
      </marker>
    </defs>
    <!-- Hit area: invisible wider stroke for easier clicking -->
    <path
      :id="`${id}-segment1-hit`"
      class="curved-edge-segment-hit"
      :d="pathSegments.segment1"
      :style="hitAreaStyle"
      pointer-events="stroke"
      cursor="pointer"
      @pointerenter="onConceptEdgeHoverEnter"
      @pointerleave="onConceptEdgeHoverLeave"
      @click.stop="handleSegment1Click"
    />
    <path
      :id="`${id}-segment1`"
      class="vue-flow__edge-path curved-edge curved-edge-segment"
      :d="pathSegments.segment1"
      :style="edgeStyle"
      :marker-start="sourceMarkerStart"
      pointer-events="none"
    />
    <path
      :id="`${id}-segment2-hit`"
      class="curved-edge-segment-hit"
      :d="pathSegments.segment2"
      :style="hitAreaStyle"
      pointer-events="stroke"
      cursor="pointer"
      @pointerenter="onConceptEdgeHoverEnter"
      @pointerleave="onConceptEdgeHoverLeave"
      @click.stop="handleSegment2Click"
    />
    <path
      :id="`${id}-segment2`"
      class="vue-flow__edge-path curved-edge curved-edge-segment"
      :d="pathSegments.segment2"
      :style="edgeStyle"
      :marker-end="targetMarkerEnd"
      pointer-events="none"
    />
  </template>

  <!-- Concept map edge from relationship label: single path with fixed target arrow -->
  <template v-else-if="isLinkedFromRelationship">
    <defs>
      <marker
        :id="conceptMapMarkerId"
        markerWidth="10"
        markerHeight="10"
        refX="9.5"
        refY="5"
        orient="auto"
        markerUnits="userSpaceOnUse"
      >
        <path
          d="M0,0 L0,10 L10,5 z"
          :fill="edgeStyle.stroke"
        />
      </marker>
    </defs>
    <path
      :id="`${id}-linked-hit`"
      class="curved-edge-segment-hit"
      :d="path.edgePath"
      :style="hitAreaStyle"
      pointer-events="stroke"
      cursor="pointer"
      @click.stop="onConceptMapCurveHitClick"
    />
    <path
      :id="id"
      class="vue-flow__edge-path curved-edge"
      :d="path.edgePath"
      :style="edgeStyle"
      :marker-end="`url(#${conceptMapMarkerId})`"
      pointer-events="none"
    />
  </template>

  <!-- Non-concept map: single path -->
  <path
    v-else
    :id="id"
    class="vue-flow__edge-path curved-edge"
    :d="path.edgePath"
    :style="edgeStyle"
    :marker-end="markerEnd"
    @pointerenter="isAssociation && setAssociationLineHover(id)"
    @pointerleave="isAssociation && setAssociationLineHover(null)"
  />

  <!--
    Tab rec direction overlay (concept map only).
    A single unsplit bezier spanning source → target so the marching-ant animation
    flows cleanly from A to B without the discontinuity that comes from animating
    the two independently-phased segment paths.
    Invisible by default; the green ant line is applied only via the
    .vue-flow__edge.tab-rec-active CSS rule in diagramCanvas.css.
  -->
  <path
    v-if="isConceptMap"
    class="curved-edge-tab-rec-overlay"
    :d="path.edgePath"
    fill="none"
    pointer-events="none"
  />

  <MindMapAssociationEdgeChrome
    v-if="isAssociation"
    :connection-id="id"
    :edge-path="path.edgePath"
    :label-x="path.labelX"
    :label-y="path.labelY"
    :stroke="String(edgeStyle.stroke)"
    :stroke-width="Number(edgeStyle.strokeWidth)"
    :stroke-dasharray="String(edgeStyle.strokeDasharray)"
    :selected="isEdgeSelected"
    :arrowhead-direction="arrowheadDirection"
  />

  <!-- Concept map manual Bézier curve control handle (selected edge only) -->
  <EdgeLabelRenderer v-if="showConceptCurveHandle">
    <button
      type="button"
      class="concept-curve-handle nodrag nopan absolute"
      :class="{
        'is-curved': hasManualConceptCurve || isDraggingConceptCurve,
        'is-dragging': isDraggingConceptCurve,
      }"
      data-mg-concept-curve-handle
      :style="conceptCurveHandleStyle"
      :title="conceptCurveHandleTitle"
      :aria-label="conceptCurveHandleTitle"
      @pointerenter="onConceptEdgeHoverEnter"
      @pointerleave="onConceptEdgeHoverLeave"
      @click.stop
      @pointerdown.stop="onConceptCurveHandlePointerDown"
      @pointermove.stop="onConceptCurveHandlePointerMove"
      @pointerup.stop="onConceptCurveHandlePointerUp"
      @pointercancel.stop="onConceptCurveHandlePointerCancel"
      @dblclick.stop.prevent="onConceptCurveHandleDoubleClick"
    />
  </EdgeLabelRenderer>

  <!-- Edge label: concept map = editable, others = static box.
       Edges linked from a relationship label or bipartite linking-phrase legs stay label-free. -->
  <EdgeLabelRenderer v-if="showEdgeLabel">
    <div
      class="edge-label-wrapper absolute"
      :style="{
        transform: `translate(-50%, -50%) translate(${path.labelX}px, ${path.labelY}px)`,
      }"
    >
      <div
        v-show="isConceptMap && isEdgeSelected && !isEditing"
        class="concept-rel-link-icon concept-rel-link-handle absolute nodrag"
        data-mg-concept-link-handle
        @pointerdown.capture="onRelLinkHandlePointerDown"
      >
        <ElIcon
          :size="20"
          class="text-blue-500 concept-rel-link-icon-inner"
          :data-source-node-id="source"
        >
          <Menu />
        </ElIcon>
      </div>
      <div
        class="edge-label"
        :class="{
          'edge-label-concept-map': isRelationshipLabel,
          'edge-label-box': !isRelationshipLabel,
          'edge-label-selected': isRelationshipLabel && isEdgeSelected,
          'pointer-events-none': !isRelationshipLabel,
          nopan: isRelationshipLabel,
          'cursor-text': isRelationshipLabel && !isEditing && !isTopicRootLabelLocked,
          'cursor-default': isConceptMap && isTopicRootLabelLocked,
        }"
        :style="{
          color: isConceptMap ? relationshipColor : undefined,
          pointerEvents: isRelationshipLabel ? 'auto' : undefined,
        }"
        @pointerenter="isAssociation && setAssociationLineHover(id)"
        @pointerleave="isAssociation && setAssociationLineHover(null)"
        @click.stop="handleLabelClick"
        @dblclick.stop="startEditing()"
      >
        <span>
          <input
            v-if="isRelationshipLabel && isEditing"
            ref="inputRef"
            v-model="editText"
            type="text"
            class="edge-label-input"
            :placeholder="relationshipPlaceholder"
            @blur="saveLabel"
            @keydown="handleKeydown"
          />
          <span
            v-else
            :class="{
              'edge-label-placeholder':
                isRelationshipLabel && !data?.label?.trim() && !isGenerating,
            }"
          >
            {{
              data?.label?.trim()
                ? data.label
                : isGenerating
                  ? (t('diagram.aiGenerating', 'AI...') as string)
                  : isRelationshipLabel
                    ? relationshipPlaceholder
                    : ''
            }}
          </span>
        </span>
      </div>
    </div>
  </EdgeLabelRenderer>
</template>

<style scoped>
.curved-edge {
  fill: none;
  transition: stroke 0.2s ease;
}

.curved-edge:hover {
  stroke: #64748b;
}

.curved-edge-segment:hover {
  stroke: #64748b;
}

.curved-edge-segment-hit {
  fill: none;
  transition: none;
}

.edge-label {
  font-size: 11px;
  white-space: nowrap;
}

.edge-label-box {
  background-color: white;
  padding: 4px 8px;
  border-radius: 4px;
  color: #4b5563;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1);
}

.edge-label-placeholder {
  color: #9ca3af;
}

.dark .edge-label-placeholder {
  color: #6b7280;
}

.edge-label.edge-label-concept-map {
  background: transparent;
  padding: 2px 6px;
  min-width: 28px;
  min-height: 22px;
  border-radius: 2px;
}

.dark .edge-label-concept-map {
  background: transparent;
}

.concept-rel-link-icon {
  bottom: 100%;
  left: 50%;
  margin-bottom: 1px;
  transform: translateX(-50%);
  z-index: 10;
  pointer-events: none;
}

.concept-rel-link-handle {
  touch-action: none;
}

.concept-rel-link-icon-inner {
  pointer-events: auto;
  cursor: grab;
}

.concept-rel-link-icon-inner:active {
  cursor: grabbing;
}

.edge-label.edge-label-concept-map.edge-label-selected {
  outline: 1px solid #3b82f6;
  outline-offset: 1px;
}

.edge-label-input {
  width: 60px;
  min-width: 40px;
  max-width: 100px;
  padding: 2px 4px;
  font-size: 11px;
  border: 1px solid #94a3b8;
  border-radius: 2px;
  background: white;
  color: #333;
  outline: none;
}

.dark .edge-label-input {
  background: #374151;
  border-color: #6b7280;
  color: #e5e7eb;
}

.concept-curve-handle {
  z-index: 15;
  width: 14px;
  height: 14px;
  padding: 0;
  border-radius: 9999px;
  border: 2px solid var(--concept-curve-stroke, #4a72d4);
  background: #ffffff;
  box-shadow: 0 1px 4px rgba(15, 23, 42, 0.22);
  pointer-events: auto;
  cursor: grab;
  touch-action: none;
  transition:
    transform 0.08s ease,
    background-color 0.12s ease,
    box-shadow 0.12s ease;
}

.concept-curve-handle:hover {
  box-shadow: 0 0 0 3px rgba(74, 114, 212, 0.22);
}

.concept-curve-handle.is-curved {
  background: var(--concept-curve-stroke, #4a72d4);
  border-color: #ffffff;
  box-shadow: 0 0 0 1.5px var(--concept-curve-stroke, #4a72d4);
}

.concept-curve-handle.is-dragging {
  cursor: grabbing;
  box-shadow: 0 0 0 4px rgba(74, 114, 212, 0.28);
}
</style>
