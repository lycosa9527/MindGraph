<script setup lang="ts">
/**
 * DiagramCanvas - Vue Flow wrapper for MindGraph diagrams
 * Provides unified interface for all diagram types with drag-drop, zoom, and pan
 *
 * Two-View Zoom System:
 * - fitToFullCanvas(): Fits diagram to full canvas (no panel space reserved)
 * - fitWithPanel(): Fits diagram with space reserved for right-side panels
 * - Mind map v2: fit-to-canvas on enter; no auto-refit while editing (manual zoom).
 * - Legacy mind maps: assistive fit on enter and when node count changes.
 * - Desktop concept maps: manual zoom; IHMC cmap imports trigger one-shot fit on init.
 *
 * SVG text / RTL: primary labels use InlineEditableText (HTML, dir=auto). Decorative
 * overlays (brace/tree/bridge) use SVG <text>; bidi for all-RTL strings can be weaker
 * in some browsers — if reported, consider foreignObject + HTML for those labels.
 */
import { computed, onMounted, onUnmounted, provide, ref, toRef, toValue, unref, watch } from 'vue'

import { Background } from '@vue-flow/background'
import { type GraphNode, SelectionMode, VueFlow, useVueFlow } from '@vue-flow/core'
import { MiniMap } from '@vue-flow/minimap'

import { storeToRefs } from 'pinia'

import {
  diagramRibbonCapabilities,
  isThinkingMapDiagramType,
} from '@/canvas-ribbon/diagramRibbonCapabilities'
import { showsNodeFloatingAiSubgraph } from '@/canvas-ribbon/nodeFloatingAiSubgraph'
import { CanvasNodeFloatingToolbar } from '@/components/canvas'
import CanvasNodeImageGenerateRing from '@/components/canvas/CanvasNodeImageGenerateRing.vue'
import CanvasWorksheetTextModal from '@/components/canvas/CanvasWorksheetTextModal.vue'
import MindMapNodeExplainBubble from '@/components/canvas/MindMapNodeExplainBubble.vue'
import MindMapNodeExplainResearchPanel from '@/components/canvas/MindMapNodeExplainResearchPanel.vue'
import { openConceptMapBrainstorm } from '@/composables/aiBrainstorm/openConceptMapBrainstorm'
import { openThinkingMapAiExpand } from '@/composables/aiBrainstorm/openThinkingMapAiExpand'
import { useWorksheetCompareSources } from '@/composables/canvas/useWorksheetCompareSources'
import {
  WorksheetCompareSourcesMissingError,
  captureWorksheetComparePair,
} from '@/composables/canvas/worksheetCompareCapture'
import {
  type FloatingToolbarSize,
  formatBrushActive,
  useCanvasNodeChromeOverlayGate,
  useFollowNodeStyleToolbar,
  useNodeFloatingToolbarPosition,
} from '@/composables/canvasToolbar'
import { registerDiagramLayoutRecalcSession } from '@/composables/core/diagramLayoutRecalcBootstrap'
import { eventBus } from '@/composables/core/useEventBus'
import { useLanguage } from '@/composables/core/useLanguage'
import { ensureMarkdownRenderer } from '@/composables/core/useMarkdown'
import { useNotifications } from '@/composables/core/useNotifications'
import { useTheme } from '@/composables/core/useTheme'
import { useDiagramCanvasFontFaces } from '@/composables/diagram/useDiagramCanvasFontFaces'
import { diagramSessionRef, useDiagramSession } from '@/composables/diagram/useDiagramSession'
import {
  diagramCanvasGridConfig,
  diagramCanvasZoomConfig,
  useConceptMapCmapMeasuredLayoutRelax,
  useDiagramCanvasConceptMapLink,
  useDiagramCanvasContextMenu,
  useDiagramCanvasDragSnap,
  useDiagramCanvasEventBus,
  useDiagramCanvasExport,
  useDiagramCanvasFit,
  useDiagramCanvasMobileTouch,
  useDiagramCanvasNodeExplain,
  useDiagramCanvasNodeSync,
  useDiagramCanvasNodesEdges,
  useDiagramCanvasVueFlowHandlers,
  useDiagramCanvasVueFlowUi,
  useDiagramFollowNodeDismiss,
  useFoldableCanvasRefit,
} from '@/composables/diagramCanvas'
import { useDiagramCanvasMindMapBrainstormDrop } from '@/composables/diagramCanvas/useDiagramCanvasMindMapBrainstormDrop'
import { useDiagramCanvasTrackpadWheel } from '@/composables/diagramCanvas/useDiagramCanvasTrackpadWheel'
import { useGlassesCanvasRemote } from '@/composables/diagramCanvas/useGlassesCanvasRemote'
import { useBranchMoveDrag } from '@/composables/editor/useBranchMoveDrag'
import {
  CONCEPT_MAP_GENERATING_KEY,
  useConceptMapRelationship,
} from '@/composables/editor/useConceptMapRelationship'
import { useMindMapSubgraphSuggest } from '@/composables/editor/useMindMapSubgraphSuggest'
import {
  consumeKittyPendingDesktopExplain,
  peekKittyPendingDesktopExplain,
  shouldFlushKittyPendingDesktopExplain,
} from '@/composables/kitty/kittyPendingCanvasAction'
import {
  abortCanvasNodeImageGeneration,
  useCanvasNodeImageGeneration,
} from '@/composables/mindMap/canvasNodeImageGeneration'
import { MIND_MAP_CANVAS_VARIANT_KEY } from '@/composables/mindMap/mindMapCanvasVariantKey'
import {
  dragPracticeDropOnNode,
  dragPracticePicking,
  isDragPracticeDropActive,
  noteDragPracticeWrongDrop,
  useDragPracticeKeyboard,
} from '@/composables/mindMap/useDragPractice'
import {
  useLearningSheetCustomMode,
  useLearningSheetPickKeyboard,
} from '@/composables/mindMap/useLearningSheetCustomMode'
import { useMindMapCanvasVisuals } from '@/composables/mindMap/useMindMapCanvasVisuals'
import { useMindMapConnectorDebugLog } from '@/composables/mindMap/useMindMapConnectorDebugLog'
import { useMindMapMultiLinePaste } from '@/composables/mindMap/useMindMapMultiLinePaste'
import {
  diagramPresentationReadOnlyRef,
  resolvePresentationTeleportTarget,
} from '@/composables/presentation/presentationDiagramEdit'
import {
  noteTrainingDragWrongDrop,
  trainingDragDropActive,
  trainingDragDropOnNode,
} from '@/composables/training/trainingDragKnock'
import type {
  CanvasExportAnswerMode,
  CanvasExportColorMode,
  CanvasExportLayout,
} from '@/config/canvasExportOptions'
import {
  type CanvasInputMode,
  canvasInputUsesSlash,
  shouldAttachCanvasTouchLayer,
} from '@/config/canvasInputMode'
import {
  type CanvasWorksheetTextOptions,
  isWorksheetCompareMode,
} from '@/config/canvasWorksheetText'
import { LEARNING_SHEET_HAMMER_CURSOR } from '@/config/learningSheetCursor'
import { DEFAULT_PRESENTATION_HIGHLIGHTER_COLOR } from '@/config/presentationHighlighter'
import { useCanvasExportStore } from '@/stores/canvasExport'
import { isDiagramPresentationReadOnly } from '@/stores/diagram/presentationReadOnlyGuard'
import { usePanelsStore } from '@/stores/panels'
import { usePresentationPointerStore } from '@/stores/presentationPointer'
import { useSavedDiagramsStore } from '@/stores/savedDiagrams'
import { useTrainingBuilderStore } from '@/stores/trainingBuilder'
import { type MindMapCanvasMode, useUIStore } from '@/stores/ui'
import type { MindGraphNode, PresentationHighlightStroke, PresentationToolId } from '@/types'
import { loadImageElement } from '@/utils/diagramPdfExport'
import {
  beginExportSavePrompt,
  canvasExportSuggestedFilename,
  clearPendingExportSave,
} from '@/utils/exportSavePicker'
import { isMindgraphHeadlessExportSurface } from '@/utils/headlessExportSession'
import { isMindMapConnectorDebugEnabled } from '@/utils/mindMapConnectorDebugLevel'
import { isMindMapSummaryNodeId } from '@/utils/mindMapSummary'

