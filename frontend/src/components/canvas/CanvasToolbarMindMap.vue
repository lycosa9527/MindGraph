<script setup lang="ts">
/**
 * Mind-map dedicated toolbar — single-row horizontal flow, lightweight UI.
 */
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'

import { storeToRefs } from 'pinia'

import { ElDropdown, ElTooltip } from 'element-plus'

import {
  Bot,
  ChevronDown,
  Download,
  FileText,
  Folder,
  GitBranch,
  GripHorizontal,
  Keyboard,
  LayoutGrid,
  Lightbulb,
  Link2,
  LoaderCircle,
  MessageSquare,
  Mic,
  MonitorPlay,
  Network,
  Paintbrush,
  PanelsTopLeft,
  PenTool,
  Plus,
  Presentation,
  Redo2,
  RotateCcw,
  Save,
  School,
  Share2,
  Sparkles,
  Trash2,
  Undo2,
} from '@lucide/vue'

import {
  type DiagramInsertAction,
  diagramInsertActions,
} from '@/canvas-ribbon/diagramInsertActions'
import { diagramRibbonCapabilities } from '@/canvas-ribbon/diagramRibbonCapabilities'
import type { MindMapRibbonTabId } from '@/canvas-ribbon/mindMapRibbonTypes'
import { useMindMapRibbonActions } from '@/canvas-ribbon/useMindMapRibbonActions'
import CanvasDiagramOptimizeButton from '@/components/canvas/CanvasDiagramOptimizeButton.vue'
import CanvasFileShareButton from '@/components/canvas/CanvasFileShareButton.vue'
import CanvasImportExistingDiagram from '@/components/canvas/CanvasImportExistingDiagram.vue'
import CanvasKnowledgeModal from '@/components/canvas/CanvasKnowledgeModal.vue'
import CanvasShareToSeminarDialog from '@/components/canvas/CanvasShareToSeminarDialog.vue'
import CanvasToolbarMindMapAdvanced from '@/components/canvas/CanvasToolbarMindMapAdvanced.vue'
import CanvasToolbarMindMapFormat from '@/components/canvas/CanvasToolbarMindMapFormat.vue'
import CanvasToolbarMindMapHistoryVersions from '@/components/canvas/CanvasToolbarMindMapHistoryVersions.vue'
import CanvasToolbarMindMapInsert from '@/components/canvas/CanvasToolbarMindMapInsert.vue'
import CanvasToolbarMindMapNodeStyle from '@/components/canvas/CanvasToolbarMindMapNodeStyle.vue'
import CanvasToolbarMindMapSave from '@/components/canvas/CanvasToolbarMindMapSave.vue'
import CanvasToolbarThinkingMapAdvanced from '@/components/canvas/CanvasToolbarThinkingMapAdvanced.vue'
import HanddrawnImportManualDialog from '@/components/canvas/HanddrawnImportManualDialog.vue'
import MindMapAppearanceDropdown from '@/components/canvas/MindMapAppearanceDropdown.vue'
import MindMapExportOptionsPanel from '@/components/canvas/MindMapExportOptionsPanel.vue'
import MindMapInsertNodeIcon from '@/components/canvas/MindMapInsertNodeIcon.vue'
import MindMapLearningSheetIcon from '@/components/canvas/MindMapLearningSheetIcon.vue'
import MindMapNumberingControls from '@/components/canvas/MindMapNumberingControls.vue'
import MmToolbarLabel from '@/components/canvas/MmToolbarLabel.vue'
import I18nText from '@/components/common/I18nText.vue'
import I18nTooltip from '@/components/common/I18nTooltip.vue'
import { useDiagramKnowledgeSelection } from '@/composables/canvas/useDiagramKnowledgeSelection'
import {
  tryCollabGuardedRedo,
  tryCollabGuardedUndo,
} from '@/composables/canvasPage/useCanvasCollabHistoryGuard'
import { useCanvasReset } from '@/composables/canvasPage/useCanvasReset'
import { useCanvasToolbarFormatting, useFollowNodeStyleToolbar } from '@/composables/canvasToolbar'
import { toggleCanvasVirtualKeyboard } from '@/composables/canvasToolbar/useCanvasVirtualKeyboardOpen'
import { useMindMapSideToolbarState } from '@/composables/canvasToolbar/useMindMapSideToolbarState'
import { useCollabGuestAiGate } from '@/composables/collab/useCollabGuestAiGate'
import { swissGlassConfirm } from '@/composables/common/useSwissGlassConfirm'
import { eventBus } from '@/composables/core/useEventBus'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import { useDiagramImport } from '@/composables/editor/useDiagramImport'
import { useNodeActions } from '@/composables/editor/useNodeActions'
import { useLearningAiGate } from '@/composables/learningSpace/useLearningAiGate'
import { useDiagramSourceLock } from '@/composables/mindMap/useDiagramSourceLock'
import { docSummaryLiteIntent } from '@/composables/mindMap/useDocSummaryLiteSaveAndGenerate'
import { openDragPractice } from '@/composables/mindMap/useDragPractice'
import { useMindMapV2Chrome } from '@/composables/mindMap/useMindMapV2Chrome'
import { requestCanvasSuggestion } from '@/composables/mindmate/canvasSuggestionRelay'
import { useMindMateBranding } from '@/composables/mindmate/useMindMateBranding'
import {
  exitExpertSkeletonMap,
  resetExpertSkeletonSession,
  startExpertSkeletonMap,
  useExpertSkeletonMap,
} from '@/composables/novakConceptMap/useExpertSkeletonMap'
import {
  clearCanvasForHanddrawnConceptMap,
  closeHanddrawnFocusPrompt,
  focusHanddrawnFocusQuestionNode,
  openHanddrawnFocusPrompt,
} from '@/composables/novakConceptMap/useHanddrawnConceptMap'
import {
  CANVAS_CLIPBOARD_EXPORT_MENU_ITEM,
  CANVAS_MINDMAP_EXPORT_MENU_ITEMS,
  CANVAS_STANDARD_EXPORT_MENU_ITEMS,
  CANVAS_WORKSHEET_TEXT_MENU_ITEM,
  CANVAS_ZHIHUI_DIAGRAM_MENU_ITEM,
} from '@/config/canvasExportMenu'
import { DOC_SUMMARY_LITE_UI } from '@/config/docSummaryLite'
import { InteractivePageStudio, useCanvasStudio } from '@/interactivePages/canvasStudio'
import {
  useAuthStore,
  useCanvasExportStore,
  useMindClassroomStore,
  usePanelsStore,
  useSavedDiagramsStore,
  useVoiceNotesStore,
} from '@/stores'
import { useLearningAssignmentCanvasStore } from '@/stores/learningAssignmentCanvas'
import '@/styles/canvasExportCaptureRing.css'
import { isTeacherOffline } from '@/teacher/runtime'
import { retainEditOnExplainPointer } from '@/utils/nodeExplainTrigger'
import {
  type LabelCollapseSnapshot,
  createLabelCollapseSnapshot,
  nextLabelCollapse,
} from '@/utils/toolbarLabelCollapse'

import FlowMapStructureIcon from './FlowMapStructureIcon.vue'
import MindMapStructureIcon from './MindMapStructureIcon.vue'

const props = withDefaults(defineProps<{ compact?: boolean; ribbonTab?: MindMapRibbonTabId }>(), {
  compact: false,
  ribbonTab: 'edit',
})

