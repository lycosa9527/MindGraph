<script setup lang="ts">
/**
 * MobileCanvasPage — Simplified mobile diagram editor.
 * Vue Flow with touch support, minimal top toolbar, canvas model menu at the bottom.
 * Reuses DiagramCanvas + stores from desktop, but strips collaboration, presentation,
 * and other desktop-only features. Concept map: 启用 AI in the top bar.
 */
import { computed, onUnmounted, provide, ref, watch } from 'vue'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'

import { storeToRefs } from 'pinia'

import {
  Bot,
  LayoutGrid,
  Maximize2,
  Plus,
  Save,
  Share2,
  Sparkles,
  Trash2,
  Undo2,
} from '@lucide/vue'

import CanvasLlmMenuDropdown from '@/canvas-ribbon/CanvasLlmMenuDropdown.vue'
import { isCanvasEditorRibbonFamily } from '@/canvas-ribbon/canvasEditorRibbon'
import {
  ConceptMapFocusReviewPicker,
  ConceptMapLabelPicker,
  ConceptMapRootConceptPicker,
} from '@/components/canvas'
import CanvasDiagramOptimizeButton from '@/components/canvas/CanvasDiagramOptimizeButton.vue'
import CanvasFileShareButton from '@/components/canvas/CanvasFileShareButton.vue'
import DiagramShareReadonlyBar from '@/components/canvas/DiagramShareReadonlyBar.vue'
import MindMapAiToolIcon from '@/components/canvas/MindMapAiToolIcon.vue'
import MindMapWaterfallPanel from '@/components/canvas/MindMapWaterfallPanel.vue'
import NovakConceptMapGenerateModal from '@/components/canvas/NovakConceptMapGenerateModal.vue'
import DiagramCanvasHost from '@/components/diagram/DiagramCanvasHost.vue'
import LearningAssignmentCanvasBar from '@/components/learningSpace/LearningAssignmentCanvasBar.vue'
import MobileCanvasContentLevelButton from '@/components/mobile/MobileCanvasContentLevelButton.vue'
import MobileCanvasExportButton from '@/components/mobile/MobileCanvasExportButton.vue'
import MobileLearningSheetButton from '@/components/mobile/MobileLearningSheetButton.vue'
import { DiagramBrainstormPanel, RootConceptModal } from '@/components/panels'
import {
  getDiagramBrainstorm,
  getDiagramOperations,
  getPanelCoordinator,
  useCanvasToolbarApps,
  useInlineRecommendationsCoordinator,
  useLanguage,
  useNodeActions,
  useNotifications,
} from '@/composables'
import {
  diagramShareEditorName,
  diagramShareRole,
  leaveDiagramShareSession,
} from '@/composables/canvas/diagramShareSession'
import { useCanvasMouseButtonGuard } from '@/composables/canvas/useCanvasMouseButtonGuard'
import {
  clearBlankCanvasLoadDedupe,
  getDiagramDataType,
} from '@/composables/canvasPage/newCanvasBootstrap'
import { redirectComingSoonBlankCanvas } from '@/composables/canvasPage/rejectComingSoonBlankCanvas'
import { useCanvasAutoSaveStatus } from '@/composables/canvasPage/useCanvasAutoSaveStatus'
import { useCanvasUnsavedLeaveGuard } from '@/composables/canvasPage/useCanvasUnsavedLeaveGuard'
import { useDiagramSnapshotCapture } from '@/composables/canvasPage/useDiagramSnapshotCapture'
import { useNewCanvasTypeQueryBootstrap } from '@/composables/canvasPage/useNewCanvasTypeQueryBootstrap'
import {
  bindMindMapExternalPanelClose,
  resetMindMapSideToolbarState,
  watchHomeworkLearningSheet,
} from '@/composables/canvasToolbar/useMindMapSideToolbarState'
import { eventBus } from '@/composables/core/useEventBus'
import { DiagramSessionKey } from '@/composables/diagram/useDiagramSession'
import { useDiagramAutoSave } from '@/composables/editor/useDiagramAutoSave'
import { useSnapshotHistory } from '@/composables/editor/useSnapshotHistory'
import { useKittyVoiceSelectionBus } from '@/composables/kitty/useKittyVoiceSelectionBus'
import { useHomeworkCanvasRoute } from '@/composables/learningSpace/useHomeworkCanvasRoute'
import { useLearningAiGate } from '@/composables/learningSpace/useLearningAiGate'
import { useMindMapV2Chrome } from '@/composables/mindMap/useMindMapV2Chrome'
import {
  bindMobileCanvasHeaderSave,
  publishMobileCanvasHeaderSaveStatus,
} from '@/composables/mobile/mobileCanvasHeaderSaveStatus'
import { useMobileCanvasEventHandlers } from '@/composables/mobile/useMobileCanvasEventHandlers'
import { useMobileCanvasRouteLoader } from '@/composables/mobile/useMobileCanvasRouteLoader'
import { useMobileCanvasToolbar } from '@/composables/mobile/useMobileCanvasToolbar'
import { shouldBypassTrainingLeaveConfirm } from '@/composables/training/applyTrainingSnapshot'
import { paintInteractEditSpec } from '@/composables/training/trainingInteractCanvas'
import { useTrainingCanvasGenerate } from '@/composables/training/useTrainingCanvasGenerate'
import { effectiveCanvasInputMode } from '@/config/canvasInputMode'
import {
  type DiagramSession,
  useAuthStore,
  useConceptMapRelationshipStore,
  useDiagramStore,
  useFeatureFlagsStore,
  useLLMResultsStore,
  usePanelsStore,
  useUIStore,
} from '@/stores'
import { useConceptMapFocusReviewStore } from '@/stores/conceptMapFocusReview'
import { useConceptMapRootConceptReviewStore } from '@/stores/conceptMapRootConceptReview'
import {
  homeworkCanvasFlushKey,
  useLearningAssignmentCanvasStore,
} from '@/stores/learningAssignmentCanvas'
import { useMindMapSubgraphPreviewStore } from '@/stores/mindMapSubgraphPreview'
import { useSavedDiagramsStore } from '@/stores/savedDiagrams'
import { useTrainingStore } from '@/stores/training'
import type { DiagramType } from '@/types'
import { DEFAULT_CHART_TYPE_KEY, diagramTypeFromKey } from '@/utils/diagramTypeKeys'