import BraceMapDirectionalAddOverlay from './BraceMapDirectionalAddOverlay.vue'
import BraceOverlay from './BraceOverlay.vue'
import BridgeOverlay from './BridgeOverlay.vue'
import ContextMenu from './ContextMenu.vue'
import DiagramCanvasZoomPaneOverlays from './DiagramCanvasZoomPaneOverlays.vue'
import DoubleBubbleDirectionalAddOverlay from './DoubleBubbleDirectionalAddOverlay.vue'
import FlowMapDirectionalAddOverlay from './FlowMapDirectionalAddOverlay.vue'
import LearningSheetOverlay from './LearningSheetOverlay.vue'
import MindMapSummaryOverlay from './MindMapSummaryOverlay.vue'
import PresentationHighlightOverlay from './PresentationHighlightOverlay.vue'
import TreeMapDirectionalAddOverlay from './TreeMapDirectionalAddOverlay.vue'
import TreeMapOverlay from './TreeMapOverlay.vue'
import './diagramCanvas.css'
import { diagramCanvasEdgeTypesLegacy } from './diagramCanvasEdgeTypesLegacy'
import { diagramCanvasEdgeTypesMindMapV2 } from './diagramCanvasEdgeTypesMindMapV2'
import './diagramCanvasExportOutline.css'
import { diagramCanvasEdgeTypes, diagramCanvasNodeTypes } from './diagramCanvasVueFlowTypes'

interface Props {
  /** Locks mind map rendering when mounted via MindMapV2Canvas. */
  mindMapVariant?: MindMapCanvasMode
  showBackground?: boolean
  showMinimap?: boolean
  fitViewOnInit?: boolean
  /**
   * Concept maps: when fitViewOnInit is false, zoom to the topic on first init only if true.
   * Desktop canvas leaves this false (default viewport). Mobile passes true so small screens
   * center the topic on first paint.
   */
  conceptMapInitialTopicFit?: boolean
  handToolActive?: boolean
  presentationPointerEditMode?: boolean
  presentationHandPanMode?: boolean
  collabLockedNodeIds?: string[]
  mindMapSlideFocusNodeId?: string | null
  mindMapSlideDimFocusNodeIds?: Set<string> | null
  panOnDragButtons?: number[] | null
  /**
   * Laptop: click selects, drag a node, drag to box-select, two-finger pad swipe pans, pinch zooms.
   * Mobile: one finger pans. Tablet / board: long-press then drag, two fingers pan, slash.
   * Mouse: click, wheel zoom, hold the wheel to pan, slash.
   */
  inputMode?: CanvasInputMode
  /** Two-finger horizontal swipe flips mind-map slides (when the slide HUD is up). */
  enableTwoFingerSlideSwipe?: boolean
  presentationRailOpen?: boolean
  presentationSideToolbarVisible?: boolean
  /** Fit the diagram to this host. Skips editor chrome insets. */
  tightFit?: boolean
  /** Select, pan, and zoom only. Nodes stay put and text stays locked. */
  browseMode?: boolean
}

const { t } = useLanguage()
const notify = useNotifications()
const props = withDefaults(defineProps<Props>(), {
  showBackground: true,
  showMinimap: false,
  fitViewOnInit: true,
  conceptMapInitialTopicFit: false,
  handToolActive: false,
  presentationPointerEditMode: false,
  presentationHandPanMode: false,
  collabLockedNodeIds: () => [],
  mindMapSlideFocusNodeId: null,
  mindMapSlideDimFocusNodeIds: null,
  panOnDragButtons: null,
  inputMode: 'laptop',
  enableTwoFingerSlideSwipe: false,
  presentationRailOpen: false,
  presentationSideToolbarVisible: true,
  tightFit: false,
  browseMode: false,
})

const presentationHighlightStrokes = defineModel<PresentationHighlightStroke[]>(
  'presentationHighlightStrokes',
  { default: () => [] }
)

const presentationTool = defineModel<PresentationToolId>('presentationTool', {
  default: 'laser',
})

const presentationHighlighterColor = defineModel<string>('presentationHighlighterColor', {
  default: DEFAULT_PRESENTATION_HIGHLIGHTER_COLOR,
})

const presentationPenColor = defineModel<string>('presentationPenColor', {
  default: 'rgba(239, 68, 68, 0.92)',
})

const presentationStrokeEraserActive = defineModel<boolean>('presentationStrokeEraserActive', {
  default: false,
})

const emit = defineEmits<{
  (e: 'nodeClick', node: MindGraphNode): void
  (e: 'nodeDoubleClick', node: MindGraphNode): void
  (e: 'nodeDragStop', node: MindGraphNode): void
  (e: 'selectionChange', nodes: MindGraphNode[]): void
  (e: 'paneClick'): void
}>()

const diagramStore = useDiagramSession()
useDiagramCanvasFontFaces()
const mindMapBulkLoading = diagramSessionRef(diagramStore, 'mindMapBulkLoading')
const layoutMeasureSettling = diagramSessionRef(diagramStore, 'layoutMeasureSettling')
const savedDiagramsStore = useSavedDiagramsStore()
const panelsStore = usePanelsStore()
const uiStore = useUIStore()
const canvasExportStore = useCanvasExportStore()
const exportCapturing = computed(() => canvasExportStore.exportSessionActive)