const { t, currentLanguage } = useLanguage()
const { displayName: mindMateDisplayName, hasCustomAgentName } = useMindMateBranding()
/** Ribbon chip: “{agent} AI”, or default “MindMate AI”. */
const mindMateLabel = computed(() =>
  hasCustomAgentName.value ? `${mindMateDisplayName.value} AI` : t('canvas.ribbon.mindMate')
)
const notify = useNotifications()
const { aiBlockedByCollab, notifyCollabGuestAiBlocked } = useCollabGuestAiGate()
const { showCanvasAiFeatures } = useLearningAiGate()
const teacherOffline = isTeacherOffline()
const lsCanvas = useLearningAssignmentCanvasStore()
const diagramStore = useDiagramSession()
const authStore = useAuthStore()
const panelsStore = usePanelsStore()
const expertSkeleton = useExpertSkeletonMap()
const savedDiagramsStore = useSavedDiagramsStore()
const shareSeminarOpen = ref(false)
const knowledgeOpen = ref(false)
const { studio, local: localStudio } = useCanvasStudio()
let handdrawnFocusEditTimer: number | null = null
const { buttonOn: knowledgeButtonOn } = useDiagramKnowledgeSelection()
const { handdrawnManual, confirmHanddrawnManual, cancelHanddrawnManual } = useDiagramImport()
const { resetToDefaultTemplate } = useCanvasReset()
const ribbon = useMindMapRibbonActions()
const classroomStore = useMindClassroomStore()
const voiceNotesStore = useVoiceNotesStore()
const route = useRoute()
const { activeTool, handleToolSelect, openTool } = useMindMapSideToolbarState()
const sourceLock = useDiagramSourceLock()
const docGenerateLocked = computed(() => sourceLock.isLocked('doc'))
const webGenerateLocked = computed(() => sourceLock.isLocked('web'))
const voiceSummaryLocked = computed(() => sourceLock.isLocked('voice'))
const docGenerateTooltip = computed(() => {
  if (aiBlockedByCollab.value) return t('canvas.toolbar.collabAiBlocked')
  return docGenerateLocked.value ? sourceLock.lockMessage.value : t('canvas.ribbon.docGenerate')
})
const webGenerateTooltip = computed(() => {
  if (aiBlockedByCollab.value) return t('canvas.toolbar.collabAiBlocked')
  return webGenerateLocked.value ? sourceLock.lockMessage.value : t('canvas.ribbon.webGenerate')
})
const voiceSummaryTooltip = computed(() => {
  if (aiBlockedByCollab.value) return t('canvas.toolbar.collabAiBlocked')
  return voiceSummaryLocked.value ? sourceLock.lockMessage.value : t('canvas.ribbon.voiceSummary')
})

/** Hidden for now with the ZhiHui sidebar entry; flip when 图示生图 ships. */
const showZhihuiDiagramExport = computed(() => false)

const mindMapV2 = useMindMapV2Chrome()
const caps = computed(() => diagramRibbonCapabilities(diagramStore.type, mindMapV2.value))
/** Dimension labels only need text styling — hide the shape/fill/border cluster. */
const showNodeStyleCluster = computed(() => {
  const ids = diagramStore.selectedNodes
  if (ids.length !== 1) return true
  const node = diagramStore.data?.nodes?.find((item) => item.id === ids[0])
  return node?.type !== 'label'
})
const insertActions = computed(() => diagramInsertActions(diagramStore.type))
const exportMenuItems = computed(() =>
  caps.value.standardExport ? CANVAS_STANDARD_EXPORT_MENU_ITEMS : CANVAS_MINDMAP_EXPORT_MENU_ITEMS
)

const { handleDeleteNode } = useNodeActions({
  registerEventBusListeners: false,
})

const { formatBrushActive, formatBrushLocked, handleFormatBrush } = useCanvasToolbarFormatting()
const { followEnabled, setFollowEnabled } = useFollowNodeStyleToolbar()

const canvasExportStore = useCanvasExportStore()
const { exportOptions, mergedExportOptions, exportSessionActive } = storeToRefs(canvasExportStore)

const structureDropdownOpen = ref(false)
const exportDropdownRef = ref<{ handleClose?: () => void } | null>(null)
const trackRef = ref<HTMLElement | null>(null)
const canScrollLeft = ref(false)
const canScrollRight = ref(false)
const trackOverflowing = computed(() => canScrollLeft.value || canScrollRight.value)
/** Abbreviated labels when translated button text is wider than the track. */
const labelsCollapsed = ref(false)
const shortLabels = computed(() => props.compact || labelsCollapsed.value)
let labelCollapse: LabelCollapseSnapshot = createLabelCollapseSnapshot()
let trackResizeObserver: ResizeObserver | null = null

function updateScrollAffordances(el: HTMLElement | null): void {
  if (!el) {
    canScrollLeft.value = false
    canScrollRight.value = false
    return
  }
  const maxScroll = el.scrollWidth - el.clientWidth
  canScrollLeft.value = el.scrollLeft > 1
  canScrollRight.value = maxScroll - el.scrollLeft > 1
}

function resetLabelCollapse(): void {
  labelCollapse = createLabelCollapseSnapshot()
  labelsCollapsed.value = false
}

function updateTrackOverflow(): void {
  const el = trackRef.value
  if (!el) {
    updateScrollAffordances(null)
    return
  }
  const next = nextLabelCollapse(labelCollapse, el.clientWidth, el.scrollWidth)
  const changed = next.collapsed !== labelCollapse.collapsed
  labelCollapse = next
  labelsCollapsed.value = next.collapsed
  if (!changed) {
    updateScrollAffordances(el)
    return
  }
  void nextTick(() => {
    const node = trackRef.value
    if (!node) return
    if (!labelCollapse.collapsed) {
      updateTrackOverflow()
      return
    }
    updateScrollAffordances(node)
  })
}

function scrollTrack(direction: -1 | 1): void {
  const el = trackRef.value
  if (!el) return
  const delta = Math.max(160, Math.round(el.clientWidth * 0.45))
  el.scrollBy({ left: direction * delta, behavior: 'smooth' })
}

const structureMode = computed(() => {
  void diagramStore.data?.nodes?.length
  void diagramStore.data?.connections?.length
  return diagramStore.getMindMapStructureMode()
})

const structureLabel = computed(() =>
  structureMode.value === 'right'
    ? t('canvas.toolbar.mindMapStructureRight')
    : t('canvas.toolbar.mindMapStructureBalanced')
)

const flowStructureMode = computed(() => {
  void diagramStore.data?.nodes?.length
  void diagramStore.data?.connections?.length
  return diagramStore.getFlowMapStructureMode()
})

const flowStructureLabel = computed(() => {
  if (flowStructureMode.value === 'vertical') {
    return t('canvas.toolbar.flowStructureVertical')
  }
  if (flowStructureMode.value === 'stack') {
    return t('canvas.toolbar.flowSubstepStructureStack')
  }
  return t('canvas.toolbar.flowSubstepStructureRow')
})

const flowStructureDropdownOpen = ref(false)

function handleUndo() {
  tryCollabGuardedUndo()
}

function handleRedo() {
  tryCollabGuardedRedo()
}

function handleStructurePick(mode: 'balanced' | 'right') {
  structureDropdownOpen.value = false
  if (diagramStore.setMindMapStructureMode(mode)) {
    notify.successKey('canvas.toolbar.mindMapStructureApplied')
  }
}

function handleFlowStructurePick(mode: 'row' | 'stack' | 'vertical') {
  flowStructureDropdownOpen.value = false
  if (diagramStore.setFlowMapStructureMode(mode)) {
    notify.successKey('canvas.toolbar.flowStructureApplied')
  }
}

function closeExportMenu(): void {
  exportDropdownRef.value?.handleClose?.()
}

function handleExportCommand(format: string) {
  closeExportMenu()
  eventBus.emit('toolbar:export_requested', {
    format,
    options: { ...mergedExportOptions.value },
  })
}