const diagramStore = useDiagramStore()
provide(DiagramSessionKey, diagramStore as unknown as DiagramSession)
const route = useRoute()
const uiStore = useUIStore()
const authStore = useAuthStore()
const savedDiagramsStore = useSavedDiagramsStore()
const training = useTrainingStore()
const llmResultsStore = useLLMResultsStore()
const panelsStore = usePanelsStore()
getDiagramOperations()

const focusReviewStore = useConceptMapFocusReviewStore()
const rootConceptReviewStore = useConceptMapRootConceptReviewStore()
const relationshipStore = useConceptMapRelationshipStore()
const { activeEntry: relationshipActiveEntry } = storeToRefs(relationshipStore)
const featureFlagsStore = useFeatureFlagsStore()
const { t, currentLanguage, promptLanguage } = useLanguage()
const notify = useNotifications()
const router = useRouter()

getPanelCoordinator()
const { startSession: startDiagramBrainstormSession } = getDiagramBrainstorm({
  onError: (err: string) => notify.error(err),
})

const { handleAIGenerate, handleConceptGeneration, isAIGenerating } = useCanvasToolbarApps()
useTrainingCanvasGenerate(handleAIGenerate)
const lsCanvas = useLearningAssignmentCanvasStore()
useHomeworkCanvasRoute()
const diagramAutoSave = useDiagramAutoSave({
  getTargetDiagramId: () => {
    const fromQuery = route.query.diagramId ?? route.query.diagram_id
    const queryId = typeof fromQuery === 'string' && fromQuery ? fromQuery : null
    const homeworkId = lsCanvas.assignment?.submission?.diagram_id ?? null
    const activeId = savedDiagramsStore.activeDiagramId
    if (lsCanvas.isActive) {
      if (!lsCanvas.draftHydrated) return null
      if (lsCanvas.isSubmitted) return null
      if (activeId) return activeId
      if (homeworkId) return homeworkId
      return queryId
    }
    return activeId || queryId
  },
  onSaved: ({ diagramId }) => {
    if (!diagramId || !lsCanvas.isActive) return
    void lsCanvas.bindDraftDiagram(diagramId).catch((err: unknown) => {
      console.error('[LearningSpace] Failed to bind homework draft', err)
    })
  },
})
provide(homeworkCanvasFlushKey, async () => {
  const result = await diagramAutoSave.flushOnLeave()
  if (result.reason === 'error') {
    throw new Error('homework diagram save failed')
  }
})
const snapshotHistory = useSnapshotHistory()
useDiagramSnapshotCapture({
  snapshotHistory,
  isDiagramOwner: computed(() => diagramStore.collabIsDiagramOwner),
})
const previewStore = useMindMapSubgraphPreviewStore()
const inlineRecCoordinator = useInlineRecommendationsCoordinator()
useNodeActions()