watch(
  exportCapturing,
  (frozen) => {
    document.documentElement.classList.toggle('mg-export-capturing', frozen)
    if (!frozen) return
    const active = document.activeElement
    if (!(active instanceof HTMLElement)) return
    if (
      active.closest(
        '.diagram-canvas, .vue-flow, .inline-edit-input, .inline-edit-wrapper, .node-floating-toolbar'
      )
    ) {
      active.blur()
    }
  },
  { immediate: true }
)

const { generateRelationship, generatingConnectionIds, regenerateForNodeIfNeeded } =
  useConceptMapRelationship()
provide(CONCEPT_MAP_GENERATING_KEY, generatingConnectionIds)

const { backgroundColor } = useTheme({
  diagramType: computed(() => diagramStore.type),
})

const vueFlowWrapper = ref<HTMLElement | null>(null)
const canvasContainer = ref<HTMLElement | null>(null)

const {
  onNodesChange,
  onNodeClick,
  onNodeDoubleClick,
  onNodeDragStop,
  fitView,
  fitBounds,
  getNodes: getVueFlowNodes,
  setViewport,
  getViewport,
  setMinZoom,
  screenToFlowCoordinate,
  selectionKeyCode: vueFlowSelectionKeyCode,
} = useVueFlow(diagramStore.vueFlowId)
useDiagramCanvasDragSnap(diagramStore.vueFlowId)

function getVueFlowNodesForOverlays(): GraphNode[] {
  return unref(getVueFlowNodes) as GraphNode[]
}

const branchMove = useBranchMoveDrag({
  allowNodeMove: () =>
    !exportCapturing.value &&
    ((!props.presentationRailOpen && !props.handToolActive) ||
      (props.presentationRailOpen && props.presentationPointerEditMode)),
  touchDragStartsOnMove: () => props.inputMode === 'laptop',
})
provide('branchMove', branchMove)

const presentationHighlighterStrokeScale = computed(() =>
  presentationTool.value === 'highlighter' ? 1.42 : 1
)

const presentationPointerStore = usePresentationPointerStore()
const { highlighterScale, penScale } = storeToRefs(presentationPointerStore)

const presentationStrokePointerScale = computed(() => {
  const t = presentationTool.value
  if (t === 'highlighter') {
    return highlighterScale.value
  }
  if (t === 'pen') {
    return penScale.value
  }
  return 1
})

const enableTouchPanPinch = computed(() =>
  shouldAttachCanvasTouchLayer(
    props.inputMode,
    typeof navigator === 'undefined' ? 0 : navigator.maxTouchPoints
  )
)

/** Zoom-bar hand or presentation hand: grab-pan the canvas. */
const useHandToolPanClass = computed(
  () => props.presentationHandPanMode || (props.handToolActive && !props.presentationRailOpen)
)

const {
  presentationStrokeToolActive,
  presentationStrokeColor,
  effectivePanOnDrag,
  presentationToolIsNotTimer,
  nodesDraggable,
  elementsSelectable,
  selectNodesOnDrag,
  selectionKeyCode,
  panOnScroll,
  zoomOnScroll,
  zoomOnPinch,
  vueFlowBackgroundClasses,
} = useDiagramCanvasVueFlowUi({
  diagramStore,
  presentationRailOpen: toRef(props, 'presentationRailOpen'),
  handToolActive: toRef(props, 'handToolActive'),
  presentationPointerEditMode: toRef(props, 'presentationPointerEditMode'),
  presentationHandPanMode: toRef(props, 'presentationHandPanMode'),
  browseMode: toRef(props, 'browseMode'),
  panOnDragButtons: toRef(props, 'panOnDragButtons'),
  enableTouchPanPinch,
  presentationTool,
  presentationHighlighterColor,
  presentationPenColor,
  interactionFrozen: exportCapturing,
  handToolPan: useHandToolPanClass,
  inputMode: toRef(props, 'inputMode'),
})

// Vue Flow 1.48's prop only accepts boolean | null, and null would clear this.
watch(
  selectionKeyCode,
  (key) => {
    vueFlowSelectionKeyCode.value = key
  },
  { immediate: true }
)

/** Phone page, tablet / board, or a laptop with a touch screen. */
const canvasTouchGesturesActive = computed(
  () =>
    enableTouchPanPinch.value ||
    (Array.isArray(props.panOnDragButtons) && props.panOnDragButtons.length > 0)
)

const presentationDiagramEditLocked = computed(
  () => diagramPresentationReadOnlyRef.value || toValue(diagramStore.isReadonly)
)

const presentationStrokeOverlayMode = computed((): 'pen' | 'highlighter' | 'eraser' => {
  if (presentationStrokeEraserActive.value) return 'eraser'
  return presentationTool.value === 'pen' ? 'pen' : 'highlighter'
})

const presentationTeleportTarget = computed(() => resolvePresentationTeleportTarget())

const { nodes, edges, nodesLength } = useDiagramCanvasNodesEdges({
  diagramStore,
  branchMove,
  collabLockedNodeIds: () => props.collabLockedNodeIds,
  mindMapSlideFocusNodeId: () => props.mindMapSlideFocusNodeId,
  mindMapSlideDimFocusNodeIds: () => props.mindMapSlideDimFocusNodeIds,
})
useDiagramCanvasNodeSync(diagramStore.vueFlowId, nodes)

provide(
  MIND_MAP_CANVAS_VARIANT_KEY,
  computed(() => props.mindMapVariant ?? null)
)

const useMindMapV2 = useMindMapCanvasVisuals()

const resolvedEdgeTypes = computed(() => {
  if (props.mindMapVariant === 'legacy') {
    return diagramCanvasEdgeTypesLegacy
  }
  if (props.mindMapVariant === 'v2') {
    return diagramCanvasEdgeTypesMindMapV2
  }
  const isMindMap = diagramStore.type === 'mindmap' || diagramStore.type === 'mind_map'
  if (isMindMap && useMindMapV2.value) {
    return diagramCanvasEdgeTypesMindMapV2
  }
  if (isMindMap) {
    return diagramCanvasEdgeTypesLegacy
  }
  return diagramCanvasEdgeTypes
})

const mindMapConnectorDebugEnabled = computed(
  () =>
    isMindMapConnectorDebugEnabled() &&
    useMindMapV2.value &&
    (diagramStore.type === 'mindmap' || diagramStore.type === 'mind_map')
)
useMindMapConnectorDebugLog({
  enabled: mindMapConnectorDebugEnabled,
  containerRef: canvasContainer,
  screenToFlowCoordinate,
})