function handleZhihuiDiagramMenuClick() {
  closeExportMenu()
  eventBus.emit('toolbar:zhihui_diagram_requested', {})
}

function handleWorksheetTextMenuClick() {
  closeExportMenu()
  eventBus.emit('toolbar:worksheet_text_requested', {})
}

const handdrawnConceptMapLabel = computed(() => {
  if (currentLanguage.value === 'zh') return '手绘概念图'
  if (currentLanguage.value === 'zh-tw') return '手繪概念圖'
  return 'Hand-drawn Concept Map'
})

const handdrawnConfirmCopy = computed(() => {
  if (currentLanguage.value === 'zh') {
    return {
      title: '清空当前画布',
      message: '接下来的操作会清空当前画布，仅保留焦点问题框并清除已有焦点问题内容，是否继续？',
      confirmButtonText: '确认清空',
      cancelButtonText: '取消',
    }
  }
  if (currentLanguage.value === 'zh-tw') {
    return {
      title: '清空目前畫布',
      message: '接下來的操作會清空目前畫布，僅保留焦點問題框並清除已有焦點問題內容，是否繼續？',
      confirmButtonText: '確認清空',
      cancelButtonText: '取消',
    }
  }
  return {
    title: 'Clear Current Canvas',
    message:
      'This will clear the current canvas and keep only an empty Focus Question box. Continue?',
    confirmButtonText: 'Clear & Continue',
    cancelButtonText: 'Cancel',
  }
})

async function handleHanddrawnConceptMapClick(): Promise<void> {
  const copy = handdrawnConfirmCopy.value
  try {
    await swissGlassConfirm(copy.message, copy.title, {
      confirmButtonText: copy.confirmButtonText,
      cancelButtonText: copy.cancelButtonText,
      type: 'warning',
    })
  } catch {
    return
  }

  resetExpertSkeletonSession()
  const focusNode = clearCanvasForHanddrawnConceptMap(diagramStore, currentLanguage.value)
  openHanddrawnFocusPrompt(focusNode.id)
  if (handdrawnFocusEditTimer !== null) {
    window.clearTimeout(handdrawnFocusEditTimer)
    handdrawnFocusEditTimer = null
  }
  await nextTick()
  handdrawnFocusEditTimer = window.setTimeout(() => {
    handdrawnFocusEditTimer = null
    focusHanddrawnFocusQuestionNode(diagramStore, focusNode.id)
  }, 220)
}

const expertSkeletonMapLabel = computed(() => {
  if (currentLanguage.value === 'zh') return '专家骨架图'
  if (currentLanguage.value === 'zh-tw') return '專家骨架圖'
  return 'Expert Skeleton Map'
})

function handleExpertSkeletonMapClick(): void {
  if (expertSkeleton.isOpen.value) {
    exitExpertSkeletonMap(diagramStore)
    return
  }

  const result = startExpertSkeletonMap(diagramStore)
  if (!result.ok) {
    const warning =
      currentLanguage.value === 'zh'
        ? '当前图示暂无可拆分的下级概念，请先生成或绘制包含多层级的完整概念图。'
        : currentLanguage.value === 'zh-tw'
          ? '目前圖示暫無可拆分的下級概念，請先生成或繪製包含多層級的完整概念圖。'
          : 'No deeper concepts to extract. Generate or build a multi-level concept map first.'
    notify.warning(warning)
    return
  }

  panelsStore.closeDiagramBrainstorm()
  closeHanddrawnFocusPrompt()
}

function requireNodeSelection(action: () => void): void {
  if (ribbon.hasSelection) {
    action()
    return
  }
  notify.warningKey('canvas.toolbar.selectNodesFirst')
}

function onGuestAiToolClick(event: MouseEvent, run: () => void): void {
  if (!aiBlockedByCollab.value) {
    run()
    return
  }
  event.preventDefault()
  notifyCollabGuestAiBlocked()
}

function onExplainPointerDown(event: PointerEvent): void {
  retainEditOnExplainPointer(event, ribbon.explainLockedUntilConfirm)
}

function onExplainClick(event: MouseEvent): void {
  if (ribbon.explainLockedUntilConfirm) {
    event.preventDefault()
    return
  }
  onGuestAiToolClick(event, () => requireNodeSelection(() => ribbon.requestExplainNode()))
}

function onFormatPainterClick(): void {
  if (formatBrushActive.value) {
    handleFormatBrush()
    return
  }
  requireNodeSelection(handleFormatBrush)
}

function onFormatPainterDblClick(): void {
  if (formatBrushActive.value) {
    handleFormatBrush({ lock: true })
    return
  }
  requireNodeSelection(() => handleFormatBrush({ lock: true }))
}

function onFollowChange(value: string | number | boolean): void {
  setFollowEnabled(Boolean(value))
}

function onRestoreLearningSheet(): void {
  ribbon.learningSheet.exitLearningSheet()
}

function onInsertAction(action: DiagramInsertAction): void {
  if (action.needsSelection && !ribbon.hasSelection) {
    notify.warningKey('canvas.toolbar.selectNodesFirst')
    return
  }
  ribbon.runDiagramInsert(action.id)
}

async function handleReset() {
  await resetToDefaultTemplate()
}

function openDocGenerate(kind: 'file' | 'web'): void {
  if (aiBlockedByCollab.value) {
    notifyCollabGuestAiBlocked()
    return
  }
  const requested = kind === 'web' ? 'web' : 'doc'
  if (sourceLock.isLocked(requested)) {
    sourceLock.notifyLocked()
    return
  }
  docSummaryLiteIntent.value = requested
  const tab = kind === 'web' ? 'web' : DOC_SUMMARY_LITE_UI ? 'file' : 'document'
  openTool('document_summary')
  eventBus.emit('mindmap:doc_summary_tab', { tab })
}

function openVoiceSummary(): void {
  if (aiBlockedByCollab.value) {
    notifyCollabGuestAiBlocked()
    return
  }
  if (sourceLock.isLocked('voice')) {
    sourceLock.notifyLocked()
    return
  }
  void voiceNotesStore.enableAndShowModal()
}

function openClassroom(): void {
  classroomStore.openModal()
}

function openInteractivePage(): void {
  if (aiBlockedByCollab.value) {
    notifyCollabGuestAiBlocked()
    return
  }
  if (
    studio.mode === 'idle' &&
    (!diagramStore.type || !diagramStore.data?.nodes.some((node) => node.text?.trim()))
  ) {
    notify.warningKey('canvas.export.noDiagramData')
    return
  }
  studio.mode = 'open'
}

function teachStudents(): void {
  if (!ribbon.isMindmateOpen) {
    ribbon.toggleMindmate()
  }
  requestCanvasSuggestion(t('mindmate.canvasSuggestion1'))
}

function openShareToSeminar(): void {
  if (!authStore.isAuthenticated) {
    notify.warningKey('canvas.ribbon.shareToSeminarLogin')
    return
  }
  if (!savedDiagramsStore.activeDiagramId) {
    notify.warningKey('canvas.ribbon.shareToSeminarNeedSave')
    return
  }
  shareSeminarOpen.value = true
}

let stopShareSeminarRequest: (() => void) | null = null

onMounted(() => {
  stopShareSeminarRequest = eventBus.on('canvas:share_seminar_requested', () => {
    openShareToSeminar()
  })
  const openDocSummary = route.query.openDocSummary === '1' || route.query.openFileCenter === '1'
  if (openDocSummary && activeTool.value === null) {
    openTool('document_summary')
  }
  const el = trackRef.value
  if (el && typeof ResizeObserver !== 'undefined') {
    trackResizeObserver = new ResizeObserver(() => updateTrackOverflow())
    trackResizeObserver.observe(el)
    if (el.parentElement) {
      trackResizeObserver.observe(el.parentElement)
    }
  }
  updateTrackOverflow()
})