useKittyVoiceSelectionBus('MobileCanvasPage')
useCanvasMouseButtonGuard()

const chartType = computed(() => uiStore.selectedChartType)
const canvasInputMode = computed(() => effectiveCanvasInputMode(uiStore.canvasInputMode, true))
const phonePanButtons = computed(() => (canvasInputMode.value === 'mobile' ? [0, 1, 2] : null))
const diagramType = computed<DiagramType | null>(() => diagramTypeFromKey(chartType.value))
const isConceptMap = computed(() => diagramStore.type === 'concept_map')
const useMindMapV2 = useMindMapV2Chrome()
const fitViewOnInit = computed(() => !isConceptMap.value && !useMindMapV2.value)

const { showCanvasAiFeatures } = useLearningAiGate()
const showProfessionalContent = computed(
  () =>
    showCanvasAiFeatures.value &&
    isCanvasEditorRibbonFamily(diagramStore.type, diagramStore.mindMapCanvasMode)
)
watchHomeworkLearningSheet()

const {
  isSaving,
  showDiagramBrainstorm,
  activeTool,
  handleSave,
  handleAddNode,
  handleDeleteSelected,
  handleToolbarAI,
  toggleConceptMapAiToolbar,
  toggleAiBrainstorm,
  toggleDiagramBrainstorm,
  closeActiveTool,
  handleFitToScreen,
  handleUndo,
} = useMobileCanvasToolbar({
  diagramStore,
  authStore,
  llmResultsStore,
  panelsStore,
  diagramAutoSave,
  saveGuardState: () => ({
    llmGenerating: llmResultsStore.isGenerating,
    subgraphGenerating: previewStore.isGenerating,
    collabSessionActive: diagramStore.collabSessionActive,
    isCollabGuest: false,
  }),
  isConceptMap,
  isAIGenerating,
  handleAIGenerate,
  handleConceptGeneration,
  translate: t,
  notifySuccess: (message) => notify.success(message),
  notifyWarning: (message) => notify.warning(message),
})

const showMobileBrainstorm = computed(() => useMindMapV2.value && activeTool.value === 'waterfall')

bindMindMapExternalPanelClose(() => panelsStore.aiBrainstormPanel.isOpen, closeActiveTool)

watch(
  () => diagramStore.type,
  () => {
    closeActiveTool()
  }
)

bindMobileCanvasHeaderSave(() => {
  if (diagramShareRole.value === 'viewer') return
  void handleSave()
})

const { autoSavedStatusText } = useCanvasAutoSaveStatus({
  diagramAutoSave,
  isAuthenticated: computed(() => authStore.isAuthenticated),
  isSlotsFullyUsed: computed(() => savedDiagramsStore.isSlotsFullyUsed),
  activeDiagramId: computed(() => savedDiagramsStore.activeDiagramId),
})

const saveStatusDirty = computed(
  () => diagramAutoSave.isDirty.value && !diagramAutoSave.isSaving.value
)

publishMobileCanvasHeaderSaveStatus({
  text: autoSavedStatusText,
  isSaving: diagramAutoSave.isSaving,
  isDirty: diagramAutoSave.isDirty,
})

const mobileCanvasEvents = useMobileCanvasEventHandlers({
  diagramStore,
  authStore,
  focusReviewStore,
  rootConceptReviewStore,
  isConceptMap,
  isAIGenerating,
  startDiagramBrainstormSession,
  handleAIGenerate,
  handleConceptGeneration,
  translate: t,
  notifyWarning: (message) => notify.warning(message),
})