const { handlePaste: handleMindMapMultiLinePaste } = useMindMapMultiLinePaste()

function onCanvasPaste(event: ClipboardEvent): void {
  if (isDiagramPresentationReadOnly(diagramStore)) return
  if (diagramStore.canPaste) {
    event.preventDefault()
    const anchor = diagramStore.selectedNodes[0]
    diagramStore.pasteClipboardAt({ anchorNodeId: anchor })
    return
  }
  if (!useMindMapV2.value) return
  handleMindMapMultiLinePaste(event)
}

const { isPickActive: isLearningSheetPickActive } = useLearningSheetCustomMode()
const hammerPickCursor = LEARNING_SHEET_HAMMER_CURSOR
const hammerCursorOn = computed(() => isLearningSheetPickActive.value || dragPracticePicking.value)
useLearningSheetPickKeyboard()
useDragPracticeKeyboard()

watch(
  hammerCursorOn,
  (active) => {
    document.documentElement.classList.toggle('mg-learning-sheet-pick', active)
    if (active) {
      document.documentElement.style.setProperty('--mg-hammer-cursor', hammerPickCursor)
    } else {
      document.documentElement.style.removeProperty('--mg-hammer-cursor')
    }
  },
  { immediate: true }
)

function onCanvasChipDragOver(event: DragEvent): void {
  const dropActive = trainingDragDropActive.value || isDragPracticeDropActive()
  if (!dropActive) return
  const node = event.target instanceof Element ? event.target.closest('.vue-flow__node') : null
  if (!node) return
  event.preventDefault()
  if (event.dataTransfer) event.dataTransfer.dropEffect = 'copy'
}

function onCanvasChipDrop(event: DragEvent): void {
  const node = event.target instanceof Element ? event.target.closest('.vue-flow__node') : null
  const nodeId = node?.getAttribute('data-id') ?? ''
  if (!nodeId) return
  const given = event.dataTransfer?.getData('text/plain') ?? ''
  if (trainingDragDropActive.value) {
    event.preventDefault()
    const matched = trainingDragDropOnNode(nodeId, given)
    if (!matched) noteTrainingDragWrongDrop(nodeId)
    return
  }
  if (isDragPracticeDropActive()) {
    event.preventDefault()
    const chipId = event.dataTransfer?.getData('application/x-mg-drag-practice') ?? ''
    const matched = dragPracticeDropOnNode(nodeId, given, chipId)
    if (!matched) noteDragPracticeWrongDrop(nodeId)
  }
}

const { followEnabled: followNodeStyleToolbar } = useFollowNodeStyleToolbar()
const { previewing: trainingPreviewing } = storeToRefs(useTrainingBuilderStore())

const floatingToolbarNodeIds = computed(() => {
  if (
    !useMindMapV2.value &&
    !isThinkingMapDiagramType(diagramStore.type) &&
    diagramStore.type !== 'concept_map'
  ) {
    return []
  }
  return diagramStore.selectedNodes.filter((id) => !isMindMapSummaryNodeId(id))
})

const overlayBlocksNodeChrome = useCanvasNodeChromeOverlayGate()

const floatingToolbarEnabled = computed(
  () =>
    followNodeStyleToolbar.value &&
    floatingToolbarNodeIds.value.length > 0 &&
    !trainingPreviewing.value
)

const floatingToolbarAnchorId = computed(() => floatingToolbarNodeIds.value[0] ?? null)

const floatingToolbarShowAiSubgraph = computed(() =>
  showsNodeFloatingAiSubgraph(diagramStore.type, useMindMapV2.value, floatingToolbarAnchorId.value)
)

const floatingToolbarSize = ref<FloatingToolbarSize | null>(null)

const { position: floatingToolbarPosition, scheduleMeasure: scheduleFloatingToolbarMeasure } =
  useNodeFloatingToolbarPosition({
    containerRef: canvasContainer,
    selectedNodeIds: floatingToolbarNodeIds,
    enabled: floatingToolbarEnabled,
    toolbarSize: floatingToolbarSize,
  })

function handleFloatingToolbarSizeChange(size: FloatingToolbarSize | null): void {
  floatingToolbarSize.value = size
}

watch(
  () => {
    const selected = floatingToolbarNodeIds.value
    if (selected.length === 0) return ''
    const selectedSet = new Set(selected)
    return nodes.value
      .filter((n) => selectedSet.has(n.id))
      .map((n) => `${n.id}:${n.position?.x ?? 0}:${n.position?.y ?? 0}`)
      .join('|')
  },
  () => {
    scheduleFloatingToolbarMeasure()
  }
)

const {
  nodeExplainVisible,
  nodeExplainPinned,
  nodeExplainTarget,
  nodeExplainText,
  nodeExplainThinking,
  nodeExplainThinkingDone,
  nodeExplainSources,
  nodeExplainImages,
  nodeExplainResearchSide,
  nodeExplainError,
  nodeExplainLoading,
  explainBubblePosition,
  closeNodeExplain,
  handleExplainBubbleSizeChange,
  handleFloatingToolbarExplainNode,
  scheduleExplainBubbleMeasure,
  openNodeExplain,
} = useDiagramCanvasNodeExplain({
  canvasContainer,
  nodes,
  floatingToolbarAnchorId,
})

const { generatingNodeId: nodeImageGeneratingNodeId } = useCanvasNodeImageGeneration()

const { isGenerating: subgraphGenerating, generateSubgraph } = useMindMapSubgraphSuggest()

function runAiSubgraph(nodeId: string | null): void {
  if (!diagramRibbonCapabilities(diagramStore.type, useMindMapV2.value).subgraph) return
  if (diagramStore.type === 'concept_map') {
    if (nodeId) openConceptMapBrainstorm()
    return
  }
  if (isThinkingMapDiagramType(diagramStore.type)) {
    if (nodeId) openThinkingMapAiExpand(nodeId)
    return
  }
  void generateSubgraph(nodeId)
}

async function handleAiSubgraphGenerate() {
  runAiSubgraph(floatingToolbarAnchorId.value)
}

const {
  isFittedForPanel,
  handleViewportChange,
  handleNodesInitialized,
  fitToFullCanvas,
  fitWithPanel,
  fitDiagram,
  fitForExport,
  fitToNodes,
  ensureNodeVisibleInSafeFraction,
  scheduleFitAfterStructuralNodeChange,
  clearFitTimersOnUnmount,
} = useDiagramCanvasFit({
  fitView,
  fitBounds,
  getNodes: () => unref(getVueFlowNodes),
  setViewport,
  getViewport,
  canvasContainer,
  diagramStore,
  panelsStore,
  fitViewOnInit: toRef(props, 'fitViewOnInit'),
  conceptMapInitialTopicFit: toRef(props, 'conceptMapInitialTopicFit'),
  presentationRailOpen: toRef(props, 'presentationRailOpen'),
  presentationSideToolbarVisible: toRef(props, 'presentationSideToolbarVisible'),
  presentationToolIsNotTimer,
  nodesLength,
  tightFit: toRef(props, 'tightFit'),
})