onUnmounted(() => {
  if (handdrawnFocusEditTimer !== null) {
    window.clearTimeout(handdrawnFocusEditTimer)
    handdrawnFocusEditTimer = null
  }
  stopShareSeminarRequest?.()
  stopShareSeminarRequest = null
  trackResizeObserver?.disconnect()
  trackResizeObserver = null
})

watch(
  () =>
    [
      props.ribbonTab,
      props.compact,
      currentLanguage.value,
      ribbon.learningSheet.isLearningSheetActive,
    ] as const,
  async () => {
    resetLabelCollapse()
    await nextTick()
    trackRef.value?.scrollTo({ left: 0 })
    updateTrackOverflow()
  }
)
</script>

<template>
  <div
    class="mm-toolbar"
    :class="{
      'is-overflowing': trackOverflowing,
      'mm-toolbar--short-labels': shortLabels,
    }"
  >
    <button
      v-show="trackOverflowing"
      type="button"
      class="mm-toolbar__nudge mm-toolbar__nudge--left"
      :disabled="!canScrollLeft"
      :aria-label="t('canvas.mindMapSlideOverlay.prev')"
      @click="scrollTrack(-1)"
    >
      <span
        class="mm-toolbar__nudge-tri"
        aria-hidden="true"
      />
    </button>
    <div
      ref="trackRef"
      class="mm-toolbar__track"
      :class="{
        'mm-toolbar__track--edit-dense': ribbonTab === 'edit',
        'is-overflowing': trackOverflowing,
      }"
      @scroll.passive="updateTrackOverflow"
    >
      <template v-if="ribbonTab === 'edit'">
        <!-- Structure mode -->
        <I18nTooltip
          v-if="caps.mindMapV2"
          :k="
            structureMode === 'right'
              ? 'canvas.toolbar.mindMapStructureRight'
              : 'canvas.toolbar.mindMapStructureBalanced'
          "
          placement="bottom"
        >
          <span class="inline-flex shrink-0">
            <ElDropdown
              v-model:visible="structureDropdownOpen"
              trigger="hover"
              :show-timeout="150"
              :hide-timeout="200"
              placement="bottom-start"
              popper-class="mm-toolbar-popper mm-toolbar-popper--structure"
            >
              <button
                type="button"
                class="mm-btn mm-btn--structure"
                :aria-label="structureLabel"
              >
                <MindMapStructureIcon
                  class="mm-btn__structure-preview"
                  :mode="structureMode"
                />
                <ChevronDown
                  :size="12"
                  class="mm-btn__chevron"
                />
              </button>
              <template #dropdown>
                <div class="mm-panel mm-panel--structure">
                  <button
                    type="button"
                    class="mm-structure-card"
                    :class="{ 'is-active': structureMode === 'balanced' }"
                    @click="handleStructurePick('balanced')"
                  >
                    <MindMapStructureIcon mode="balanced" />
                    <span class="mm-structure-card__label">
                      <I18nText k="canvas.toolbar.mindMapStructureBalanced" />
                    </span>
                  </button>
                  <div class="mm-panel__divider-v" />
                  <button
                    type="button"
                    class="mm-structure-card"
                    :class="{ 'is-active': structureMode === 'right' }"
                    @click="handleStructurePick('right')"
                  >
                    <MindMapStructureIcon mode="right" />
                    <span class="mm-structure-card__label">
                      <I18nText k="canvas.toolbar.mindMapStructureRight" />
                    </span>
                  </button>
                </div>
              </template>
            </ElDropdown>
          </span>
        </I18nTooltip>
        <span
          v-if="caps.mindMapV2"
          class="mm-sep"
        />

        <!-- Flow-map structure: row / stack / vertical -->
        <I18nTooltip
          v-if="caps.flowSubstepArrangement"
          :k="
            flowStructureMode === 'vertical'
              ? 'canvas.toolbar.flowStructureVertical'
              : flowStructureMode === 'stack'
                ? 'canvas.toolbar.flowSubstepStructureStack'
                : 'canvas.toolbar.flowSubstepStructureRow'
          "
          placement="bottom"
        >
          <span class="inline-flex shrink-0">
            <ElDropdown
              v-model:visible="flowStructureDropdownOpen"
              trigger="hover"
              :show-timeout="150"
              :hide-timeout="200"
              placement="bottom-start"
              popper-class="mm-toolbar-popper mm-toolbar-popper--structure"
            >
              <button
                type="button"
                class="mm-btn mm-btn--structure"
                :aria-label="flowStructureLabel"
              >
                <FlowMapStructureIcon
                  class="mm-btn__structure-preview"
                  :mode="flowStructureMode"
                />
                <ChevronDown
                  :size="12"
                  class="mm-btn__chevron"
                />
              </button>
              <template #dropdown>
                <div class="mm-panel mm-panel--structure">
                  <button
                    type="button"
                    class="mm-structure-card"
                    :class="{ 'is-active': flowStructureMode === 'row' }"
                    @click="handleFlowStructurePick('row')"
                  >
                    <FlowMapStructureIcon mode="row" />
                    <span class="mm-structure-card__label">
                      <I18nText k="canvas.toolbar.flowSubstepStructureRow" />
                    </span>
                  </button>
                  <div class="mm-panel__divider-v" />
                  <button
                    type="button"
                    class="mm-structure-card"
                    :class="{ 'is-active': flowStructureMode === 'stack' }"
                    @click="handleFlowStructurePick('stack')"
                  >
                    <FlowMapStructureIcon mode="stack" />
                    <span class="mm-structure-card__label">
                      <I18nText k="canvas.toolbar.flowSubstepStructureStack" />
                    </span>
                  </button>
                  <div class="mm-panel__divider-v" />
                  <button
                    type="button"
                    class="mm-structure-card"
                    :class="{ 'is-active': flowStructureMode === 'vertical' }"
                    @click="handleFlowStructurePick('vertical')"
                  >
                    <FlowMapStructureIcon mode="vertical" />
                    <span class="mm-structure-card__label">
                      <I18nText k="canvas.toolbar.flowStructureVertical" />
                    </span>
                  </button>
                </div>
              </template>
            </ElDropdown>
          </span>
        </I18nTooltip>
        <span
          v-if="caps.flowSubstepArrangement"
          class="mm-sep"
        />

        <!-- Undo / Redo -->
        <div
          class="mm-history-group"
          role="group"
          :aria-label="t('canvas.toolbar.historyGroup')"
        >
          <ElTooltip
            placement="bottom"
            :show-arrow="true"
            popper-class="mm-shortcut-tooltip"
          >
            <template #content>
              <div class="mm-shortcut-tooltip__row">
                <span><I18nText k="canvas.toolbar.undo" /></span>
                <kbd class="mm-shortcut-tooltip__kbd"
                  ><I18nText k="canvas.toolbar.undoShortcut"
                /></kbd>
              </div>
            </template>
            <button
              type="button"
              class="mm-history-btn"
              :disabled="!diagramStore.canUndo"
              :aria-label="t('canvas.toolbar.undo')"
              @click="handleUndo"
            >
              <Undo2 class="mm-history-btn__icon" />
            </button>
          </ElTooltip>
          <ElTooltip
            placement="bottom"
            :show-arrow="true"
            popper-class="mm-shortcut-tooltip"
          >
            <template #content>
              <div class="mm-shortcut-tooltip__row">
                <span><I18nText k="canvas.toolbar.redo" /></span>
                <kbd class="mm-shortcut-tooltip__kbd"
                  ><I18nText k="canvas.toolbar.redoShortcut"
                /></kbd>
              </div>
            </template>
            <button
              type="button"
              class="mm-history-btn"
              :disabled="!diagramStore.canRedo"
              :aria-label="t('canvas.toolbar.redo')"
              @click="handleRedo"
            >
              <Redo2 class="mm-history-btn__icon" />
            </button>
          </ElTooltip>
        </div>

        <span class="mm-sep" />
        <div class="mm-btn-group">
          <I18nTooltip
            v-for="action in insertActions"
            :key="action.id"
            :k="action.labelKey"
            :suffix="action.shortcutKeys?.join(' · ')"
            placement="bottom"
          >
            <button
              type="button"
              class="mm-btn mm-btn--icon"
              :class="{ 'is-dimmed': action.needsSelection && !ribbon.hasSelection }"
              :aria-disabled="action.needsSelection && !ribbon.hasSelection"
              :aria-label="t(action.labelKey)"
              @click="onInsertAction(action)"
            >
              <MindMapInsertNodeIcon
                v-if="action.insertKind"
                :kind="action.insertKind"
              />
              <Plus
                v-else
                class="w-4 h-4"
              />
            </button>
          </I18nTooltip>
          <I18nTooltip
            k="canvas.toolbar.deleteNode"
            placement="bottom"
          >
            <button
              type="button"
              class="mm-btn mm-btn--danger mm-btn--icon"
              :class="{ 'is-dimmed': !ribbon.hasSelection }"
              :aria-disabled="!ribbon.hasSelection"
              :aria-label="t('canvas.toolbar.deleteNode')"
              @click="requireNodeSelection(handleDeleteNode)"
            >
              <Trash2 class="w-4 h-4" />
            </button>
          </I18nTooltip>
          <I18nTooltip
            k="canvas.topBar.resetTemplate"
            placement="bottom"
          >
            <button
              type="button"
              class="mm-btn mm-btn--icon"
              :aria-label="t('canvas.topBar.resetCanvas')"
              @click="handleReset"
            >
              <RotateCcw class="w-4 h-4" />
            </button>
          </I18nTooltip>
        </div>
      </template>

      <template v-if="ribbonTab === 'edit'">
        <I18nTooltip
          k="canvas.toolbar.formatPainter"
          placement="bottom"
        >
          <button
            type="button"
            class="mm-btn mm-btn--icon"
            :class="{
              'is-active': formatBrushActive,
              'is-locked': formatBrushLocked,
              'is-dimmed': !ribbon.hasSelection && !formatBrushActive,
            }"
            :aria-disabled="!ribbon.hasSelection && !formatBrushActive"
            :aria-label="t('canvas.toolbar.formatPainter')"
            :aria-pressed="formatBrushActive"
            @click="onFormatPainterClick"
            @dblclick.prevent="onFormatPainterDblClick"
          >
            <Paintbrush class="w-4 h-4" />
          </button>
        </I18nTooltip>
        <template v-if="showNodeStyleCluster">
          <span class="mm-sep" />
          <CanvasToolbarMindMapNodeStyle
            compact
            :disabled="!ribbon.hasSelection"
          />
        </template>
        <span class="mm-sep" />
        <CanvasToolbarMindMapFormat
          hide-painter
          compact
          :disabled="!ribbon.hasSelection"
        />
        <span class="mm-sep" />
        <MindMapAppearanceDropdown
          compact
          :hide-diagram-style="caps.thinkingMapChrome || caps.conceptMap"
        />
        <span
          v-if="caps.mindMapV2"
          class="mm-sep"
        />
        <MindMapNumberingControls
          v-if="caps.mindMapV2"
          variant="button"
          compact
        />
      </template>

      <template v-if="ribbonTab === 'edit'">
        <span class="mm-sep" />
        <CanvasToolbarMindMapInsert :hide-structure-inserts="!caps.mindMapV2" />
        <span class="mm-sep" />
        <I18nTooltip
          k="canvas.toolbar.nodeStyleFollowHint"
          placement="bottom"
        >
          <span class="inline-flex shrink-0">
            <label
              class="mm-follow-toggle"
              data-testid="mindmap-node-style-follow"
            >
              <MmToolbarLabel
                class="mm-follow-toggle__label"
                k="canvas.toolbar.nodeStyleFollow"
              />
              <el-switch
                :model-value="followEnabled"
                size="small"
                :aria-label="t('canvas.toolbar.nodeStyleFollow')"
                @change="onFollowChange"
              />
            </label>
          </span>
        </I18nTooltip>
      </template>

      <template v-if="ribbonTab === 'file'">
        <div class="mm-btn-group">
          <CanvasToolbarMindMapSave :short-labels="shortLabels" />
          <I18nTooltip
            k="canvas.ribbon.tip.save"
            placement="bottom"
          >
            <button
              type="button"
              class="mm-btn"
              data-testid="mindmap-ribbon-save-now"
              :aria-label="t('common.save')"
              @click="ribbon.requestSave()"
            >
              <Save class="w-4 h-4" />
              <MmToolbarLabel
                class="mm-btn__label"
                k="common.save"
                :short="shortLabels"
              />
            </button>
          </I18nTooltip>
          <CanvasToolbarMindMapHistoryVersions :compact="props.compact" />
        </div>
        <span class="mm-sep" />
        <!-- Import / Export -->
        <div class="mm-btn-group">
          <CanvasImportExistingDiagram
            :compact="props.compact"
            :short-labels="shortLabels"
          />
          <I18nTooltip
            v-if="caps.conceptMap"
            k="canvas.toolbar.moreAppVirtualKeyboard"
            placement="bottom"
            :disabled="shortLabels || !props.compact"
          >
            <button
              type="button"
              class="mm-btn"
              :aria-label="t('canvas.toolbar.moreAppVirtualKeyboard')"
              @click="toggleCanvasVirtualKeyboard"
            >
              <Keyboard class="w-4 h-4" />
              <MmToolbarLabel
                class="mm-btn__label"
                k="canvas.toolbar.moreAppVirtualKeyboard"
              />
            </button>
          </I18nTooltip>

          <div class="mm-export-anchor">
            <I18nTooltip
              k="canvas.toolbar.export"
              placement="bottom"
              :disabled="shortLabels || !props.compact"
            >
              <span class="inline-flex">
                <ElDropdown
                  ref="exportDropdownRef"
                  trigger="click"
                  placement="bottom-end"
                  :disabled="exportSessionActive"
                  popper-class="mm-toolbar-popper mm-toolbar-popper--export"
                >
                  <button
                    type="button"
                    class="mm-btn mm-btn--export canvas-export-capture"
                    :class="{ 'is-capturing': exportSessionActive }"
                    data-learning-sheet-export-anchor
                    data-canvas-export-anchor
                    :aria-busy="exportSessionActive"
                    :aria-label="t('canvas.toolbar.export')"
                  >
                    <Download class="w-4 h-4" />
                    <MmToolbarLabel
                      class="mm-btn__label"
                      k="canvas.toolbar.export"
                    />
                    <ChevronDown
                      :size="12"
                      class="mm-btn__chevron"
                    />
                  </button>
                  <template #dropdown>
                    <div class="mm-panel mm-panel--export">
                      <MindMapExportOptionsPanel v-model="exportOptions" />
                      <div class="mm-panel mm-panel--list mm-panel--export-formats">
                        <button
                          type="button"
                          class="mm-list-item"
                          @click="handleExportCommand(CANVAS_CLIPBOARD_EXPORT_MENU_ITEM.command)"
                        >
                          <I18nText :k="CANVAS_CLIPBOARD_EXPORT_MENU_ITEM.labelKey" />
                        </button>
                        <button
                          type="button"
                          class="mm-list-item"
                          @click="handleWorksheetTextMenuClick"
                        >
                          <I18nText :k="CANVAS_WORKSHEET_TEXT_MENU_ITEM.labelKey" />
                        </button>
                        <button
                          v-for="item in exportMenuItems"
                          :key="item.command"
                          type="button"
                          class="mm-list-item"
                          :class="{ 'mm-list-item--divided': item.divided }"
                          @click="handleExportCommand(item.command)"
                        >
                          <I18nText :k="item.labelKey" />
                        </button>
                        <button
                          v-if="showZhihuiDiagramExport"
                          type="button"
                          class="mm-list-item"
                          :class="{
                            'mm-list-item--divided': CANVAS_ZHIHUI_DIAGRAM_MENU_ITEM.divided,
                          }"
                          @click="handleZhihuiDiagramMenuClick"
                        >
                          <I18nText :k="CANVAS_ZHIHUI_DIAGRAM_MENU_ITEM.labelKey" />
                        </button>
                      </div>
                    </div>
                  </template>
                </ElDropdown>
              </span>
            </I18nTooltip>
          </div>
          <CanvasDiagramOptimizeButton
            :compact="props.compact"
            :short-labels="shortLabels"
          />
          <I18nTooltip
            k="canvas.share.button"
            placement="bottom"
            :disabled="shortLabels || !props.compact"
          >
            <span class="inline-flex">
              <button
                type="button"
                class="mm-btn"
                :aria-label="t('canvas.share.button')"
                @click="eventBus.emit('canvas:share_requested', {})"
              >
                <Share2 class="w-4 h-4" />
                <MmToolbarLabel
                  class="mm-btn__label"
                  k="canvas.share.button"
                />
              </button>
            </span>
          </I18nTooltip>
        </div>
      </template>

      <template v-if="ribbonTab === 'teaching'">
        <div class="mm-btn-group">
          <ElTooltip
            v-if="caps.conceptMap"
            :content="handdrawnConceptMapLabel"
            placement="bottom"
            :disabled="shortLabels"
          >
            <button
              type="button"
              class="mm-btn"
              data-testid="concept-map-handdrawn-btn"
              :aria-label="handdrawnConceptMapLabel"
              @click="handleHanddrawnConceptMapClick"
            >
              <PenTool class="w-4 h-4" />
              <span class="mm-btn__label">{{ handdrawnConceptMapLabel }}</span>
            </button>
          </ElTooltip>
          <ElTooltip
            v-if="caps.conceptMap"
            :content="expertSkeletonMapLabel"
            placement="bottom"
            :disabled="shortLabels"
          >
            <button
              type="button"
              class="mm-btn"
              :class="{ 'is-active': expertSkeleton.isOpen.value }"
              data-testid="concept-map-expert-skeleton-btn"
              :aria-label="expertSkeletonMapLabel"
              @click="handleExpertSkeletonMapClick"
            >
              <Network class="w-4 h-4" />
              <span class="mm-btn__label">{{ expertSkeletonMapLabel }}</span>
            </button>
          </ElTooltip>
          <I18nTooltip
            v-if="lsCanvas.showLearningSheet"
            :k="
              aiBlockedByCollab
                ? 'canvas.toolbar.collabGuestFeatureBlocked'
                : 'canvas.mindMapSideToolbar.learningSheet'
            "
            placement="bottom"
            :disabled="shortLabels && !aiBlockedByCollab"
          >
            <button
              type="button"
              class="mm-btn mm-ls-entry"
              :class="{
                'is-active':
                  activeTool === 'learning_sheet' ||
                  ribbon.learningSheet.isPickActive ||
                  ribbon.learningSheet.isLearningSheetActive,
                'is-expanded': ribbon.learningSheet.isLearningSheetActive,
                'is-dimmed': aiBlockedByCollab,
              }"
              :aria-disabled="aiBlockedByCollab"
              :aria-label="
                aiBlockedByCollab
                  ? t('canvas.toolbar.collabGuestFeatureBlocked')
                  : t('canvas.mindMapSideToolbar.learningSheet')
              "
              @click="ribbon.openSideTool('learning_sheet')"
            >
              <MindMapLearningSheetIcon kind="blanks" />
              <MmToolbarLabel
                class="mm-btn__label"
                k="canvas.mindMapSideToolbar.learningSheet"
              />
              <span
                v-if="ribbon.learningSheet.isLearningSheetActive"
                class="mm-ls-restore"
                role="button"
                tabindex="0"
                :aria-label="t('canvas.mindMapSideToolbar.restoreFullDiagram')"
                @click.stop="onRestoreLearningSheet"
                @keydown.enter.stop="onRestoreLearningSheet"
                @keydown.space.prevent.stop="onRestoreLearningSheet"
              >
                <I18nText k="canvas.mindMapSideToolbar.restoreFullDiagram" />
              </span>
            </button>
          </I18nTooltip>
          <I18nTooltip
            k="canvas.ribbon.makeLearningSheet"
            placement="bottom"
            :disabled="shortLabels"
          >
            <button
              type="button"
              class="mm-btn"
              :aria-label="t('canvas.ribbon.makeLearningSheet')"
              data-learning-sheet-nudge-anchor
              @click="() => ribbon.requestWorksheetText(true)"
            >
              <MindMapLearningSheetIcon kind="worksheet" />
              <MmToolbarLabel
                class="mm-btn__label"
                k="canvas.ribbon.makeLearningSheet"
              />
            </button>
          </I18nTooltip>
          <I18nTooltip
            v-if="lsCanvas.showLearningSheet && caps.learningSheetPanel"
            k="canvas.dragPractice.toolbarTip"
            placement="bottom"
            :disabled="shortLabels && !aiBlockedByCollab"
          >
            <button
              type="button"
              class="mm-btn"
              :class="{ 'is-dimmed': aiBlockedByCollab }"
              :aria-disabled="aiBlockedByCollab"
              :aria-label="
                aiBlockedByCollab
                  ? t('canvas.toolbar.collabGuestFeatureBlocked')
                  : t('canvas.dragPractice.toolbar')
              "
              @click="
                () => {
                  if (aiBlockedByCollab) {
                    notifyCollabGuestAiBlocked()
                    return
                  }
                  openDragPractice()
                }
              "
            >
              <GripHorizontal class="w-4 h-4" />
              <MmToolbarLabel
                class="mm-btn__label"
                k="canvas.dragPractice.toolbar"
              />
            </button>
          </I18nTooltip>
          <I18nTooltip
            k="canvas.zoomControls.presentationMode"
            placement="bottom"
            :disabled="shortLabels"
          >
            <button
              type="button"
              class="mm-btn"
              :aria-label="t('canvas.zoomControls.presentationMode')"
              @click="ribbon.startPresentation"
            >
              <MonitorPlay class="w-4 h-4" />
              <MmToolbarLabel
                class="mm-btn__label"
                k="canvas.zoomControls.presentationMode"
              />
            </button>
          </I18nTooltip>
          <I18nTooltip
            v-if="caps.nodeCarousel"
            k="canvas.mindMapPresentationToolbar.slides"
            placement="bottom"
            :disabled="shortLabels"
          >
            <button
              type="button"
              class="mm-btn"
              data-testid="mindmap-ribbon-speech-mode"
              :aria-label="t('canvas.mindMapPresentationToolbar.slides')"
              @click="ribbon.startSpeechMode"
            >
              <Presentation class="w-4 h-4" />
              <MmToolbarLabel
                class="mm-btn__label"
                k="canvas.mindMapPresentationToolbar.slides"
              />
            </button>
          </I18nTooltip>
          <I18nTooltip
            v-if="!teacherOffline"
            :k="
              ribbon.explainLockedUntilConfirm
                ? 'canvas.floatingToolbar.explainNeedsConfirm'
                : aiBlockedByCollab
                  ? 'canvas.toolbar.collabAiBlocked'
                  : 'canvas.floatingToolbar.explain'
            "
            placement="bottom"
            :disabled="
              !ribbon.explainLockedUntilConfirm &&
              !aiBlockedByCollab &&
              (shortLabels || !props.compact)
            "
          >
            <button
              type="button"
              class="mm-btn"
              :class="{
                'is-dimmed':
                  aiBlockedByCollab || !ribbon.hasSelection || ribbon.explainLockedUntilConfirm,
                'mm-btn--explain-locked': ribbon.explainLockedUntilConfirm,
              }"
              data-node-explain-trigger
              :aria-disabled="
                aiBlockedByCollab || !ribbon.hasSelection || ribbon.explainLockedUntilConfirm
              "
              :aria-label="
                ribbon.explainLockedUntilConfirm
                  ? t('canvas.floatingToolbar.explainNeedsConfirm')
                  : aiBlockedByCollab
                    ? t('canvas.toolbar.collabAiBlocked')
                    : t('canvas.floatingToolbar.explain')
              "
              @pointerdown="onExplainPointerDown"
              @click="onExplainClick"
            >
              <Lightbulb class="w-4 h-4" />
              <MmToolbarLabel
                class="mm-btn__label"
                k="canvas.floatingToolbar.explain"
              />
            </button>
          </I18nTooltip>
          <I18nTooltip
            v-if="!teacherOffline"
            k="canvas.mindMapSideToolbar.mindClassroom"
            placement="bottom"
            :disabled="shortLabels"
          >
            <button
              type="button"
              class="mm-btn"
              :aria-label="t('canvas.mindMapSideToolbar.mindClassroom')"
              @click="openClassroom"
            >
              <School class="w-4 h-4" />
              <MmToolbarLabel
                class="mm-btn__label"
                k="canvas.mindMapSideToolbar.mindClassroom"
              />
            </button>
          </I18nTooltip>
          <I18nTooltip
            v-if="studio.enabled"
            :k="
              aiBlockedByCollab
                ? 'canvas.toolbar.collabAiBlocked'
                : studio.generating
                  ? 'canvas.web.building'
                  : 'sidebar.resource.courseResource'
            "
            placement="bottom"
            :disabled="shortLabels && !aiBlockedByCollab && !studio.generating"
          >
            <button
              type="button"
              class="mm-btn"
              :class="{ 'is-dimmed': aiBlockedByCollab }"
              :aria-disabled="aiBlockedByCollab"
              :aria-label="t('sidebar.resource.courseResource')"
              :aria-busy="studio.generating"
              aria-haspopup="dialog"
              @click="openInteractivePage"
            >
              <LoaderCircle
                v-if="studio.generating"
                class="w-4 h-4 animate-spin text-blue-600"
              />
              <PanelsTopLeft
                v-else
                class="w-4 h-4"
              />
              <MmToolbarLabel
                class="mm-btn__label"
                k="sidebar.resource.courseResource"
              />
            </button>
          </I18nTooltip>
        </div>
      </template>

      <template v-if="ribbonTab === 'ai' && showCanvasAiFeatures">
        <div class="mm-btn-group">
          <CanvasImportExistingDiagram
            :compact="props.compact"
            :short-labels="shortLabels"
          />
          <I18nTooltip
            v-if="!caps.conceptMap"
            :k="
              aiBlockedByCollab ? 'canvas.toolbar.collabAiBlocked' : 'canvas.ribbon.topicGenerate'
            "
            placement="bottom"
            :disabled="shortLabels && !aiBlockedByCollab"
          >
            <button
              type="button"
              class="mm-btn"
              :class="{
                'is-dimmed': aiBlockedByCollab,
              }"
              :aria-disabled="aiBlockedByCollab"
              :aria-label="
                aiBlockedByCollab
                  ? t('canvas.toolbar.collabAiBlocked')
                  : t('canvas.ribbon.topicGenerate')
              "
              @click="onGuestAiToolClick($event, () => ribbon.handleAIGenerate())"
            >
              <Sparkles class="w-4 h-4" />
              <MmToolbarLabel
                class="mm-btn__label"
                k="canvas.ribbon.topicGenerate"
              />
            </button>
          </I18nTooltip>
          <ElTooltip
            v-if="caps.docGenerate"
            placement="bottom"
            :disabled="shortLabels && !docGenerateLocked && !aiBlockedByCollab"
          >
            <template #content>
              <I18nText
                v-if="!docGenerateLocked && !aiBlockedByCollab"
                k="canvas.ribbon.docGenerate"
              />
              <I18nText
                v-else-if="aiBlockedByCollab"
                k="canvas.toolbar.collabAiBlocked"
              />
              <span v-else>{{ sourceLock.lockMessage }}</span>
            </template>
            <span
              class="inline-flex shrink-0"
              @click="openDocGenerate('file')"
            >
              <button
                type="button"
                class="mm-btn"
                :class="{
                  'is-active': activeTool === 'document_summary',
                  'is-dimmed': aiBlockedByCollab,
                }"
                :disabled="docGenerateLocked"
                :aria-disabled="aiBlockedByCollab || docGenerateLocked"
                :aria-label="docGenerateTooltip"
                @click.stop="openDocGenerate('file')"
              >
                <FileText class="w-4 h-4" />
                <MmToolbarLabel
                  class="mm-btn__label"
                  k="canvas.ribbon.docGenerate"
                />
              </button>
            </span>
          </ElTooltip>
          <ElTooltip
            v-if="caps.docGenerate"
            placement="bottom"
            :disabled="shortLabels && !webGenerateLocked && !aiBlockedByCollab"
          >
            <template #content>
              <I18nText
                v-if="!webGenerateLocked && !aiBlockedByCollab"
                k="canvas.ribbon.webGenerate"
              />
              <I18nText
                v-else-if="aiBlockedByCollab"
                k="canvas.toolbar.collabAiBlocked"
              />
              <span v-else>{{ sourceLock.lockMessage }}</span>
            </template>
            <span
              class="inline-flex shrink-0"
              @click="openDocGenerate('web')"
            >
              <button
                type="button"
                class="mm-btn"
                :disabled="webGenerateLocked"
                :aria-disabled="aiBlockedByCollab || webGenerateLocked"
                :aria-label="webGenerateTooltip"
                @click.stop="openDocGenerate('web')"
              >
                <Link2 class="w-4 h-4" />
                <MmToolbarLabel
                  class="mm-btn__label"
                  k="canvas.ribbon.webGenerate"
                />
              </button>
            </span>
          </ElTooltip>
          <ElTooltip
            v-if="caps.docGenerate"
            placement="bottom"
            :disabled="shortLabels && !voiceSummaryLocked && !aiBlockedByCollab"
          >
            <template #content>
              <I18nText
                v-if="!voiceSummaryLocked && !aiBlockedByCollab"
                k="canvas.ribbon.voiceSummary"
              />
              <I18nText
                v-else-if="aiBlockedByCollab"
                k="canvas.toolbar.collabAiBlocked"
              />
              <span v-else>{{ sourceLock.lockMessage }}</span>
            </template>
            <span
              class="inline-flex shrink-0"
              @click="openVoiceSummary"
            >
              <button
                type="button"
                class="mm-btn"
                :disabled="voiceSummaryLocked"
                :aria-disabled="aiBlockedByCollab || voiceSummaryLocked"
                :aria-label="voiceSummaryTooltip"
                @click.stop="openVoiceSummary"
              >
                <Mic class="w-4 h-4" />
                <MmToolbarLabel
                  class="mm-btn__label"
                  k="canvas.ribbon.voiceSummary"
                />
              </button>
            </span>
          </ElTooltip>
          <I18nTooltip
            :k="
              aiBlockedByCollab
                ? 'canvas.toolbar.collabAiBlocked'
                : 'canvas.mindMapSideToolbar.waterfall'
            "
            placement="bottom"
            :disabled="shortLabels && !aiBlockedByCollab"
          >
            <button
              type="button"
              class="mm-btn"
              :class="{
                'is-active':
                  caps.thinkingMapChrome || caps.conceptMap
                    ? ribbon.isDiagramBrainstormOpen
                    : activeTool === 'waterfall',
                'is-dimmed': aiBlockedByCollab,
              }"
              :aria-label="
                aiBlockedByCollab
                  ? t('canvas.toolbar.collabAiBlocked')
                  : t('canvas.mindMapSideToolbar.waterfall')
              "
              :aria-disabled="aiBlockedByCollab"
              @click="onGuestAiToolClick($event, () => handleToolSelect('waterfall'))"
            >
              <LayoutGrid class="w-4 h-4" />
              <MmToolbarLabel
                class="mm-btn__label"
                k="canvas.mindMapSideToolbar.waterfall"
              />
            </button>
          </I18nTooltip>
          <I18nTooltip
            :k="
              aiBlockedByCollab
                ? 'canvas.toolbar.collabAiBlocked'
                : 'canvas.mindMapSideToolbar.oneSentence'
            "
            placement="bottom"
            :disabled="shortLabels && !aiBlockedByCollab"
          >
            <button
              type="button"
              class="mm-btn"
              :class="{
                'is-active': activeTool === 'one_sentence',
                'is-dimmed': aiBlockedByCollab,
              }"
              :aria-label="
                aiBlockedByCollab
                  ? t('canvas.toolbar.collabAiBlocked')
                  : t('canvas.mindMapSideToolbar.oneSentence')
              "
              :aria-disabled="aiBlockedByCollab"
              @click="onGuestAiToolClick($event, () => ribbon.openSideTool('one_sentence'))"
            >
              <MessageSquare class="w-4 h-4" />
              <MmToolbarLabel
                class="mm-btn__label"
                k="canvas.mindMapSideToolbar.oneSentence"
              />
            </button>
          </I18nTooltip>
          <I18nTooltip
            v-if="caps.subgraph"
            :k="
              aiBlockedByCollab
                ? 'canvas.toolbar.collabAiBlocked'
                : 'canvas.floatingToolbar.aiSubgraph'
            "
            placement="bottom"
            :disabled="shortLabels && !aiBlockedByCollab"
          >
            <button
              type="button"
              class="mm-btn"
              :class="{
                'is-dimmed': aiBlockedByCollab || !ribbon.hasSelection,
              }"
              :aria-disabled="aiBlockedByCollab || !ribbon.hasSelection"
              :aria-label="
                aiBlockedByCollab
                  ? t('canvas.toolbar.collabAiBlocked')
                  : t('canvas.floatingToolbar.aiSubgraph')
              "
              @click="
                onGuestAiToolClick($event, () =>
                  requireNodeSelection(() => ribbon.requestAiSubgraph())
                )
              "
            >
              <GitBranch class="w-4 h-4" />
              <MmToolbarLabel
                class="mm-btn__label"
                k="canvas.floatingToolbar.aiSubgraph"
              />
            </button>
          </I18nTooltip>
          <I18nTooltip
            k="canvas.toolbar.personalKnowledgeTooltip"
            placement="bottom"
            :disabled="shortLabels"
          >
            <button
              type="button"
              class="mm-btn"
              :class="{ 'is-active': knowledgeButtonOn }"
              :aria-pressed="knowledgeButtonOn"
              :aria-label="t('canvas.toolbar.personalKnowledge')"
              @click="knowledgeOpen = true"
            >
              <Folder class="w-4 h-4" />
              <MmToolbarLabel
                class="mm-btn__label"
                k="canvas.toolbar.personalKnowledge"
              />
            </button>
          </I18nTooltip>
        </div>
      </template>

      <template v-if="ribbonTab === 'research' && !teacherOffline">
        <div class="mm-btn-group">
          <I18nTooltip
            k="canvas.ribbon.teachStudentsTip"
            placement="bottom"
            :disabled="shortLabels"
          >
            <button
              type="button"
              class="mm-btn"
              data-testid="mindmap-ribbon-teach-students"
              :aria-label="t('canvas.ribbon.teachStudents')"
              @click="teachStudents"
            >
              <svg
                class="w-4 h-4"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="2"
                stroke-linecap="round"
                stroke-linejoin="round"
                aria-hidden="true"
              >
                <rect
                  x="2.5"
                  y="3"
                  width="16"
                  height="12"
                  rx="1.5"
                />
                <path d="M6 7.5h7M6 11h4.5" />
                <path d="M4 18.5h12" />
                <path d="M15.5 12.5 21.5 21" />
              </svg>
              <MmToolbarLabel
                class="mm-btn__label"
                k="canvas.ribbon.teachStudents"
              />
            </button>
          </I18nTooltip>
          <ElTooltip
            :content="mindMateLabel"
            placement="bottom"
            :disabled="shortLabels"
          >
            <button
              type="button"
              class="mm-btn"
              :class="{
                'is-active': ribbon.isMindmateOpen,
              }"
              :aria-label="mindMateLabel"
              @click="ribbon.toggleMindmate"
            >
              <Bot class="w-4 h-4" />
              <MmToolbarLabel
                class="mm-btn__label"
                :text="mindMateLabel"
              />
            </button>
          </ElTooltip>
          <I18nTooltip
            k="canvas.ribbon.shareToSeminarTip"
            placement="bottom"
            :disabled="shortLabels"
          >
            <button
              type="button"
              class="mm-btn"
              :aria-label="t('canvas.ribbon.shareToSeminar')"
              @click="openShareToSeminar"
            >
              <Share2 class="w-4 h-4" />
              <MmToolbarLabel
                class="mm-btn__label"
                k="canvas.ribbon.shareToSeminar"
              />
            </button>
          </I18nTooltip>
        </div>
      </template>

      <template v-if="ribbonTab === 'advanced' && caps.advancedLayout">
        <CanvasToolbarMindMapAdvanced v-if="caps.mindMapV2" />
        <CanvasToolbarThinkingMapAdvanced v-else />
      </template>
    </div>
    <button
      v-show="trackOverflowing"
      type="button"
      class="mm-toolbar__nudge mm-toolbar__nudge--right"
      :disabled="!canScrollRight"
      :aria-label="t('canvas.mindMapSlideOverlay.next')"
      @click="scrollTrack(1)"
    >
      <span
        class="mm-toolbar__nudge-tri"
        aria-hidden="true"
      />
    </button>
    <CanvasFileShareButton />
    <CanvasShareToSeminarDialog v-model="shareSeminarOpen" />
    <CanvasKnowledgeModal v-model:open="knowledgeOpen" />
    <InteractivePageStudio
      v-if="localStudio && studio.mode !== 'idle'"
      :key="authStore.user?.id"
      :visible="studio.mode === 'open'"
      @generating="studio.generating = $event"
      @close="studio.mode = 'hidden'"
    />
    <HanddrawnImportManualDialog
      v-if="!teacherOffline"
      v-model:draft="handdrawnManual"
      @confirm="confirmHanddrawnManual"
      @cancel="cancelHanddrawnManual"
    />
  </div>
</template>

<style src="./mindMapToolbarButtons.css"></style>
<style scoped src="./canvasToolbarMindMap.css"></style>
<style src="./canvasToolbarMindMapPopper.css"></style>