useMobileCanvasRouteLoader({
  diagramStore,
  authStore,
  uiStore,
  llmResultsStore,
  savedDiagramsStore,
  featureFlagsStore,
  inlineRecCoordinator,
  diagramType,
  currentLanguage,
  promptLanguage,
  translate: t,
  notifySuccess: (message) => notify.success(message),
  notifyWarning: (message) => notify.warning(message),
  notifyError: (message) => notify.error(message),
  onCollabClear: () => diagramStore.setCollabSessionActive(false),
  diagramAutoSave,
})

const preserveDiagramForKittyHub = ref(false)

onBeforeRouteLeave((to) => {
  preserveDiagramForKittyHub.value = to.path === '/m/kitty' || to.name === 'MobileKitty'
})

useCanvasUnsavedLeaveGuard({
  isDirty: diagramAutoSave.isDirty,
  shouldBypassLeaveConfirm: () => shouldBypassTrainingLeaveConfirm(training.snapshot.state),
})

watch(
  () => panelsStore.diagramBrainstormPanel.isOpen,
  (isOpen) => {
    showDiagramBrainstorm.value = isOpen
  }
)

watch(
  () => uiStore.selectedChartType,
  () => {
    if (!diagramType.value) {
      return
    }
    // Sync chrome type only. Blank loads owned by route bootstrap /
    // switch helpers — never load here (double paint).
    diagramStore.setDiagramType(diagramType.value)
  },
  { immediate: true }
)

useNewCanvasTypeQueryBootstrap({
  route,
  setDiagramType: (type) => diagramStore.setDiagramType(type),
  clearActiveDiagram: () => savedDiagramsStore.clearActiveDiagram(),
  loadDefaultTemplate: (type) => diagramStore.loadDefaultTemplate(type),
  setSelectedChartType: (name) => uiStore.setSelectedChartType(name),
  hasDiagramData: () => Boolean(diagramStore.data),
  currentDiagramType: () => diagramStore.type,
  currentDataType: () => getDiagramDataType(diagramStore.data),
  onComingSoonBlocked: () => {
    void redirectComingSoonBlankCanvas({
      router,
      routePath: route.path,
      notifyWarningKey: (key) => notify.warningKey(key),
    })
  },
  afterBlankLoad: (type) => {
    paintInteractEditSpec((spec, diagramType) => diagramStore.loadFromSpec(spec, diagramType), type)
  },
})

onUnmounted(() => {
  inlineRecCoordinator.teardown()
  mobileCanvasEvents.teardown()
  const flushPromise = diagramAutoSave.flushOnLeave()
  void flushPromise.finally(() => {
    void leaveDiagramShareSession()
  })
  diagramAutoSave.teardown()
  focusReviewStore.clear()
  rootConceptReviewStore.clear()

  resetMindMapSideToolbarState()
  if (!preserveDiagramForKittyHub.value) {
    clearBlankCanvasLoadDedupe()
    diagramStore.reset()
  }
  useLLMResultsStore().reset()
  usePanelsStore().reset()
  uiStore.setSelectedChartType(DEFAULT_CHART_TYPE_KEY)
  uiStore.setFreeInputValue('')

  void flushPromise.finally(() => {
    if (!preserveDiagramForKittyHub.value) {
      savedDiagramsStore.clearActiveDiagram()
    }
  })
})
</script>