useFoldableCanvasRefit(canvasContainer, () => {
  fitDiagram(false)
})

useGlassesCanvasRemote({
  getViewport,
  setViewport,
  fit: () => {
    fitToFullCanvas(true)
  },
})

const {
  getExportContainer,
  getExportTitle,
  exportByFormat,
  capturePngBlob,
  copyPngToClipboard,
  captureWorksheetPreviewPng,
} = useDiagramCanvasExport({
  vueFlowWrapper,
  diagramStore,
  fitForExport,
  getViewport,
  setViewport,
})

const {
  exportOptions,
  worksheetTextOptions,
  worksheetTextModalOpen,
  worksheetModalPreferLearningSheet,
} = storeToRefs(canvasExportStore)

const { labelForSlot: worksheetCompareLabelForSlot } = useWorksheetCompareSources(
  computed(() => worksheetTextModalOpen.value)
)

async function rasterizeLiveForCompare(preview?: {
  colorMode?: CanvasExportColorMode
  answerMode?: CanvasExportAnswerMode
}): Promise<{ dataUrl: string; width: number; height: number }> {
  const dataUrl = await captureWorksheetPreviewPng({
    ...exportOptions.value,
    colorMode: preview?.colorMode ?? exportOptions.value.colorMode,
    answerMode: preview?.answerMode ?? exportOptions.value.answerMode,
  })
  if (!dataUrl) {
    throw new Error('compare-raster-empty')
  }
  const image = await loadImageElement(dataUrl)
  return {
    dataUrl,
    width: image.naturalWidth || image.width,
    height: image.naturalHeight || image.height,
  }
}

async function handleWorksheetTextSave(payload: {
  worksheetText: CanvasWorksheetTextOptions
  colorMode: CanvasExportColorMode
  layout: CanvasExportLayout
  answerMode: CanvasExportAnswerMode
  format: 'pdf' | 'worksheet_docx'
  librarySave?: 'only'
  onExportFailed?: () => void
}) {
  if (payload.librarySave !== 'only') {
    const prepared = await beginExportSavePrompt(
      canvasExportSuggestedFilename(getExportTitle(), payload.format)
    )
    if (prepared === 'cancelled') {
      payload.onExportFailed?.()
      return
    }
  }
  let comparePair: import('@/config/canvasWorksheetText').WorksheetComparePair | undefined
  try {
    if (isWorksheetCompareMode(payload.worksheetText)) {
      comparePair =
        (await canvasExportStore.runExportSession(async () =>
          captureWorksheetComparePair({
            left: payload.worksheetText.compareLeft,
            right: payload.worksheetText.compareRight,
            labelForSlot: worksheetCompareLabelForSlot,
            rasterizeLive: () =>
              rasterizeLiveForCompare({
                colorMode: payload.colorMode,
                answerMode: payload.answerMode,
              }),
          })
        )) ?? undefined
      if (!comparePair) {
        notify.errorKey('canvas.worksheetText.compareCaptureFailed')
        clearPendingExportSave()
        payload.onExportFailed?.()
        return
      }
    }
  } catch (error) {
    console.error('[worksheetCompare] export capture failed:', error)
    notify.errorKey(
      error instanceof WorksheetCompareSourcesMissingError
        ? 'canvas.worksheetText.compareNeedTwo'
        : 'canvas.worksheetText.compareCaptureFailed'
    )
    clearPendingExportSave()
    payload.onExportFailed?.()
    return
  }
  canvasExportStore.commitWorksheetAndExport(
    payload.worksheetText,
    payload.colorMode,
    payload.format,
    payload.layout,
    payload.answerMode,
    comparePair,
    payload.librarySave
  )
}

const worksheetDefaultTopic = computed(() => getExportTitle())

async function captureWorksheetPreview(preview?: {
  colorMode?: CanvasExportColorMode
  answerMode?: CanvasExportAnswerMode
}): Promise<string | null> {
  return canvasExportStore.runExportSession(async () =>
    captureWorksheetPreviewPng({
      ...exportOptions.value,
      colorMode: preview?.colorMode ?? exportOptions.value.colorMode,
      answerMode: preview?.answerMode ?? exportOptions.value.answerMode,
    })
  )
}

async function captureWorksheetComparePreview(
  slots: {
    left: CanvasWorksheetTextOptions['compareLeft']
    right: CanvasWorksheetTextOptions['compareRight']
  },
  preview?: {
    colorMode?: CanvasExportColorMode
    answerMode?: CanvasExportAnswerMode
  }
): Promise<{ left: string; right: string; leftLabel: string; rightLabel: string } | null> {
  const pair = await canvasExportStore.runExportSession(async () =>
    captureWorksheetComparePair({
      left: slots.left,
      right: slots.right,
      labelForSlot: worksheetCompareLabelForSlot,
      rasterizeLive: () => rasterizeLiveForCompare(preview),
    })
  )
  if (!pair) return null
  return {
    left: pair.left.dataUrl,
    right: pair.right.dataUrl,
    leftLabel: pair.left.label,
    rightLabel: pair.right.label,
  }
}

function handleViewportChangeWithToolbar(...args: Parameters<typeof handleViewportChange>) {
  handleViewportChange(...args)
  scheduleFloatingToolbarMeasure()
  scheduleExplainBubbleMeasure()
}

useConceptMapCmapMeasuredLayoutRelax(diagramStore)

const conceptMapLink = useDiagramCanvasConceptMapLink({
  diagramStore,
  screenToFlowCoordinate,
  t,
  generateRelationship,
})

const {
  linkPreviewPath,
  linkDragCursor,
  linkDragTargetNodeId,
  linkPreviewShowArrow,
  handleConceptMapDragOver,
  handleConceptMapDrop,
} = conceptMapLink

const mindMapPaletteDrop = useDiagramCanvasMindMapBrainstormDrop({ diagramStore })
const paletteDragPreview = computed(() => mindMapPaletteDrop.paletteDragPreview.value)

function handleCanvasDragOver(event: DragEvent): void {
  handleConceptMapDragOver(event)
  mindMapPaletteDrop.handleMindMapBrainstormDragOver(event)
}

function handleCanvasDragLeave(event: DragEvent): void {
  mindMapPaletteDrop.handleMindMapBrainstormDragLeave(event)
}

function handleCanvasDrop(event: DragEvent): void {
  handleConceptMapDrop(event)
  mindMapPaletteDrop.handleMindMapBrainstormDrop(event)
}

const suppressPaneClearUntil = ref(0)
const headlessExport = isMindgraphHeadlessExportSurface()

function followNodePaneDismissEnabled(): boolean {
  return (
    !useMindMapV2.value &&
    (isThinkingMapDiagramType(diagramStore.type) || diagramStore.type === 'concept_map')
  )
}

const { onPointerDown: rememberFollowNodePointer, onPointerUp: dismissFollowNodeSelection } =
  useDiagramFollowNodeDismiss({
    enabled: followNodePaneDismissEnabled,
    suppressUntil: suppressPaneClearUntil,
    selectedCount: () => diagramStore.selectedNodes.length,
    clearSelection: () => diagramStore.clearSelection(),
  })

function markSelectionDragEnded() {
  suppressPaneClearUntil.value = Date.now() + 150
}

const contextMenu = useDiagramCanvasContextMenu({
  vueFlowWrapper,
  getNodes: () => unref(getVueFlowNodes),
  screenToFlowCoordinate,
  presentationDiagramEditLocked: diagramPresentationReadOnlyRef,
  emitPaneClick: () => emit('paneClick'),
  diagramStore,
  shouldSuppressPaneClear: () => Date.now() < suppressPaneClearUntil.value,
  canFitOnPaneDoubleClick: () =>
    props.inputMode !== 'mouse' &&
    diagramStore.type !== 'concept_map' &&
    !props.enableTwoFingerSlideSwipe,
})

const {
  contextMenuVisible,
  contextMenuX,
  contextMenuY,
  contextMenuNode,
  contextMenuTarget,
  handlePaneClick,
  handleContextMenuEvent,
  closeContextMenu,
  handleContextMenuPaste,
  handleContextMenuAddConcept,
} = contextMenu

const { mountSubscriptions, clearDoubleBubbleTimer } = useDiagramCanvasEventBus()

const { setupMobileTouchZoom, mobileTouchCleanup, setupMouseSlash } = useDiagramCanvasMobileTouch({
  canvasContainer,
  getViewport,
  setViewport,
  branchMove,
  allowSingleFingerPan: () => props.inputMode === 'mobile',
  canPageSwipe: () => props.enableTwoFingerSlideSwipe && props.inputMode === 'board',
  boardGestures: () => props.inputMode === 'board',
  slashGestures: () => canvasInputUsesSlash(props.inputMode),
  canFitOnDoubleTap: () => diagramStore.type !== 'concept_map' && !props.enableTwoFingerSlideSwipe,
  allowMouseSlash: () =>
    canvasInputUsesSlash(props.inputMode) &&
    !props.browseMode &&
    !props.handToolActive &&
    !props.presentationHandPanMode &&
    !presentationStrokeToolActive.value &&
    !(Array.isArray(props.panOnDragButtons) && props.panOnDragButtons.includes(0)),
  canvasFrozen: () => exportCapturing.value,
  canFingerBoxSelect: () =>
    props.inputMode === 'board' &&
    !props.browseMode &&
    !props.handToolActive &&
    !props.presentationHandPanMode &&
    !presentationStrokeToolActive.value &&
    !presentationDiagramEditLocked.value &&
    !isLearningSheetPickActive.value &&
    !exportCapturing.value,
  selectNodes: (ids) => {
    diagramStore.selectNodes(ids)
  },
  clearSelection: () => {
    diagramStore.clearSelection()
  },
})
useDiagramCanvasTrackpadWheel({
  canvasContainer,
  getViewport,
  setViewport,
  inputMode: () => props.inputMode,
  handToolPan: () => useHandToolPanClass.value,
  canvasFrozen: () => exportCapturing.value,
})
let cleanupMouseSlash: (() => void) | null = null

function syncTouchPanPinchLayer(): void {
  mobileTouchCleanup.value?.()
  mobileTouchCleanup.value = null
  if (enableTouchPanPinch.value || props.panOnDragButtons) {
    setupMobileTouchZoom()
  }
}

useDiagramCanvasVueFlowHandlers({
  diagramStore,
  getVueFlowNodes: () => unref(getVueFlowNodes) as GraphNode[],
  emit,
  scheduleFitAfterStructuralNodeChange,
  onSelectionDragEnd: markSelectionDragEnded,
  vueFlowHandlers: {
    onNodesChange,
    onNodeClick,
    onNodeDoubleClick,
    onNodeDragStop,
  },
})

let unsubscribeEventBus: (() => void) | null = null
let unregisterLayoutRecalcSession: (() => void) | null = null

function flushPendingDesktopExplain(activeLibraryId?: string | null): void {
  const nodeId = shouldFlushKittyPendingDesktopExplain(
    peekKittyPendingDesktopExplain(),
    activeLibraryId ?? savedDiagramsStore.activeDiagramId,
    diagramStore.data?.nodes ?? []
  )
  if (!nodeId) {
    return
  }
  consumeKittyPendingDesktopExplain()
  openNodeExplain(nodeId)
}

onMounted(() => {
  unregisterLayoutRecalcSession = registerDiagramLayoutRecalcSession(diagramStore)
  void ensureMarkdownRenderer()
  eventBus.onWithOwner(
    'mindmap:ai_subgraph_requested',
    ({ nodeId }) => {
      runAiSubgraph(nodeId ?? floatingToolbarAnchorId.value)
    },
    'DiagramCanvas'
  )
  eventBus.onWithOwner(
    'mindmap:explain_node_requested',
    ({ nodeId }) => {
      const id = nodeId ?? floatingToolbarAnchorId.value
      if (id) openNodeExplain(id)
    },
    'DiagramCanvas'
  )
  eventBus.onWithOwner(
    'diagram:loaded_from_library',
    ({ diagramId }) => {
      flushPendingDesktopExplain(diagramId)
    },
    'DiagramCanvas'
  )
  flushPendingDesktopExplain()
  unsubscribeEventBus = mountSubscriptions({
    diagramStore,
    getNodes: () => unref(getVueFlowNodes) as unknown as MindGraphNode[],
    getViewport,
    setViewport,
    setMinZoom,
    fitApi: {
      fitToFullCanvas,
      fitWithPanel,
      fitDiagram,
      fitForExport,
      fitToNodes,
      ensureNodeVisibleInSafeFraction,
    },
    emit,
    exportByFormat,
    capturePngBlob,
    copyPngToClipboard,
    getExportContainer,
    getExportTitle,
    regenerateForNodeIfNeeded,
  })
  syncTouchPanPinchLayer()
  cleanupMouseSlash = setupMouseSlash()
  canvasContainer.value?.addEventListener('dragover', onCanvasChipDragOver)
  canvasContainer.value?.addEventListener('drop', onCanvasChipDrop)
})