<template>
  <div class="mobile-canvas flex flex-col flex-1 min-h-0 bg-gray-50 relative overflow-hidden">
    <CanvasFileShareButton />
    <DiagramShareReadonlyBar
      v-if="diagramShareRole === 'viewer'"
      :editor-name="diagramShareEditorName"
    />
    <!-- Top toolbar (fixed, no zoom/pan) -->
    <div
      :class="[
        'mobile-toolbar flex flex-col w-full bg-white border-b border-gray-200 shrink-0 touch-none',
        isConceptMap ? 'mobile-toolbar--concept-map' : '',
      ]"
    >
      <div
        :class="[
          'flex items-stretch w-full px-1.5 py-1.5 gap-1',
          isConceptMap
            ? 'mobile-toolbar-row--concept-map'
            : useMindMapV2
              ? 'mobile-toolbar-row--mind-map'
              : 'justify-evenly',
        ]"
      >
        <button
          class="toolbar-btn"
          :class="{ 'toolbar-btn--dirty': saveStatusDirty }"
          :disabled="isSaving || diagramShareRole === 'viewer'"
          :aria-label="t('canvas.toolbar.save', '保存')"
          @click="handleSave"
        >
          <Save :size="18" />
          <span class="toolbar-label"><I18nText k="canvas.toolbar.save" /></span>
        </button>

        <button
          class="toolbar-btn"
          :disabled="diagramStore.type === 'concept_map'"
          :aria-label="t('canvas.toolbar.add', '添加')"
          @click="handleAddNode"
        >
          <Plus :size="18" />
          <span class="toolbar-label"><I18nText k="canvas.toolbar.add" /></span>
        </button>

        <button
          class="toolbar-btn"
          :aria-label="t('canvas.toolbar.delete', '删除')"
          @click="handleDeleteSelected"
        >
          <Trash2 :size="18" />
          <span class="toolbar-label"><I18nText k="canvas.toolbar.delete" /></span>
        </button>

        <!-- 概念图：5 等分；生成概念 = Sparkles，启动 AI = Bot -->
        <template v-if="isConceptMap">
          <button
            class="toolbar-btn toolbar-btn--primary"
            :class="{ 'toolbar-btn--generating': isAIGenerating }"
            @click="handleToolbarAI"
          >
            <Sparkles
              :size="18"
              class="ai-icon"
            />
            <span class="toolbar-label truncate max-w-full"
              ><I18nText k="canvas.toolbar.aiGenerate"
            /></span>
          </button>
          <button
            type="button"
            class="toolbar-btn toolbar-btn--ai"
            :class="{ 'toolbar-btn--ai-on': llmResultsStore.selectedModel }"
            @click="toggleConceptMapAiToolbar"
          >
            <Bot
              :size="18"
              class="ai-icon"
            />
            <span class="toolbar-label truncate max-w-full"><I18nText k="aiModel.enableAi" /></span>
          </button>
        </template>
        <template v-else>
          <button
            class="toolbar-btn toolbar-btn--primary"
            :class="{
              'toolbar-btn--generating': isAIGenerating,
            }"
            :aria-label="t('canvas.toolbar.aiGenerate', 'AI生成')"
            @click="handleToolbarAI"
          >
            <Sparkles
              :size="18"
              class="ai-icon"
            />
            <span class="toolbar-label"><I18nText k="canvas.toolbar.aiGenerate" /></span>
          </button>
          <button
            v-if="useMindMapV2"
            type="button"
            class="toolbar-btn toolbar-btn--brainstorm"
            :class="{ 'toolbar-btn--active': activeTool === 'waterfall' }"
            :aria-label="t('canvas.mindMapSideToolbar.waterfall')"
            @click="toggleAiBrainstorm"
          >
            <MindMapAiToolIcon kind="brainstorm" />
            <span class="toolbar-label"><I18nText k="canvas.mindMapSideToolbar.waterfall" /></span>
          </button>
          <button
            v-if="!useMindMapV2"
            class="toolbar-btn toolbar-btn--purple"
            :class="{ 'toolbar-btn--active': showDiagramBrainstorm }"
            :aria-label="t('panel.aiBrainstorm')"
            @click="toggleDiagramBrainstorm"
          >
            <LayoutGrid :size="18" />
            <span class="toolbar-label"><I18nText k="panel.aiBrainstorm" /></span>
          </button>
        </template>
      </div>
    </div>

    <div
      v-if="lsCanvas.isActive"
      data-testid="mobile-homework-submit-bar"
      class="mobile-homework-submit-bar shrink-0"
    >
      <LearningAssignmentCanvasBar compact />
    </div>

    <!-- Diagram canvas with touch support (only this area is pannable/zoomable) -->
    <div class="canvas-area flex-1 min-h-0 relative overflow-hidden">
      <DiagramCanvasHost
        v-if="diagramStore.data"
        class="absolute inset-0 canvas-touch"
        :show-background="true"
        :show-minimap="false"
        :fit-view-on-init="fitViewOnInit"
        :concept-map-initial-topic-fit="isConceptMap"
        :hand-tool-active="false"
        :collab-locked-node-ids="[]"
        :input-mode="canvasInputMode"
        :pan-on-drag-buttons="phonePanButtons"
      />
      <div
        v-else
        class="flex items-center justify-center h-full text-gray-400 text-sm"
      >
        <I18nText k="canvas.emptyState" />
      </div>

      <div class="mobile-zoom-controls absolute inset-e-3 bottom-3 z-40 flex flex-col gap-1.5">
        <button
          type="button"
          class="mobile-zoom-btn"
          data-testid="mobile-canvas-fit"
          :aria-label="t('canvas.zoomControls.fitCanvas')"
          @click="handleFitToScreen"
        >
          <Maximize2 :size="18" />
        </button>
        <button
          type="button"
          class="mobile-zoom-btn"
          data-testid="mobile-canvas-undo"
          :disabled="!diagramStore.canUndo || diagramShareRole === 'viewer'"
          :aria-label="t('canvas.toolbar.undo')"
          @click="handleUndo"
        >
          <Undo2 :size="18" />
        </button>
        <MobileCanvasContentLevelButton v-if="showProfessionalContent" />
      </div>
    </div>

    <!-- Concept map: relationship / root / focus pickers (same as desktop bar, mobile strip) -->
    <div
      v-if="
        isConceptMap &&
        (relationshipActiveEntry ||
          rootConceptReviewStore.showPicker ||
          focusReviewStore.showPicker)
      "
      class="concept-map-pickers-row shrink-0 z-20 px-2 py-1.5 bg-white/95 border-t border-gray-200 touch-none"
    >
      <ConceptMapLabelPicker
        v-if="relationshipActiveEntry"
        class="w-full min-w-0"
      />
      <ConceptMapRootConceptPicker
        v-else-if="rootConceptReviewStore.showPicker"
        class="w-full min-w-0"
      />
      <ConceptMapFocusReviewPicker
        v-else-if="focusReviewStore.showPicker"
        class="w-full min-w-0"
      />
    </div>

    <NovakConceptMapGenerateModal v-if="showCanvasAiFeatures" />

    <div
      class="mobile-bottom-bar shrink-0 px-3 py-2 bg-white/90 backdrop-blur-md border-t border-gray-200 touch-none"
    >
      <div class="flex items-center justify-between gap-2">
        <CanvasLlmMenuDropdown
          v-if="showCanvasAiFeatures"
          test-id="mobile-canvas-llm-menu"
          touch
        />

        <div class="ms-auto flex min-w-0 items-center justify-end gap-2">
          <MobileLearningSheetButton
            v-if="useMindMapV2 && lsCanvas.showLearningSheet"
            :disabled="diagramShareRole === 'viewer'"
          />
          <CanvasDiagramOptimizeButton mobile />
          <button
            type="button"
            class="bottom-btn flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-gray-100 active:bg-gray-200"
            :aria-label="t('canvas.share.button')"
            @click="eventBus.emit('canvas:share_requested', {})"
          >
            <Share2
              :size="16"
              class="text-gray-700"
            />
            <span class="text-xs font-medium text-gray-700"
              ><I18nText k="canvas.share.button"
            /></span>
          </button>
          <MobileCanvasExportButton :mind-map-export="useMindMapV2" />
        </div>
      </div>
    </div>

    <!--
      Node palette / root concept: must render after canvas so the overlay wins hit-testing
      (Vue Flow + mobile touch use capture on the canvas; z-index must also clear .canvas-area).
    -->
    <Transition name="palette-slide">
      <div
        v-if="!useMindMapV2 && showDiagramBrainstorm && panelsStore.diagramBrainstormPanel.isOpen"
        class="mobile-diagram-brainstorm-overlay absolute inset-0 z-100 flex flex-col touch-manipulation bg-white"
        style="top: var(--mg-mobile-palette-top, 9.5rem)"
      >
        <RootConceptModal
          v-if="isConceptMap"
          @close="panelsStore.closeDiagramBrainstorm"
        />
        <DiagramBrainstormPanel
          v-else
          @close="panelsStore.closeDiagramBrainstorm"
        />
      </div>
    </Transition>

    <div
      v-if="showMobileBrainstorm"
      class="mobile-brainstorm-sheet"
    >
      <MindMapWaterfallPanel @close="closeActiveTool" />
    </div>
  </div>
</template>

<style scoped src="./mobileCanvasPage.scoped.css"></style>

<style src="./mobileCanvasPage.global.css"></style>