watch(
  () => [props.panOnDragButtons, props.inputMode, enableTouchPanPinch.value] as const,
  () => {
    syncTouchPanPinchLayer()
  }
)

onUnmounted(() => {
  canvasContainer.value?.removeEventListener('dragover', onCanvasChipDragOver)
  canvasContainer.value?.removeEventListener('drop', onCanvasChipDrop)
  document.documentElement.classList.remove('mg-learning-sheet-pick')
  document.documentElement.classList.remove('mg-export-capturing')
  document.documentElement.style.removeProperty('--mg-hammer-cursor')
  unregisterLayoutRecalcSession?.()
  unregisterLayoutRecalcSession = null
  unsubscribeEventBus?.()
  unsubscribeEventBus = null
  eventBus.removeAllListenersForOwner('DiagramCanvas')
  clearFitTimersOnUnmount()
  clearDoubleBubbleTimer()
  mobileTouchCleanup.value?.()
  mobileTouchCleanup.value = null
  cleanupMouseSlash?.()
  cleanupMouseSlash = null
  abortCanvasNodeImageGeneration()
})

defineExpose({
  fitToFullCanvas,
  fitWithPanel,
  fitDiagram,
  fitForExport,
  isFittedForPanel,
})
</script>

<template>
  <div
    ref="canvasContainer"
    class="diagram-canvas relative w-full h-full"
    :class="{
      'mind-map-canvas': useMindMapV2,
      'canvas-touch': canvasTouchGesturesActive,
      'canvas-mobile-pan': props.inputMode === 'mobile',
      'diagram-canvas--hand-tool': useHandToolPanClass,
      'diagram-canvas--browse': props.browseMode,
      'diagram-canvas--learning-sheet-pick': hammerCursorOn,
      'diagram-canvas--format-brush': formatBrushActive,
      'diagram-canvas--bulk-load': mindMapBulkLoading || layoutMeasureSettling,
    }"
    @pointerdown="rememberFollowNodePointer"
    @pointerup="dismissFollowNodeSelection"
    @contextmenu.capture="handleContextMenuEvent"
    @paste.capture="onCanvasPaste"
  >
    <div
      ref="vueFlowWrapper"
      class="vue-flow-wrapper w-full h-full"
      :class="{
        'wireframe-mode': uiStore.wireframeMode,
        'export-outline-wireframe': uiStore.exportWireframeOutline,
      }"
      @dragover="handleCanvasDragOver"
      @dragleave="handleCanvasDragLeave"
      @drop="handleCanvasDrop"
    >
      <VueFlow
        :id="diagramStore.vueFlowId"
        :nodes="nodes"
        :edges="edges"
        :node-types="diagramCanvasNodeTypes"
        :edge-types="resolvedEdgeTypes"
        :default-viewport="{ x: 0, y: 0, zoom: diagramCanvasZoomConfig.default }"
        :min-zoom="
          props.tightFit ? diagramCanvasZoomConfig.tightFitMin : diagramCanvasZoomConfig.min
        "
        :max-zoom="diagramCanvasZoomConfig.max"
        :snap-grid="diagramCanvasGridConfig.snapSize"
        :nodes-draggable="nodesDraggable"
        :nodes-connectable="false"
        :elements-selectable="elementsSelectable"
        :select-nodes-on-drag="selectNodesOnDrag"
        :selection-mode="SelectionMode.Partial"
        :pan-on-scroll="panOnScroll"
        :pan-on-scroll-speed="1"
        :zoom-on-scroll="zoomOnScroll"
        :zoom-on-pinch="zoomOnPinch"
        :zoom-on-double-click="false"
        :delete-key-code="null"
        :pan-on-drag="effectivePanOnDrag"
        :class="vueFlowBackgroundClasses"
        :style="{ backgroundColor: uiStore.exportRasterCapture ? 'transparent' : backgroundColor }"
        @pane-click="handlePaneClick"
        @nodes-initialized="handleNodesInitialized"
        @viewport-change="handleViewportChangeWithToolbar"
      >
        <Background
          v-if="showBackground && !uiStore.exportRasterCapture"
          :gap="diagramCanvasGridConfig.backgroundGap"
          :size="diagramCanvasGridConfig.backgroundDotSize"
          pattern-color="#e5e7eb"
        />

        <MiniMap
          v-if="showMinimap"
          position="bottom-left"
          :pannable="true"
          :zoomable="true"
        />

        <BraceOverlay />
        <MindMapSummaryOverlay />
        <BridgeOverlay />
        <TreeMapOverlay />
        <LearningSheetOverlay />

        <PresentationHighlightOverlay
          v-if="props.presentationRailOpen"
          v-model="presentationHighlightStrokes"
          :active="presentationStrokeToolActive"
          :current-color="presentationStrokeColor"
          :pointer-size-scale="presentationStrokePointerScale"
          :stroke-width-role-scale="presentationHighlighterStrokeScale"
          :mode="presentationStrokeOverlayMode"
        />

        <template #zoom-pane>
          <DiagramCanvasZoomPaneOverlays
            :branch-move="branchMove"
            :palette-drag-preview="paletteDragPreview"
            :get-vue-flow-nodes="getVueFlowNodesForOverlays"
            :link-preview-path="linkPreviewPath"
            :link-drag-cursor="linkDragCursor"
            :link-drag-target-node-id="linkDragTargetNodeId"
            :show-concept-link-preview="diagramStore.type === 'concept_map'"
            :link-preview-show-arrow="linkPreviewShowArrow"
          />
        </template>
      </VueFlow>
    </div>

    <slot
      v-if="useMindMapV2"
      name="v2-canvas-overlays"
      :presentation-diagram-edit-locked="presentationDiagramEditLocked"
      :floating-toolbar-position="floatingToolbarPosition"
      :floating-toolbar-anchor-id="floatingToolbarAnchorId"
      :subgraph-generating="subgraphGenerating"
      :floating-toolbar-show-ai-subgraph="floatingToolbarShowAiSubgraph"
      :node-explain-open="nodeExplainVisible"
      :canvas-container="canvasContainer"
      :presentation-teleport-target="presentationTeleportTarget"
      :on-ai-subgraph-generate="handleAiSubgraphGenerate"
      :on-explain-node="handleFloatingToolbarExplainNode"
      :on-floating-toolbar-size-change="handleFloatingToolbarSizeChange"
    />

    <CanvasNodeFloatingToolbar
      v-if="
        !useMindMapV2 &&
        floatingToolbarEnabled &&
        !headlessExport &&
        !presentationDiagramEditLocked &&
        !nodeExplainVisible &&
        !overlayBlocksNodeChrome
      "
      :position="floatingToolbarPosition"
      :node-id="floatingToolbarAnchorId"
      :ai-generating="subgraphGenerating"
      :show-ai-subgraph="floatingToolbarShowAiSubgraph"
      @ai-subgraph-generate="handleAiSubgraphGenerate"
      @explain-node="handleFloatingToolbarExplainNode"
      @size-change="handleFloatingToolbarSizeChange"
    />

    <DoubleBubbleDirectionalAddOverlay
      v-if="diagramStore.type === 'double_bubble_map'"
      :container-ref="canvasContainer"
      :teleport-target="presentationTeleportTarget"
      :edit-locked="presentationDiagramEditLocked"
    />

    <FlowMapDirectionalAddOverlay
      v-if="diagramStore.type === 'flow_map'"
      :container-ref="canvasContainer"
      :teleport-target="presentationTeleportTarget"
      :edit-locked="presentationDiagramEditLocked"
    />

    <TreeMapDirectionalAddOverlay
      v-if="diagramStore.type === 'tree_map'"
      :container-ref="canvasContainer"
      :teleport-target="presentationTeleportTarget"
      :edit-locked="presentationDiagramEditLocked"
    />

    <BraceMapDirectionalAddOverlay
      v-if="diagramStore.type === 'brace_map'"
      :container-ref="canvasContainer"
      :teleport-target="presentationTeleportTarget"
      :edit-locked="presentationDiagramEditLocked"
    />

    <ContextMenu
      :visible="contextMenuVisible"
      :x="contextMenuX"
      :y="contextMenuY"
      :node="contextMenuNode"
      :target="contextMenuTarget"
      @close="closeContextMenu"
      @paste="handleContextMenuPaste"
      @add-concept="handleContextMenuAddConcept"
    />

    <CanvasNodeImageGenerateRing
      :container-ref="canvasContainer"
      :node-id="nodeImageGeneratingNodeId"
    />

    <MindMapNodeExplainBubble
      v-model:visible="nodeExplainVisible"
      v-model:pinned="nodeExplainPinned"
      :target="nodeExplainTarget"
      :text="nodeExplainText"
      :thinking="nodeExplainThinking"
      :thinking-done="nodeExplainThinkingDone"
      :pages-found="nodeExplainSources.length"
      :pages-fetched="nodeExplainSources.length"
      :sources="nodeExplainSources"
      :error="nodeExplainError"
      :loading="nodeExplainLoading"
      :position="explainBubblePosition"
      :allow-fallback="false"
      @close="closeNodeExplain"
      @size-change="handleExplainBubbleSizeChange"
    />

    <MindMapNodeExplainResearchPanel
      :visible="nodeExplainVisible"
      :node-label="nodeExplainTarget?.nodeLabel || ''"
      :images="nodeExplainImages"
      :side="nodeExplainResearchSide"
      :canvas-container="canvasContainer"
      :loading="nodeExplainLoading"
      @close="closeNodeExplain"
    />

    <div
      v-if="exportCapturing"
      class="diagram-canvas__export-freeze"
      @pointerdown.stop
      @contextmenu.prevent.stop
      @wheel.stop.prevent
    />

    <CanvasWorksheetTextModal
      v-model:visible="worksheetTextModalOpen"
      :color-mode="exportOptions.colorMode"
      :answer-mode="exportOptions.answerMode"
      :options="worksheetTextOptions"
      :layout="exportOptions.layout"
      :default-topic="worksheetDefaultTopic"
      :prefer-learning-sheet="worksheetModalPreferLearningSheet"
      :capture-diagram-preview="captureWorksheetPreview"
      :capture-compare-preview="captureWorksheetComparePreview"
      @save="handleWorksheetTextSave"
    />
  </div>
</template>

<style scoped>
.diagram-canvas--learning-sheet-pick,
.diagram-canvas--learning-sheet-pick :deep(.vue-flow__pane),
.diagram-canvas--learning-sheet-pick :deep(.vue-flow__node),
.diagram-canvas--learning-sheet-pick :deep(.branch-node),
.diagram-canvas--learning-sheet-pick :deep(.topic-node),
.diagram-canvas--learning-sheet-pick :deep(.mind-map-node),
.diagram-canvas--learning-sheet-pick :deep(.mind-map-legacy-node),
.diagram-canvas--learning-sheet-pick :deep(.mind-map-topic-node),
.diagram-canvas--learning-sheet-pick :deep(.topic-node.pill-shape),
.diagram-canvas--learning-sheet-pick :deep(.inline-editable-text),
.diagram-canvas--learning-sheet-pick :deep(.inline-edit-display),
.diagram-canvas--learning-sheet-pick :deep(.cursor-grab) {
  cursor: v-bind('hammerPickCursor') !important;
}

.diagram-canvas--format-brush,
.diagram-canvas--format-brush :deep(.vue-flow__pane),
.diagram-canvas--format-brush :deep(.vue-flow__node),
.diagram-canvas--format-brush :deep(.branch-node),
.diagram-canvas--format-brush :deep(.topic-node),
.diagram-canvas--format-brush :deep(.mind-map-node),
.diagram-canvas--format-brush :deep(.mind-map-legacy-node),
.diagram-canvas--format-brush :deep(.mind-map-topic-node) {
  cursor: copy !important;
}
</style>

<style>
html.mg-learning-sheet-pick .diagram-canvas--learning-sheet-pick,
html.mg-learning-sheet-pick .diagram-canvas--learning-sheet-pick .vue-flow__pane,
html.mg-learning-sheet-pick .diagram-canvas--learning-sheet-pick .vue-flow__node,
html.mg-learning-sheet-pick .diagram-canvas--learning-sheet-pick .branch-node,
html.mg-learning-sheet-pick .diagram-canvas--learning-sheet-pick .topic-node,
html.mg-learning-sheet-pick .diagram-canvas--learning-sheet-pick .mind-map-node,
html.mg-learning-sheet-pick .diagram-canvas--learning-sheet-pick .mind-map-legacy-node,
html.mg-learning-sheet-pick .diagram-canvas--learning-sheet-pick .topic-node.pill-shape,
html.mg-learning-sheet-pick .diagram-canvas--learning-sheet-pick .inline-editable-text,
html.mg-learning-sheet-pick .diagram-canvas--learning-sheet-pick .inline-edit-display,
html.mg-learning-sheet-pick .diagram-canvas--learning-sheet-pick .cursor-grab {
  cursor: var(--mg-hammer-cursor) !important;
}

html.mg-format-brush-active .diagram-canvas,
html.mg-format-brush-active .diagram-canvas .vue-flow__pane,
html.mg-format-brush-active .diagram-canvas .vue-flow__node {
  cursor: copy !important;
}
</style>
