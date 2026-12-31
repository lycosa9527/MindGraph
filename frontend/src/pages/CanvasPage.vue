<script setup lang="ts">
/**
 * CanvasPage - Full canvas editor page with Vue Flow integration
 *
 * Store cleanup on exit (onUnmounted): ``clearCanvasEphemeralSession`` (LLM,
 * panels, translate, relationship, Kitty session UI, node indicators, side
 * toolbar, virtual keyboard, learning sheet) plus diagram/savedDiagrams/
 * oneSentence, file-center session, snapshots, presentation, and partial UI
 * reset — avoids stale state and lingering SSE on re-entry.
 *
 * In-session reset (ribbon Reset): ``applyCanvasSessionReset`` → shared
 * ephemeral clears + ``diagram:reset_requested`` for page-local refs.
 *
 * Users access this page via:
 * 1. InternationalLanding prompt — generates, then navigates here with a pre-loaded diagram
 * 2. InternationalLanding cards — "在画布中创建" → navigates here with a diagram type
 *
 * AI generate lives on the status bar and the ribbon. It uses useAutoComplete
 * to generate content based on the topic extracted from existing nodes.
 *
 * Auto-save functionality (event + state driven):
 * - User edits: debounced auto-save on diagram changes (2 second delay)
 * - LLM generating: skip routine auto-save; persist after each model on llm:model_completed
 * - LLM all done: final flush on llm:generation_completed
 * - Auto-updates if diagram is already in library; auto-saves new if slots available
 */
import { computed, nextTick, onMounted, onUnmounted, provide, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { storeToRefs } from 'pinia'

import MindMapClassroomRemote from '@/canvas-ribbon/MindMapClassroomRemote.vue'
import MindMapStatusBar from '@/canvas-ribbon/MindMapStatusBar.vue'
import { isCanvasEditorRibbonFamily } from '@/canvas-ribbon/canvasEditorRibbon'
import { diagramRibbonCapabilities } from '@/canvas-ribbon/diagramRibbonCapabilities'
import {
  CanvasChrome,
  CanvasTopBar,
  ConceptMapFocusReviewPicker,
  ConceptMapLabelPicker,
  ConceptMapRootConceptPicker,
  MindClassroomLaunchDialog,
  MindClassroomLectureOverlay,
  MindClassroomSlidePane,
  MindMapPresentationSideToolbar,
  MindMapSidePanel,
  MindMapSlideOverlay,
  PresentationTimerHud,
  PresentationTimerOverlay,
} from '@/components/canvas'
import CanvasCachedResultNotice from '@/components/canvas/CanvasCachedResultNotice.vue'
import CanvasCollabOverlay from '@/components/canvas/CanvasCollabOverlay.vue'
import CanvasTranslateProgressBanner from '@/components/canvas/CanvasTranslateProgressBanner.vue'
import DiagramShareReadonlyBar from '@/components/canvas/DiagramShareReadonlyBar.vue'
import DragPracticePanel from '@/components/canvas/DragPracticePanel.vue'
import DragPracticeSetupModal from '@/components/canvas/DragPracticeSetupModal.vue'
import ExpertSkeletonPanel from '@/components/canvas/ExpertSkeletonPanel.vue'
import HanddrawnFocusQuestionPrompt from '@/components/canvas/HanddrawnFocusQuestionPrompt.vue'
import LearningSheetExportNudge from '@/components/canvas/LearningSheetExportNudge.vue'
import LearningSheetFloatBar from '@/components/canvas/LearningSheetFloatBar.vue'
import NovakConceptMapGenerateModal from '@/components/canvas/NovakConceptMapGenerateModal.vue'
import DiagramCanvasHost from '@/components/diagram/DiagramCanvasHost.vue'
import KittyCanvasAnchor from '@/components/kitty/KittyCanvasAnchor.vue'
import LearningAssignmentCanvasBar from '@/components/learningSpace/LearningAssignmentCanvasBar.vue'
import { DiagramBrainstormPanel, MindmatePanel, RootConceptModal } from '@/components/panels'
import {
  eventBus,
  getDiagramBrainstorm,
  getDiagramOperations,
  getPanelCoordinator,
  useCanvasKittyDesktopPairing,
  useCanvasSelectionReset,
  useDiagramSpecForPersist,
  useEventBus,
  useKittyDesktopRemoteSync,
  useLanguage,
  useNotifications,
  useSnapshotHistory,
} from '@/composables'
import { useSchoolTierFeatures } from '@/composables/auth/useSchoolTierFeatures'
import {
  diagramShareEditorName,
  diagramShareRole,
  leaveDiagramShareSession,
} from '@/composables/canvas/diagramShareSession'
import { useCanvasMouseButtonGuard } from '@/composables/canvas/useCanvasMouseButtonGuard'
import { useClassroomRemoteVisibility } from '@/composables/canvas/useClassroomRemotePosition'
import {
  applyCanvasKittySeedFromRoute,
  canvasKittySeedQueryKeysPresent,
} from '@/composables/canvasPage/applyCanvasKittySeedFromRoute'
import { clearCanvasEphemeralSession } from '@/composables/canvasPage/clearCanvasEphemeralSession'
import {
  VALID_DIAGRAM_TYPES,
  diagramTypeMap,
  diagramTypeToChineseMap,
} from '@/composables/canvasPage/diagramTypeMaps'
import {
  clearBlankCanvasLoadDedupe,
  getDiagramDataType,
  isNewCanvasTypeQuery,
  loadBlankCanvasForType,
  resolveDiagramTypeFromQuery,
  shouldPriority3LoadDefaultTemplate,
} from '@/composables/canvasPage/newCanvasBootstrap'
import { registerCanvasPageDiagramEventBus } from '@/composables/canvasPage/registerCanvasPageDiagramEventBus'
import { registerCanvasPageNewDiagramHandler } from '@/composables/canvasPage/registerCanvasPageNewDiagramHandler'
import { registerCanvasPageResetHandler } from '@/composables/canvasPage/registerCanvasPageResetHandler'
import { registerMindMapRibbonPageBridge } from '@/composables/canvasPage/registerMindMapRibbonPageBridge'
import { redirectComingSoonBlankCanvas } from '@/composables/canvasPage/rejectComingSoonBlankCanvas'
import {
  canvasQueryAfterFailedLibrarySwitch,
  shouldRestoreCanvasQueryAfterFailedLibrarySwitch,
} from '@/composables/canvasPage/restoreCanvasQueryAfterFailedLibrarySwitch'
import { shouldSkipLibraryReloadForActiveDiagram } from '@/composables/canvasPage/skipLibraryReloadDuringGeneration'
import { useCanvasPageEditorShortcuts } from '@/composables/canvasPage/useCanvasPageEditorShortcuts'
import { useCanvasPageLibrarySnapshots } from '@/composables/canvasPage/useCanvasPageLibrarySnapshots'
import { useCanvasPageMountedHandlers } from '@/composables/canvasPage/useCanvasPageMountedHandlers'
import { useCanvasPagePresentation } from '@/composables/canvasPage/useCanvasPagePresentation'
import { useCanvasPageWorkshopCollab } from '@/composables/canvasPage/useCanvasPageWorkshopCollab'
import { useNewCanvasTypeQueryBootstrap } from '@/composables/canvasPage/useNewCanvasTypeQueryBootstrap'
import {
  ensureCanvasVirtualKeyboardUiVersionSync,
  toggleCanvasVirtualKeyboard,
} from '@/composables/canvasToolbar'
import { useCanvasToolbarApps } from '@/composables/canvasToolbar/useCanvasToolbarApps'
import {
  bindMindMapExternalPanelClose,
  useMindMapSideToolbarState,
  watchHomeworkLearningSheet,
} from '@/composables/canvasToolbar/useMindMapSideToolbarState'
import { isCollabGuestAiBlocked } from '@/composables/collab/useCollabGuestAiGate'
import { swissGlassConfirm } from '@/composables/common/useSwissGlassConfirm'
import {
  diagramSpecLikelyNeedsMarkdownPipeline,
  loadDiagramMarkdownPipeline,
} from '@/composables/core/diagramMarkdownPipeline'
import { DiagramSessionKey } from '@/composables/diagram/useDiagramSession'
import { resolveCanvasPersistTargetId } from '@/composables/editor/canvasPersistTarget'
import { useDiagramAutoSave } from '@/composables/editor/useDiagramAutoSave'
import { useMindMapRagBranchExpand } from '@/composables/editor/useMindMapRagBranchExpand'
import {
  FILE_CENTER_ACTIVE_PACKAGE_KEY,
  createFileCenterActivePackage,
} from '@/composables/fileCenter/useFileCenterActivePackage'
import { buildKittyDiagramContext } from '@/composables/kitty/buildKittyDiagramContext'
import { handleKittyAutoCompleteBranchRequest } from '@/composables/kitty/handleKittyAutoCompleteBranchRequest'
import { handleKittyAddNodeWithRecommendationsRequest } from '@/composables/kitty/kittyAddNodeWithRecommendations'
import { KITTY_CANVAS_OWNER_KEY } from '@/composables/kitty/kittyCanvasOwnerKey'
import { registerKittyDiagramMutationBus } from '@/composables/kitty/registerKittyDiagramMutationBus'
import { useKittyCanvasOwnerAgent } from '@/composables/kitty/useKittyCanvasOwnerAgent'
import { useKittyDesktopCanvasWakeStream } from '@/composables/kitty/useKittyDesktopCanvasWakeStream'
import { useKittyDesktopLiveSpecPublish } from '@/composables/kitty/useKittyDesktopLiveSpecPublish'
import { useKittyDesktopLlmModelPublish } from '@/composables/kitty/useKittyDesktopLlmModelPublish'
import { useKittyDesktopSelectionPublish } from '@/composables/kitty/useKittyDesktopSelectionPublish'
import { useKittyDesktopVoicePhase } from '@/composables/kitty/useKittyDesktopVoicePhase'
import { useKittyVoiceSelectionBus } from '@/composables/kitty/useKittyVoiceSelectionBus'
import { useHomeworkCanvasRoute } from '@/composables/learningSpace/useHomeworkCanvasRoute'
import { useLearningAiGate } from '@/composables/learningSpace/useLearningAiGate'
import { requestClassroomStop } from '@/composables/mindMap/classroomCommands'
import { createSlideRemoteDesktopPlay } from '@/composables/mindMap/createSlideRemoteDesktopPlay'
import { dragPracticeActive, dragPracticePicking } from '@/composables/mindMap/useDragPractice'
import {
  learningSheetNeedsPresentationConfirm,
  resumeLearningSheetAfterPresentation,
  suspendLearningSheetForPresentation,
} from '@/composables/mindMap/useLearningSheetCustomMode'
import { useMindClassroomLecture } from '@/composables/mindMap/useMindClassroomLecture'
import { useMindMapSlidePresentation } from '@/composables/mindMap/useMindMapSlidePresentation'
import { useMindMapV2Chrome } from '@/composables/mindMap/useMindMapV2Chrome'
import { useSlideRemote } from '@/composables/mindMap/useSlideRemote'
import {
  resetExpertSkeletonSession,
  useExpertSkeletonMap,
} from '@/composables/novakConceptMap/useExpertSkeletonMap'
import {
  setPresentationDiagramEditLocked,
  setPresentationFullscreenRoot,
} from '@/composables/presentation/presentationDiagramEdit'
import { paintInteractEditSpec } from '@/composables/training/trainingInteractCanvas'
import { armInteractRehearsal } from '@/composables/training/trainingInteractRehearsal'
import { useTrainingCanvasGenerate } from '@/composables/training/useTrainingCanvasGenerate'
import { useTrainingCourseCanvas } from '@/composables/training/useTrainingCourseCanvas'
import { IMPORT_SPEC_KEY, SAVE } from '@/config'
import { effectiveCanvasInputMode } from '@/config/canvasInputMode'
import {
  isDiagramTypeComingSoon,
  shouldRejectComingSoonBlankCanvas,
} from '@/config/diagramAvailability'
import { DOC_SUMMARY_LITE_UI } from '@/config/docSummaryLite'
import { PRESENTATION_HIGHLIGHTER_PALETTE_TOOLBAR } from '@/config/presentationHighlighter'
import {
  PRESENTATION_LASER_SIZE_SCALE,
  type PresentationLaserSize,
} from '@/config/presentationLaser'
import {
  PRESENTATION_BOARD_THICKNESS_SCALE,
  type PresentationBoardColorId,
  type PresentationBoardThickness,
  presentationBoardColorStroke,
} from '@/config/presentationPen'
import {
  PRESENTATION_SPOTLIGHT_SIZE_SCALE,
  type PresentationSpotlightSize,
} from '@/config/presentationSpotlight'
import { ANIMATION, FIT_PADDING, PANEL, PANEL_INSET } from '@/config/uiConfig'
import { loadDiagramFontsForSpec } from '@/fonts/diagramSpecFonts'
import { ensureFontsForLanguageCode } from '@/fonts/promptLanguageFonts'
import { intlLocaleForUiCode } from '@/i18n'
import type { LocaleCode } from '@/i18n/locales'
import { InteractivePageStudio, provideCanvasStudio } from '@/interactivePages/canvasStudio'
import {
  type DiagramSession,
  useAuthStore,
  useConceptMapRelationshipStore,
  useDiagramStore,
  useFeatureFlagsStore,
  useLLMResultsStore,
  useMindClassroomStore,
  usePanelsStore,
  useUIStore,
} from '@/stores'
import { useConceptMapFocusReviewStore } from '@/stores/conceptMapFocusReview'
import { useConceptMapRootConceptReviewStore } from '@/stores/conceptMapRootConceptReview'
import { useKittySessionStore } from '@/stores/kittySession'
import {
  homeworkCanvasFlushKey,
  useLearningAssignmentCanvasStore,
} from '@/stores/learningAssignmentCanvas'
import { splitSavedLlmResultsFromSpec } from '@/stores/llmResultsPersist'
import { useOneSentenceStore } from '@/stores/oneSentence'
import { usePresentationPointerStore } from '@/stores/presentationPointer'
import { useSavedDiagramsStore } from '@/stores/savedDiagrams'
import { isTeacherCanvasOnly, isTeacherOffline } from '@/teacher/runtime'
import type { DiagramType } from '@/types'
import type { MindMapPresentationToolId } from '@/types/diagram'
import { MIND_MAP_PRESENTATION_EXPANDABLE_TOOLS } from '@/types/diagram'
import { formatInBeijing } from '@/utils/beijingClock'
import { resolveDiagramTitleForSave } from '@/utils/diagramTitleForSave'
import { isMobileRoutePath } from '@/utils/mobileRouteRedirect'
import {
  clearWorkshopSessionStorage,
  readWorkshopSession,
  shouldRestoreWorkshopSession,
} from '@/utils/workshopSessionStorage'

const route = useRoute()
const router = useRouter()
const diagramStore = useDiagramStore()
provide(DiagramSessionKey, diagramStore as unknown as DiagramSession)
const oneSentenceStore = useOneSentenceStore()
getDiagramOperations()
const relationshipStore = useConceptMapRelationshipStore()
const uiStore = useUIStore()
const canvasInputMode = computed(() =>
  effectiveCanvasInputMode(uiStore.canvasInputMode, isMobileRoutePath(route.path))
)
const authStore = useAuthStore()
const savedDiagramsStore = useSavedDiagramsStore()
const learningAssignmentCanvas = useLearningAssignmentCanvasStore()
useHomeworkCanvasRoute()
const llmResultsStore = useLLMResultsStore()
const panelsStore = usePanelsStore()
const expertSkeleton = useExpertSkeletonMap()

watch(
  () => panelsStore.diagramBrainstormPanel.isOpen,
  (open) => {
    if (open && expertSkeleton.isOpen.value) {
      expertSkeleton.closePanel()
    }
  }
)

onUnmounted(() => {
  resetExpertSkeletonSession()
})
const { promptLanguage, t, currentLanguage } = useLanguage()
const notify = useNotifications()
const { canUsePresentationTools } = useSchoolTierFeatures()
const featureFlagsStore = useFeatureFlagsStore()
const { handleAIGenerate, handleConceptGeneration, isAIGenerating } = useCanvasToolbarApps()
useTrainingCanvasGenerate(handleAIGenerate)
const courseCanvas = useTrainingCourseCanvas()

const snapshotHistory = useSnapshotHistory()

const {
  canvasPageRef,
  canvasZoom,
  handToolActive,
  presentationRailOpen,
  presentationTool,
  presentationHighlighterColor,
  presentationHighlightStrokes,
  timerTotalSeconds,
  timerRemainingSeconds,
  timerRunning,
  timerHudVisible,
  onTimerToggleRun,
  onTimerReset,
  onTimerPresetMinutes,
  onTimerStartPresenting,
  onTimerCloseHud,
  onTimerExit,
  onTimerSetMinutes,
  laserCursorStyle,
  spotlightStyle,
  pointerOverPresentationRail,
  handleHandToolToggle,
  suspendHandToolForPresentation,
  resumeHandToolAfterPresentation,
  handleStartPresentation,
  resetPresentationStateOnLeave,
} = useCanvasPagePresentation()

ensureCanvasVirtualKeyboardUiVersionSync()

const presentationShortcutBus = useEventBus('CanvasPagePresentationShortcuts')
presentationShortcutBus.on('presentation:toggle_virtual_keyboard_requested', () => {
  toggleCanvasVirtualKeyboard()
})

const {
  workshopCode,
  workshopVisibility,
  activeEditors,
  collabLockedNodeIds,
  applyJoinWorkshopFromQuery,
  applyWorkshopCodeFromSession,
  checkAndReconnectWorkshop,
  resetPreviousDiagramTracking,
  participantsWithNames,
  ownerUsername,
  roomIdleSecondsRemaining,
  connectionStatus,
  reconnect,
  isDiagramOwner,
  isCollabGuest,
  isViewer: workshopIsViewer,
  sessionDiagramId,
  sessionDiagramTitle,
} = useCanvasPageWorkshopCollab()

const isViewer = computed(() => workshopIsViewer.value || diagramShareRole.value === 'viewer')

const currentDiagramId = computed(() => savedDiagramsStore.activeDiagramId ?? null)

const collabOverlayRef = ref<InstanceType<typeof CanvasCollabOverlay> | null>(null)

function handleOpenCollab(mode: 'organization' | 'network' | 'stop') {
  if (teacherOffline) return
  if (mode === 'stop') {
    void collabOverlayRef.value?.stopNow()
    return
  }
  collabOverlayRef.value?.openCollab(mode)
}

async function confirmOpeningPresentation(): Promise<boolean> {
  if (!canUsePresentationTools.value) {
    notify.warningKey('auth.schoolTierFeatureUnavailable')
    return false
  }
  const opening = !presentationRailOpen.value
  if (opening && learningSheetNeedsPresentationConfirm()) {
    try {
      await swissGlassConfirm(
        t('canvas.presentation.learningSheetConfirmBody'),
        t('canvas.presentation.learningSheetConfirmTitle'),
        {
          confirmButtonText: t('canvas.presentation.learningSheetConfirmProceed'),
          cancelButtonText: t('common.cancel'),
          type: 'warning',
        }
      )
    } catch {
      return false
    }
  }
  if (opening && mindClassroomLecturing.value) {
    requestClassroomStop()
  }
  return true
}

async function handleStartPresentationWithTier(): Promise<void> {
  if (!(await confirmOpeningPresentation())) return
  handleStartPresentation()
}

async function enterPresentationFullscreen(): Promise<void> {
  const el = canvasPageRef.value
  if (!el?.requestFullscreen) return
  try {
    if (document.fullscreenElement !== el) {
      await el.requestFullscreen()
    }
  } catch {
    /* user denied or unsupported */
  }
}

async function exitPresentationFullscreen(): Promise<void> {
  try {
    if (document.fullscreenElement) {
      await document.exitFullscreen()
    }
  } catch {
    /* ignore */
  }
}

function applyPenThickness(value: PresentationBoardThickness): void {
  penThickness.value = value
  presentationPointerStore.penScale = PRESENTATION_BOARD_THICKNESS_SCALE[value]
}

function applyPenColor(id: PresentationBoardColorId): void {
  penColorId.value = id
  presentationPenColor.value = presentationBoardColorStroke(id)
}

function applyLaserSize(size: PresentationLaserSize): void {
  presentationPointerStore.setScaleForTool('laser', PRESENTATION_LASER_SIZE_SCALE[size])
}

function applySpotlightSize(size: PresentationSpotlightSize): void {
  presentationPointerStore.setScaleForTool('spotlight', PRESENTATION_SPOTLIGHT_SIZE_SCALE[size])
}

function applyHighlighterColor(index: number): void {
  highlighterColorIndex.value = index
  const entry = PRESENTATION_HIGHLIGHTER_PALETTE_TOOLBAR[index]
  if (entry) {
    presentationHighlighterColor.value = entry.stroke
  }
}

function applyHighlighterScale(scale: number): void {
  presentationPointerStore.setScaleForTool('highlighter', scale)
}

function toggleStrokeEraser(): void {
  presentationStrokeEraserActive.value = !presentationStrokeEraserActive.value
}

function handleMindMapPresentationToolSelect(tool: MindMapPresentationToolId): void {
  const current = mindMapPresentationTool.value
  if (tool === current) {
    if (
      (MIND_MAP_PRESENTATION_EXPANDABLE_TOOLS as readonly MindMapPresentationToolId[]).includes(
        tool
      ) ||
      tool === 'hand'
    ) {
      presentationStrokeEraserActive.value = false
      mindMapPresentationTool.value = 'pointer'
      return
    }
  }
  if (tool !== current) {
    presentationStrokeEraserActive.value = false
  }
  mindMapPresentationTool.value = tool
}

function handleMindMapPresentationExit(): void {
  handleStartPresentationWithTier()
}

function handleMindMapTimerExit(): void {
  onTimerExit()
  mindMapPresentationTool.value = useMindMapV2.value ? 'hand' : 'pointer'
  handToolActive.value = false
}

function handleMindMapTimerStartPresenting(): void {
  onTimerStartPresenting()
  mindMapPresentationTool.value = 'pointer'
  handToolActive.value = false
}

function handleMindMapTimerCloseHud(): void {
  onTimerCloseHud()
}

function handlePresentationEscape(event: KeyboardEvent): void {
  if (!showSimplifiedPresentationRail.value) return
  if (supportsNodeCarousel.value && mindMapPresentationTool.value === 'slides') return
  if (event.key !== 'Escape') return
  const active = document.activeElement as HTMLElement
  if (active?.tagName === 'INPUT' || active?.tagName === 'TEXTAREA' || active?.isContentEditable) {
    return
  }
  event.preventDefault()
  handleStartPresentationWithTier()
}

function handleCollabSession(payload: {
  code: string | null
  visibility: 'organization' | 'network' | null
}) {
  eventBus.emit('workshop:code-changed', {
    code: payload.code,
    visibility: payload.visibility,
  })
}

// Singletons must be created during setup (not in onMounted); they use useI18n / onUnmounted.
getPanelCoordinator()
const { startSession: startDiagramBrainstormSession } = getDiagramBrainstorm({
  onError: (err) => notify.error(err),
})
const { activeEntry: relationshipActiveEntry } = storeToRefs(relationshipStore)
const focusReviewStore = useConceptMapFocusReviewStore()
const rootConceptReviewStore = useConceptMapRootConceptReviewStore()

const useMindMapV2 = useMindMapV2Chrome()
const { hidden: classroomRemoteHidden } = useClassroomRemoteVisibility()

eventBus.onWithOwner(
  'mindmap:canvas_mode_changed',
  ({ previousMode, newMode }) => {
    // Always keep session-owned mode in sync; bucket reconcile runs only for mind maps.
    diagramStore.reconcileMindMapCanvasMode(previousMode, newMode)
  },
  'CanvasPage'
)

const fitViewOnInit = computed(() => {
  const type = diagramStore.type
  if (type === 'concept_map') return false
  // V2/V3 mind maps: one-shot fit on enter via useDiagramCanvasFit.handleNodesInitialized;
  // keep false here so node/panel watches do not auto-refit while editing.
  if (useMindMapV2.value) return false
  return true
})

const featureKnowledgeSpaceFlag = computed(() => featureFlagsStore.getFeatureKnowledgeSpace())
const ribbonCaps = computed(() => diagramRibbonCapabilities(diagramStore.type, useMindMapV2.value))
const supportsNodeCarousel = computed(() => ribbonCaps.value.nodeCarousel)
const isMindMapRibbonFamily = computed(() =>
  isCanvasEditorRibbonFamily(diagramStore.type, diagramStore.mindMapCanvasMode)
)
const fileCenterEnabled = computed(() =>
  DOC_SUMMARY_LITE_UI ? useMindMapV2.value : featureKnowledgeSpaceFlag.value && useMindMapV2.value
)
const fileCenterActivePackage = createFileCenterActivePackage(fileCenterEnabled)
provide(FILE_CENTER_ACTIVE_PACKAGE_KEY, fileCenterActivePackage)
const ragBranchExpandEnabled = computed(() => fileCenterEnabled.value && !DOC_SUMMARY_LITE_UI)
useMindMapRagBranchExpand(ragBranchExpandEnabled)

const isMindMapPresentationMode = computed(
  () => isMindMapRibbonFamily.value && presentationRailOpen.value && canUsePresentationTools.value
)

/** All diagram types use the simplified 4-tool presentation rail when open. */
const showSimplifiedPresentationRail = computed(
  () => presentationRailOpen.value && canUsePresentationTools.value
)

const mindMapPresentationTool = ref<MindMapPresentationToolId>('pointer')
const penColorId = ref<PresentationBoardColorId>('red')
const penThickness = ref<PresentationBoardThickness>('medium')
const presentationPenColor = ref(presentationBoardColorStroke('red'))
const highlighterColorIndex = ref(0)
const presentationStrokeEraserActive = ref(false)
const presentationPointerStore = usePresentationPointerStore()
const { laserScale, highlighterScale, spotlightScale } = storeToRefs(presentationPointerStore)

const slidePresentation = useMindMapSlidePresentation({
  active: () => isMindMapPresentationMode.value && mindMapPresentationTool.value === 'slides',
  onExitPresentation: () => {
    void handleMindMapPresentationExit()
  },
})

const slideRemotePlay = createSlideRemoteDesktopPlay({
  isRailOpen: () => presentationRailOpen.value,
  openRail: handleStartPresentation,
  shouldUseSlidesTool: () => supportsNodeCarousel.value,
  setSlidesTool: () => {
    if (mindMapPresentationTool.value === 'slides') {
      void slidePresentation.startSlideShow()
      return
    }
    mindMapPresentationTool.value = 'slides'
  },
})

async function handleStartSlidesWithTier(): Promise<void> {
  if (!supportsNodeCarousel.value) return
  if (presentationRailOpen.value && mindMapPresentationTool.value === 'slides') return
  if (!(await confirmOpeningPresentation())) return
  slideRemotePlay.requestPlay()
}

useSlideRemote({
  slidesActive: () => isMindMapPresentationMode.value && mindMapPresentationTool.value === 'slides',
  slidePresentation,
  diagramId: () => currentDiagramId.value,
  title: () => slidePresentation.currentSlide.value?.title ?? '',
  openDiagram: async (diagramId) => {
    if (currentDiagramId.value === diagramId) return
    await router.push({ path: '/canvas', query: { diagramId } }).catch(() => undefined)
  },
  enterSlides: () => slideRemotePlay.requestPlay(),
  exitPresentation: () => {
    if (presentationRailOpen.value) {
      void handleMindMapPresentationExit()
    }
  },
})

const mindClassroomStore = useMindClassroomStore()
const {
  isLecturing: mindClassroomLecturing,
  isSlideDeckMode: mindClassroomSlideDeck,
  isCanvasTourMode: mindClassroomCanvasTour,
} = storeToRefs(mindClassroomStore)
useMindClassroomLecture({ bootstrap: true })

const mindMapTourFocusNodeId = computed(
  () => mindClassroomStore.focusNodeId ?? slidePresentation.slideFocusNodeId.value
)
const mindMapTourDimFocusNodeIds = computed(
  () => mindClassroomStore.dimFocusNodeIds ?? slidePresentation.slideDimFocusNodeIds.value
)

const presentationPointerEditMode = computed(
  () => showSimplifiedPresentationRail.value && mindMapPresentationTool.value === 'pointer'
)

const presentationHandPanMode = computed(
  () => showSimplifiedPresentationRail.value && mindMapPresentationTool.value === 'hand'
)

watch(
  [
    showSimplifiedPresentationRail,
    mindMapPresentationTool,
    presentationRailOpen,
    mindClassroomLecturing,
  ],
  () => {
    setPresentationDiagramEditLocked(
      mindClassroomLecturing.value ||
        (showSimplifiedPresentationRail.value && mindMapPresentationTool.value !== 'pointer')
    )
  },
  { immediate: true }
)

watch(
  canvasPageRef,
  (el) => {
    setPresentationFullscreenRoot(el)
  },
  { immediate: true }
)

const showMindMapSlideOverlay = computed(
  () =>
    isMindMapPresentationMode.value &&
    mindMapPresentationTool.value === 'slides' &&
    slidePresentation.slideCount.value > 0
)

const showMindMapPresentationSideToolbar = computed(
  () =>
    showSimplifiedPresentationRail.value &&
    mindMapPresentationTool.value !== 'timer' &&
    mindMapPresentationTool.value !== 'slides'
)

const showBottomBar = computed(
  () => !isMindMapPresentationMode.value && !mindClassroomLecturing.value
)

const showConceptMapRibbonPickers = computed(() => {
  if (!isMindMapRibbonFamily.value || diagramStore.type !== 'concept_map') return false
  return Boolean(
    relationshipActiveEntry.value ||
    rootConceptReviewStore.showPicker ||
    focusReviewStore.showPicker
  )
})

const { showCanvasAiFeatures } = useLearningAiGate()
const teachingStudio = provideCanvasStudio()
const teacherOffline = isTeacherOffline()
const teacherCanvasOnly = isTeacherCanvasOnly()

function sideToolAllowed(tool: string | null): boolean {
  if (!tool) return false
  if (tool === 'learning_sheet' && !learningAssignmentCanvas.showLearningSheet) return false
  if (useMindMapV2.value) return true
  if (tool === 'outline') return ribbonCaps.value.outline
  if (tool === 'learning_sheet') return ribbonCaps.value.learningSheetPanel
  if (tool === 'waterfall') return ribbonCaps.value.waterfall
  if (tool === 'one_sentence') return ribbonCaps.value.oneSentence
  return false
}

const showMindMapSidePanel = computed(
  () =>
    isMindMapRibbonFamily.value &&
    sideToolAllowed(activeTool.value) &&
    !presentationRailOpen.value &&
    !mindClassroomSlideDeck.value &&
    Boolean(diagramStore.data) &&
    !isViewer.value
)

/** Settings dialog. Independent of the side panel, which also requires an open tool. */
const showMindClassroomDialog = computed(
  () =>
    ribbonCaps.value.mindClassroom &&
    !presentationRailOpen.value &&
    !mindClassroomSlideDeck.value &&
    !mindClassroomLecturing.value &&
    Boolean(diagramStore.data) &&
    !isViewer.value
)

const dragPracticeSplitOpen = computed(() => dragPracticeActive.value || dragPracticePicking.value)

const showLearningSheetExportNudge = computed(
  () =>
    learningAssignmentCanvas.showLearningSheet &&
    isMindMapRibbonFamily.value &&
    !isMindMapPresentationMode.value &&
    !mindClassroomSlideDeck.value &&
    !isViewer.value
)

const showCanvasChrome = computed(
  () => !isMindMapPresentationMode.value && !mindClassroomSlideDeck.value
)

const { activeTool, closeActiveTool } = useMindMapSideToolbarState()
watchHomeworkLearningSheet()

watch(
  () => diagramStore.type,
  () => {
    if (activeTool.value && !sideToolAllowed(activeTool.value)) {
      closeActiveTool()
    }
  }
)

watch(
  () => ribbonCaps.value.waterfall && panelsStore.aiBrainstormPanel.isOpen,
  (shouldShowWaterfallPanel) => {
    if (shouldShowWaterfallPanel && activeTool.value !== 'waterfall') {
      activeTool.value = 'waterfall'
    }
  }
)

bindMindMapExternalPanelClose(() => panelsStore.aiBrainstormPanel.isOpen, closeActiveTool)

watch(
  () => diagramStore.type,
  () => {
    closeActiveTool()
    if (panelsStore.diagramBrainstormPanel.isOpen) {
      panelsStore.closeDiagramBrainstorm()
    }
  }
)

/** MindMate `right` offset: shift left when presentation rail is open so it does not cover the rail. */
const mindMatePanelRight = computed(() => {
  const base = PANEL.MINDMATE_RIGHT_OFFSET_PX
  if (presentationRailOpen.value && presentationTool.value !== 'timer') {
    return `${base + FIT_PADDING.PRESENTATION_SIDE_TOOLBAR_RIGHT_PX}px`
  }
  return `${base}px`
})

useCanvasSelectionReset()

const { showKittyDesktopIndicator } = useCanvasKittyDesktopPairing({
  currentDiagramId,
  hasDiagramContent: computed(() => diagramStore.data != null),
  authIsAuthenticated: computed(() => authStore.isAuthenticated),
  isViewer: computed(() => isViewer.value),
  kittyFeatureEnabled: computed(() => featureFlagsStore.getFeatureKittyAgent()),
  onLibraryScopeSwitchedCleanup: (oldScope: string) => {
    const trimmed = oldScope.trim()
    if (!trimmed) {
      return
    }
    // Skip Redis cleanup when the owner is already moving to this same scope
    // (lib ↔ ephemeral flicker). Owner serializes stop→start; cleanup of the
    // prior id is still posted when the id actually changes.
    const nextScope = currentDiagramId.value?.trim() || oneSentenceStore.diagramScope?.trim() || ''
    if (trimmed === nextScope) {
      return
    }
    if (authStore.isAuthenticated && featureFlagsStore.getFeatureKittyAgent()) {
      fetch(`/api/kitty/cleanup/${encodeURIComponent(trimmed)}`, {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
      }).catch(() => {})
    }
  },
})

const showKittyOnCanvas = computed(
  () => showKittyDesktopIndicator.value && showCanvasAiFeatures.value
)

/** Library id when saved; else shared ephemeral / mobile open_canvas session scope. */
const kittyOwnerScope = computed(() => {
  const lib = currentDiagramId.value?.trim()
  if (lib) {
    return lib
  }
  const ephemeral = oneSentenceStore.diagramScope?.trim()
  return ephemeral && ephemeral.length > 0 ? ephemeral : null
})

const { phase: kittyVoicePhase } = useKittyDesktopVoicePhase({
  enabled: showKittyOnCanvas,
  scopeId: kittyOwnerScope,
})

useKittyDesktopLlmModelPublish({
  enabled: showKittyOnCanvas,
  scopeId: kittyOwnerScope,
})

useKittyDesktopSelectionPublish({
  enabled: showKittyOnCanvas,
  scopeId: kittyOwnerScope,
})

useKittyDesktopLiveSpecPublish({
  enabled: showKittyOnCanvas,
  scopeId: kittyOwnerScope,
})

const kittyRemoteSyncEnabled = computed(
  () =>
    featureFlagsStore.getFeatureKittyAgent() &&
    authStore.isAuthenticated &&
    !isViewer.value &&
    !isCollabGuest.value &&
    showCanvasAiFeatures.value &&
    kittyOwnerScope.value != null &&
    kittyOwnerScope.value !== ''
)

const kittyCanvasOwner = useKittyCanvasOwnerAgent({
  libraryDiagramId: kittyOwnerScope,
  enabled: kittyRemoteSyncEnabled,
})
provide(KITTY_CANVAS_OWNER_KEY, kittyCanvasOwner)

useKittyDesktopRemoteSync({
  libraryDiagramId: kittyOwnerScope,
  syncEnabled: kittyRemoteSyncEnabled,
  collabSessionActive: computed(() => diagramStore.collabSessionActive),
  hubPersist: {
    buildContext: () =>
      buildKittyDiagramContext(diagramStore, 'one_sentence', {
        oneSentencePhase: oneSentenceStore.phase,
      }),
    updateContext: (ctx) => kittyCanvasOwner.kitty.updateContext(ctx),
  },
})

useKittyDesktopCanvasWakeStream({
  enabled: kittyRemoteSyncEnabled,
})

useCanvasMouseButtonGuard()

useCanvasPageMountedHandlers({
  snapshotHistory,
  startDiagramBrainstormSession,
  isDiagramOwner,
})

useKittyVoiceSelectionBus('CanvasPage')
registerKittyDiagramMutationBus()

eventBus.onWithOwner(
  'diagram:auto_complete_requested',
  (data?: { source?: string; topic?: string; diagramType?: string; isLearningSheet?: boolean }) => {
    if (!authStore.isAuthenticated) {
      notify.warningKey('notification.signInToUse')
      return
    }
    if (
      isCollabGuestAiBlocked(diagramStore.collabSessionActive, diagramStore.collabIsDiagramOwner)
    ) {
      notify.warningKey('canvas.toolbar.collabAiBlocked')
      return
    }
    if (isAIGenerating.value) return
    if (diagramStore.type === 'concept_map') {
      handleConceptGeneration()
      return
    }
    const topicOverride =
      typeof data?.topic === 'string' && data.topic.trim() !== '' ? data.topic.trim() : undefined
    void handleAIGenerate({
      topicOverride,
      isLearningSheet: data?.isLearningSheet === true,
    }).then(() => {
      eventBus.emit('kitty:auto_complete_observe', {
        status: 'finished',
        action: 'auto_complete',
      })
    })
  },
  'CanvasPage'
)

eventBus.onWithOwner(
  'diagram:auto_complete_branch_requested',
  (data: { nodeId?: string; nodeLabel?: string }) => {
    if (!authStore.isAuthenticated) {
      notify.warningKey('notification.signInToUse')
      return
    }
    if (
      isCollabGuestAiBlocked(diagramStore.collabSessionActive, diagramStore.collabIsDiagramOwner)
    ) {
      notify.warningKey('canvas.toolbar.collabAiBlocked')
      return
    }
    void handleKittyAutoCompleteBranchRequest(data, {
      ensureConnected: () => kittyCanvasOwner.ensureConnected(),
      hubPersist: () => ({
        buildContext: () =>
          buildKittyDiagramContext(diagramStore, 'one_sentence', {
            oneSentencePhase: oneSentenceStore.phase,
          }),
        updateContext: (ctx, opts) => kittyCanvasOwner.kitty.updateContext(ctx, opts),
        hubScopeRevision: useKittySessionStore().hubScopeRevision,
        scope: kittyOwnerScope.value,
      }),
    })
  },
  'CanvasPage'
)

eventBus.onWithOwner(
  'kitty:add_node_with_recommendations_requested',
  (data: { text?: string }) => {
    void handleKittyAddNodeWithRecommendationsRequest({
      text: data.text,
      diagramStore,
      translate: t,
      notifyWarning: (message: string) => notify.warning(message),
    })
  },
  'CanvasPage'
)

function handleNodeDoubleClick(_node: { id?: string; type?: string }): void {
  // Double-click only enters edit mode.
}

// Auto-save: event-driven, config-based (useDiagramAutoSave)
// Collab guests must not auto-save: their edits belong to the host's session diagram,
// saving a copy would change activeDiagramId, mutate the URL, and trigger
// loadDiagramFromLibrary which overwrites the live collab view.
// The host's autosave is also suppressed while a workshop is live: the server
// rejects REST PUT with 409 during an active session; changes are persisted
// through the WebSocket collab pipeline instead.
const isCollabActive = computed(() => diagramStore.collabSessionActive)
const diagramAutoSave = useDiagramAutoSave({
  isCollabGuest,
  isCollabActive,
  getTargetDiagramId: () =>
    resolveCanvasPersistTargetId({
      activeId: savedDiagramsStore.activeDiagramId,
      homeworkActive: learningAssignmentCanvas.isActive,
      homeworkHydrated: learningAssignmentCanvas.draftHydrated,
      homeworkSubmitted: learningAssignmentCanvas.isSubmitted,
      homeworkDiagramId: learningAssignmentCanvas.assignment?.submission?.diagram_id ?? null,
    }),
  onSaved: ({ diagramId }) => {
    if (!diagramId || !learningAssignmentCanvas.isActive) return
    void learningAssignmentCanvas.bindDraftDiagram(diagramId).catch((err: unknown) => {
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

eventBus.onWithOwner(
  'toolbar:zhihui_diagram_requested',
  () => {
    mindClassroomStore.setPresentation('slide_deck')
    mindClassroomStore.openModal()
  },
  'CanvasPage'
)

// Tick counter for relative time reactivity (increments every RELATIVE_TIME_TICK_MS)
const relativeTimeTick = ref(0)
let relativeTimeTimer: ReturnType<typeof setInterval> | null = null

onMounted(() => {
  relativeTimeTimer = setInterval(() => {
    relativeTimeTick.value++
  }, SAVE.RELATIVE_TIME_TICK_MS)
})
onUnmounted(() => {
  if (relativeTimeTimer) {
    clearInterval(relativeTimeTimer)
    relativeTimeTimer = null
  }
})

function formatRelativeTime(date: Date): string {
  // Force reactivity via tick counter
  void relativeTimeTick.value
  const diffMs = Date.now() - date.getTime()
  const diffSec = Math.floor(diffMs / 1000)
  if (diffSec < 10) return t('editor.savedJustNow')
  if (diffSec < 60) return t('editor.savedSecondsAgo', { n: diffSec })
  const diffMin = Math.floor(diffSec / 60)
  if (diffMin < 60) return t('editor.savedMinutesAgo', { n: diffMin })
  const timeStr = formatInBeijing(date, intlLocaleForUiCode(currentLanguage.value as LocaleCode), {
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  })
  return t('editor.autoSavedAt').replace('{time}', timeStr)
}

// Auto-save status text next to file name
const autoSavedStatusText = computed(() => {
  if (!authStore.isAuthenticated) return null
  if (savedDiagramsStore.isSlotsFullyUsed && !savedDiagramsStore.activeDiagramId) {
    return t('editor.slotsFull')
  }
  if (diagramAutoSave.isSaving.value) return t('editor.saving')
  const at = diagramAutoSave.lastSavedAt.value
  if (!at) {
    if (diagramAutoSave.isDirty.value) return t('editor.unsavedChanges')
    return null
  }
  if (diagramAutoSave.isDirty.value) return t('editor.unsavedChanges')
  return formatRelativeTime(at)
})

// When slots full + new diagram, clicking status should open slot management modal
const isSlotsFullAndNewDiagram = computed(
  () =>
    authStore.isAuthenticated &&
    savedDiagramsStore.isSlotsFullyUsed &&
    !savedDiagramsStore.activeDiagramId
)

// Get diagram type from UI store (set before navigation)
const chartType = computed(() => uiStore.selectedChartType)

const diagramType = computed<DiagramType | null>(() => {
  if (!chartType.value) return null
  return diagramTypeMap[chartType.value] || null
})

const {
  loadDiagramFromLibrary,
  handleSnapshotRecall,
  handleRestoreCurrentVersion,
  handleSnapshotDelete,
  handleSnapshotRename,
} = useCanvasPageLibrarySnapshots({ diagramAutoSave, snapshotHistory, isDiagramOwner })

function normalizedRouteDiagramId(): string | undefined {
  const raw = route.query.diagramId ?? route.query.diagram_id
  if (typeof raw === 'string') {
    return raw
  }
  if (Array.isArray(raw) && raw[0]) {
    return raw[0]
  }
  return undefined
}

/** Keep snapshot badges aligned with saved diagram id and URL (import/collab paths). */
watch(
  () => [savedDiagramsStore.activeDiagramId, normalizedRouteDiagramId()] as const,
  async ([activeId, routeId]) => {
    if (!activeId) {
      if (!routeId) {
        snapshotHistory.clearSnapshots()
      }
      return
    }
    if (routeId && routeId !== activeId) {
      snapshotHistory.clearSnapshots()
      return
    }
    await snapshotHistory.loadSnapshots(activeId)
  },
  { flush: 'post' }
)

registerCanvasPageDiagramEventBus({ canvasZoom })

registerCanvasPageResetHandler({
  snapshotHistory,
  diagramAutoSave,
  resetPresentationStateOnLeave,
  exitPresentationFullscreen,
  presentationRailOpen,
  mindMapPresentationTool,
  slidePresentation,
  canvasZoom,
  fileCenterActivePackage,
})

registerCanvasPageNewDiagramHandler({
  route,
  router,
  diagramAutoSave,
  clearSnapshots: () => snapshotHistory.clearSnapshots(),
  afterBlankLoad: (type) => {
    paintInteractEditSpec((spec, diagramType) => diagramStore.loadFromSpec(spec, diagramType), type)
    afterNewCanvasTypeBlank(type)
    courseCanvas.paint()
  },
  notifySaveFailed: () => notify.warningKey('canvas.library.saveBeforeSwitchFailed'),
  notifyComingSoon: () => notify.warningKey('landing.diagramGrid.comingSoon'),
})

/** MindMate panel and presentation rail cannot both be active: opening one closes the other. */
watch(
  () => panelsStore.mindmatePanel.isOpen,
  (open) => {
    if (open && presentationRailOpen.value) {
      presentationRailOpen.value = false
      handToolActive.value = false
    }
  },
  { flush: 'sync' }
)

watch(
  () => presentationRailOpen.value,
  (open) => {
    if (open && panelsStore.mindmatePanel.isOpen) {
      panelsStore.closeMindmate()
    }
    if (open) {
      suspendHandToolForPresentation()
      suspendLearningSheetForPresentation()
    } else {
      resumeHandToolAfterPresentation()
      resumeLearningSheetAfterPresentation()
    }
    if (open && useMindMapV2.value) {
      closeActiveTool()
      mindMapPresentationTool.value = 'pointer'
      void enterPresentationFullscreen().finally(() => {
        void nextTick(() => {
          setTimeout(() => {
            if (slideRemotePlay.consumePending()) {
              return
            }
            eventBus.emit('view:fit_to_canvas_requested', { animate: true, userInitiated: true })
          }, ANIMATION.FIT_VIEWPORT_DELAY)
        })
      })
    } else if (open) {
      mindMapPresentationTool.value = 'laser'
      presentationTool.value = 'laser'
      void nextTick(() => {
        setTimeout(() => {
          if (slideRemotePlay.consumePending()) {
            return
          }
          eventBus.emit('view:fit_to_canvas_requested', { animate: true, userInitiated: true })
        }, ANIMATION.FIT_VIEWPORT_DELAY)
      })
    } else {
      slideRemotePlay.clearPending()
      mindMapPresentationTool.value = 'pointer'
      slidePresentation.reset()
      if (useMindMapV2.value) {
        void exitPresentationFullscreen()
      }
    }
  },
  { flush: 'sync' }
)

watch(mindMapPresentationTool, (tool) => {
  if (!showSimplifiedPresentationRail.value) return
  if (tool === 'slides' && !supportsNodeCarousel.value) {
    mindMapPresentationTool.value = 'laser'
    return
  }
  if (tool === 'pen') {
    presentationTool.value = 'pen'
    handToolActive.value = false
    slidePresentation.stopSlideShow()
    return
  }
  if (tool === 'highlighter') {
    presentationTool.value = 'highlighter'
    handToolActive.value = false
    slidePresentation.stopSlideShow()
    return
  }
  if (tool === 'timer') {
    presentationTool.value = 'timer'
    handToolActive.value = false
    slidePresentation.stopSlideShow()
    return
  }
  if (tool === 'laser') {
    presentationTool.value = 'laser'
    handToolActive.value = false
    slidePresentation.stopSlideShow()
    return
  }
  if (tool === 'hand') {
    presentationTool.value = 'laser'
    handToolActive.value = false
    slidePresentation.stopSlideShow()
    return
  }
  if (tool === 'pointer') {
    presentationTool.value = 'laser'
    handToolActive.value = false
    slidePresentation.stopSlideShow()
    return
  }
  if (tool === 'slides') {
    presentationTool.value = 'laser'
    handToolActive.value = false
    slidePresentation.startSlideShow()
    return
  }
  if (tool === 'spotlight') {
    presentationTool.value = 'spotlight'
    handToolActive.value = false
    slidePresentation.stopSlideShow()
  }
})

watch(showSimplifiedPresentationRail, (active) => {
  if (active) {
    window.addEventListener('keydown', handlePresentationEscape, true)
  } else {
    window.removeEventListener('keydown', handlePresentationEscape, true)
  }
})

watch(canUsePresentationTools, (allowed) => {
  if (!allowed) {
    resetPresentationStateOnLeave()
  }
})

const { handleSaveKey } = useCanvasPageEditorShortcuts({
  workshopCode,
  activeEditors,
  relationshipActiveEntry,
  diagramAutoSave,
  isCollabGuest,
})

registerMindMapRibbonPageBridge({
  handleSaveKey,
  handleSnapshotRecall,
  handleSnapshotDelete,
  handleSnapshotRename,
  handleRestoreCurrentVersion,
  handleStartPresentationWithTier,
  handleStartSlidesWithTier,
  handlePresentationNext: () => {
    slidePresentation.nextSlide()
  },
  handlePresentationPrev: () => {
    slidePresentation.prevSlide()
  },
  handlePresentationExit: handleMindMapPresentationExit,
  handleOpenCollab,
  handleHandToolToggle,
  handToolActive,
})

// LLM generation completed + cancel on start: handled by useDiagramAutoSave

// Watch for diagram type changes in store
watch(
  () => uiStore.selectedChartType,
  () => {
    if (!diagramType.value) {
      // If no type specified, user should go back and select one
      // The canvas will show empty state
      return
    }
    // Sync chrome type only. Blank loads are owned by route bootstrap
    // / switchCanvasDiagramType / useCanvasReset — never load here (double paint).
    diagramStore.setDiagramType(diagramType.value)
  },
  { immediate: true }
)

function afterNewCanvasTypeBlank(typeFromUrl: DiagramType): void {
  applyCanvasKittySeedFromRoute(typeFromUrl, route.query, diagramStore)
  if (!canvasKittySeedQueryKeysPresent(route.query)) return
  const restQuery = { ...route.query }
  delete restQuery.kitty_topic
  delete restQuery.kitty_left
  delete restQuery.kitty_right
  delete restQuery.kitty_scope
  void router.replace({ path: route.path, query: restQuery })
}

armInteractRehearsal(route.query)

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
    afterNewCanvasTypeBlank(type)
    courseCanvas.paint()
  },
})

// Watch for diagram ID changes (sidebar switch) - load new diagram and clear AI brainstorm
watch(
  () => {
    const q = route.query
    const id = q.diagramId ?? q.diagram_id
    return typeof id === 'string' ? id : Array.isArray(id) ? id[0] : undefined
  },
  async (newId, oldId) => {
    if (newId && typeof newId === 'string' && newId !== oldId) {
      // First autosave / AutoComplete only syncs ?diagramId= onto the live canvas.
      // Reloading renumbers mind-map ids (orphans Enter selection) and restacks Y.
      if (shouldSkipLibraryReloadForActiveDiagram(newId, savedDiagramsStore.activeDiagramId)) {
        return
      }
      const loaded = await loadDiagramFromLibrary(newId)
      if (loaded) {
        if (learningAssignmentCanvas.isActive) {
          learningAssignmentCanvas.markDraftHydrated()
          void learningAssignmentCanvas.bindDraftDiagram(newId, { force: true })
        }
        void checkAndReconnectWorkshop(newId)
        return
      }
      if (shouldRestoreCanvasQueryAfterFailedLibrarySwitch(normalizedRouteDiagramId(), newId)) {
        await router.replace({
          path: route.path,
          query: canvasQueryAfterFailedLibrarySwitch(route.query, oldId),
        })
      }
    } else if (!newId && oldId) {
      // Route dropped the diagramId — clear stale snapshot badges
      snapshotHistory.clearSnapshots()
    }
  }
)

onMounted(async () => {
  await ensureFontsForLanguageCode(uiStore.promptLanguage)

  const openingDiagramIdRaw = route.query.diagramId ?? route.query.diagram_id
  const openingDiagramId =
    typeof openingDiagramIdRaw === 'string'
      ? openingDiagramIdRaw
      : Array.isArray(openingDiagramIdRaw)
        ? openingDiagramIdRaw[0]
        : undefined
  // Opening a saved diagram only needs that spec. Slot count can arrive later.
  if (openingDiagramId && !route.query.join_workshop) {
    void savedDiagramsStore.fetchDiagrams()
  } else {
    await savedDiagramsStore.fetchDiagrams()
  }

  // Priority 1: Guest joining a collab session via join_workshop query param.
  // The diagram spec arrives from the server via the WebSocket snapshot message —
  // do not attempt a library load (the diagram belongs to the host, not the guest).
  if (route.query.join_workshop) {
    applyJoinWorkshopFromQuery()
    return
  }

  // Priority 1.5: Restore after refresh of the same collab diagram only.
  // Gallery → new mind map must not re-attach the previous room.
  {
    const saved = readWorkshopSession()
    if (saved && shouldRestoreWorkshopSession(route.query as Record<string, unknown>)) {
      applyWorkshopCodeFromSession(saved.code, saved.diagramId)
      return
    } else if (saved) {
      clearWorkshopSessionStorage()
    }
  }

  // Priority 2: Load a saved diagram by ID from the library.
  const diagramId = openingDiagramId
  if (diagramId) {
    const homeworkId = learningAssignmentCanvas.parseRouteAssignmentId(route.query.assignmentId)
    if (homeworkId != null) {
      await learningAssignmentCanvas.activate(homeworkId)
    }
    const loaded = await loadDiagramFromLibrary(String(diagramId))
    if (loaded) {
      if (learningAssignmentCanvas.isActive) {
        learningAssignmentCanvas.markDraftHydrated()
        await learningAssignmentCanvas.bindDraftDiagram(String(diagramId), { force: true })
      }
      void checkAndReconnectWorkshop(String(diagramId))
    }
    return
  }

  // Priority 1b: Load imported diagram from `.mg` / `.cmap` (landing page Import button)
  const importFlag = route.query.import
  if (importFlag === '1') {
    const importJson = sessionStorage.getItem(IMPORT_SPEC_KEY)
    if (importJson) {
      try {
        const spec = JSON.parse(importJson) as Record<string, unknown>
        sessionStorage.removeItem(IMPORT_SPEC_KEY)
        const diagramType = (spec.type as DiagramType) || null
        if (!diagramType || !VALID_DIAGRAM_TYPES.includes(diagramType)) {
          notify.errorKey('notification.importUnsupportedType')
        } else {
          const { specForLoad, saved: llmResults } = splitSavedLlmResultsFromSpec(spec)
          if (diagramSpecLikelyNeedsMarkdownPipeline(specForLoad)) {
            await loadDiagramMarkdownPipeline({ bumpLayout: false })
          }
          await loadDiagramFontsForSpec(specForLoad)
          const loaded = diagramStore.loadFromSpec(specForLoad, diagramType)
          if (loaded) {
            if (llmResults) {
              llmResultsStore.restoreFromSaved(llmResults, diagramType, specForLoad)
            } else {
              llmResultsStore.clearCache()
            }
            const chineseName = diagramTypeToChineseMap[diagramType]
            if (chineseName) {
              uiStore.setSelectedChartType(chineseName)
            }
            router.replace({ path: '/canvas' })

            // Save imported diagram to user's library
            const importTitle = resolveDiagramTitleForSave(
              diagramStore.effectiveTitle,
              diagramType,
              currentLanguage.value
            )
            diagramStore.initTitle(importTitle)
            const getDiagramSpecForPersist = useDiagramSpecForPersist()
            const specToSave = getDiagramSpecForPersist()
            if (specToSave && authStore.isAuthenticated) {
              const saveResult = await savedDiagramsStore.manualSaveDiagram(
                importTitle,
                diagramType,
                specToSave,
                promptLanguage.value,
                null
              )
              if (saveResult.success) {
                notify.successKey('notification.importSuccess')
              } else if (saveResult.needsSlotClear) {
                eventBus.emit('canvas:show_slot_full_modal', {})
              } else if (!saveResult.success) {
                notify.warning(saveResult.error || t('notification.importSavePartial'))
              }
            }
            return
          }
          notify.errorKey('notification.importLoadFailed')
        }
      } catch (error) {
        console.error('Import load failed:', error)
        notify.errorKey('notification.importInvalidData')
      }
    } else {
      notify.errorKey('canvas.import.invalidFile')
      const restQuery = { ...route.query }
      delete restQuery.import
      await router.replace({ path: route.path, query: restQuery })
    }
  }

  // Priority 2: blank typed canvas (?type= without diagramId).
  const typeFromUrl = resolveDiagramTypeFromQuery(route.query)
  if (typeFromUrl && isNewCanvasTypeQuery(route.query)) {
    if (shouldRejectComingSoonBlankCanvas(route.query, diagramStore.type)) {
      await redirectComingSoonBlankCanvas({
        router,
        routePath: route.path,
        notifyWarningKey: (key) => notify.warningKey(key),
      })
      return
    }
    loadBlankCanvasForType({
      diagramType: typeFromUrl,
      setDiagramType: (type) => diagramStore.setDiagramType(type),
      clearActiveDiagram: () => savedDiagramsStore.clearActiveDiagram(),
      loadDefaultTemplate: (type) => diagramStore.loadDefaultTemplate(type),
      setSelectedChartType: (name) => uiStore.setSelectedChartType(name),
      hasDiagramData: Boolean(diagramStore.data),
    })
    paintInteractEditSpec(
      (spec, diagramType) => diagramStore.loadFromSpec(spec, diagramType),
      typeFromUrl
    )
    afterNewCanvasTypeBlank(typeFromUrl)
    courseCanvas.paint()
    return
  }

  // Priority 3: UI store only (no ?type=). Keeps landing-generated Pinia specs
  // when data.type matches; blanks empty / wrong-type leftovers.
  if (diagramType.value && isDiagramTypeComingSoon(diagramType.value)) {
    await redirectComingSoonBlankCanvas({
      router,
      routePath: route.path,
      notifyWarningKey: (key) => notify.warningKey(key),
    })
    return
  }
  if (diagramType.value) {
    diagramStore.setDiagramType(diagramType.value)
    if (!savedDiagramsStore.activeDiagramId) {
      savedDiagramsStore.clearActiveDiagram()
    }
    if (
      shouldPriority3LoadDefaultTemplate({
        hasActiveDiagramId: Boolean(savedDiagramsStore.activeDiagramId),
        hasDiagramData: Boolean(diagramStore.data),
        selectedDiagramType: diagramType.value,
        dataDiagramType: getDiagramDataType(diagramStore.data),
      })
    ) {
      diagramStore.loadDefaultTemplate(diagramType.value)
    }
  }
  // If no type specified, canvas shows empty state
  // User should navigate back and select a diagram type
})

onUnmounted(() => {
  // Capture spec + library id sync, then stop watches before Pinia reset.
  // clearActiveDiagram waits for the network persist so UPDATE cannot become CREATE.
  const homeworkAssignmentId = learningAssignmentCanvas.assignmentId
  const flushPromise = diagramAutoSave.flushOnLeave()
  diagramAutoSave.teardown()
  eventBus.removeAllListenersForOwner('CanvasPage')

  // Shared Pinia / module clears (LLM, panels, translate, relationship, Kitty
  // session UI, node indicators, side toolbar, VK, learning sheet, reviews…).
  clearCanvasEphemeralSession()

  // Clean up state when leaving canvas - matches old JS behavior
  clearBlankCanvasLoadDedupe()
  diagramStore.reset()
  // One-sentence / Kitty chat is scoped per diagram; clear Pinia so a new canvas
  // does not show the previous diagram's conversation.
  oneSentenceStore.onCanvasReset()
  // Leave canvas: keep server package + COS so the diagram can resume later.
  fileCenterActivePackage.clearLocalSession()
  snapshotHistory.clearSnapshots()
  uiStore.setSelectedChartType('选择具体图示')
  uiStore.setFreeInputValue('')
  resetPresentationStateOnLeave()
  setPresentationDiagramEditLocked(false)
  setPresentationFullscreenRoot(null)
  void exitPresentationFullscreen()
  resetPreviousDiagramTracking()

  void flushPromise
    .finally(() => {
      void leaveDiagramShareSession()
    })
    .then(async (result) => {
      if (!homeworkAssignmentId || !result.saved) return
      const savedId = result.diagramId || savedDiagramsStore.activeDiagramId
      if (!savedId) return
      await learningAssignmentCanvas.bindDraftForAssignment(homeworkAssignmentId, savedId)
    })
    .finally(() => {
      learningAssignmentCanvas.clear()
      savedDiagramsStore.clearActiveDiagram()
    })
})
</script>

<template>
  <div
    ref="canvasPageRef"
    class="canvas-page flex h-full min-h-0 w-full flex-1 flex-col bg-gray-50 relative"
    :class="{
      'canvas-page--mm-ribbon': isMindMapRibbonFamily,
      'canvas-page--drag-practice': dragPracticeSplitOpen && !mindClassroomSlideDeck,
      'presentation-active': canUsePresentationTools && presentationRailOpen,
      'mind-map-presentation-active': isMindMapPresentationMode,
      'presentation-pointer-mode':
        showSimplifiedPresentationRail && mindMapPresentationTool === 'pointer',
      'presentation-hand-mode':
        showSimplifiedPresentationRail && mindMapPresentationTool === 'hand',
      'presentation-slides-mode':
        showSimplifiedPresentationRail && mindMapPresentationTool === 'slides',
      'presentation-highlighter-mode':
        showSimplifiedPresentationRail && mindMapPresentationTool === 'highlighter',
      'presentation-pen-mode':
        canUsePresentationTools && presentationRailOpen && mindMapPresentationTool === 'pen',
      'presentation-eraser-mode':
        canUsePresentationTools &&
        presentationRailOpen &&
        presentationStrokeEraserActive &&
        (mindMapPresentationTool === 'pen' || mindMapPresentationTool === 'highlighter'),
      'presentation-timer-mode':
        showSimplifiedPresentationRail && mindMapPresentationTool === 'timer',
      'presentation-spotlight-rail-hover':
        isMindMapPresentationMode &&
        mindMapPresentationTool === 'spotlight' &&
        pointerOverPresentationRail,
    }"
  >
    <DiagramShareReadonlyBar
      v-if="diagramShareRole === 'viewer'"
      :editor-name="diagramShareEditorName"
    />
    <!-- Laser pointer cursor (presentation mode, laser tool) -->
    <Transition name="laser-fade">
      <div
        v-if="
          canUsePresentationTools && presentationRailOpen && mindMapPresentationTool === 'laser'
        "
        class="laser-cursor"
        :style="laserCursorStyle"
        aria-hidden="true"
      />
    </Transition>

    <!-- Spotlight overlay (new canvas presentation rail) -->
    <Transition name="spotlight-fade">
      <div
        v-if="isMindMapPresentationMode && mindMapPresentationTool === 'spotlight'"
        class="spotlight-overlay"
        :class="{ 'is-suspended': pointerOverPresentationRail }"
        :style="spotlightStyle"
        aria-hidden="true"
      />
    </Transition>

    <!-- Presentation timer (new canvas presentation rail) -->
    <PresentationTimerOverlay
      v-if="isMindMapPresentationMode && mindMapPresentationTool === 'timer'"
      :remaining-seconds="timerRemainingSeconds"
      :total-seconds="timerTotalSeconds"
      :running="timerRunning"
      @toggle-run="onTimerToggleRun"
      @reset="onTimerReset"
      @preset-minutes="onTimerPresetMinutes"
      @set-minutes="onTimerSetMinutes"
      @exit="handleMindMapTimerExit"
    />

    <!-- Simplified presentation rail: hand · laser · pen · spotlight · timer · slides (mind map) -->
    <Transition name="presentation-rail-slide">
      <MindMapPresentationSideToolbar
        v-if="showMindMapPresentationSideToolbar"
        :active-tool="mindMapPresentationTool"
        :color-id="penColorId"
        :thickness="penThickness"
        :laser-scale="laserScale"
        :spotlight-scale="spotlightScale"
        :highlighter-scale="highlighterScale"
        :highlighter-color-index="highlighterColorIndex"
        :stroke-eraser-active="presentationStrokeEraserActive"
        :show-slides-tool="supportsNodeCarousel"
        @select-tool="handleMindMapPresentationToolSelect"
        @select-color="applyPenColor"
        @select-thickness="applyPenThickness"
        @select-laser-size="applyLaserSize"
        @select-spotlight-size="applySpotlightSize"
        @select-highlighter-color="applyHighlighterColor"
        @select-highlighter-scale="applyHighlighterScale"
        @toggle-stroke-eraser="toggleStrokeEraser"
        @exit="handleMindMapPresentationExit"
      />
    </Transition>

    <PresentationTimerOverlay
      v-if="showSimplifiedPresentationRail && mindMapPresentationTool === 'timer'"
      :remaining-seconds="timerRemainingSeconds"
      :total-seconds="timerTotalSeconds"
      :running="timerRunning"
      @toggle-run="onTimerToggleRun"
      @reset="onTimerReset"
      @exit="handleMindMapTimerExit"
      @preset-minutes="onTimerPresetMinutes"
      @set-minutes="onTimerSetMinutes"
      @start-presenting="handleMindMapTimerStartPresenting"
    />

    <PresentationTimerHud
      v-if="showSimplifiedPresentationRail && timerHudVisible"
      :remaining-seconds="timerRemainingSeconds"
      :running="timerRunning"
      @toggle-run="onTimerToggleRun"
      @reset="onTimerReset"
      @close="handleMindMapTimerCloseHud"
    />

    <MindMapSlideOverlay
      v-if="showMindMapSlideOverlay"
      :slide-index="slidePresentation.slideIndex.value"
      :slide-count="slidePresentation.slideCount.value"
      :slide-title="slidePresentation.currentSlide.value?.title ?? ''"
      :breadcrumb="slidePresentation.slideBreadcrumb.value"
      :is-overview-slide="slidePresentation.isOverviewSlide.value"
      :auto-play="slidePresentation.autoPlay.value"
      :auto-play-progress="slidePresentation.autoPlayProgress.value"
      :transitioning="slidePresentation.transitioning.value"
      :can-go-prev="slidePresentation.canGoPrev.value"
      :can-go-next="slidePresentation.canGoNext.value"
      :traversal-mode="slidePresentation.traversalMode.value"
      :show-traversal-mode="diagramStore.type !== 'double_bubble_map'"
      :diagram-type="diagramStore.type"
      @toggle-auto-play="slidePresentation.toggleAutoPlay()"
      @prev="slidePresentation.prevSlide()"
      @next="slidePresentation.nextSlide()"
      @first="slidePresentation.firstSlide()"
      @last="slidePresentation.lastSlide()"
      @go-to="slidePresentation.goToSlide"
      @update-traversal-mode="slidePresentation.setTraversalMode"
      @exit="handleMindMapPresentationExit"
    />

    <CanvasChrome v-if="showCanvasChrome">
      <CanvasTopBar
        :auto-saved-status="autoSavedStatusText"
        :slot-full-and-new-diagram="isSlotsFullAndNewDiagram"
        :is-dirty="diagramAutoSave.isDirty.value"
        :is-saving="diagramAutoSave.isSaving.value"
        :workshop-code="workshopCode"
        :is-collab-guest="isCollabGuest"
        :is-viewer="isViewer"
        :hide-back="teacherCanvasOnly"
        @save-requested="() => handleSaveKey()"
      />
      <LearningAssignmentCanvasBar v-if="!teacherOffline" />
    </CanvasChrome>

    <InteractivePageStudio
      v-if="teachingStudio.enabled && teachingStudio.mode !== 'idle' && !isViewer"
      :key="authStore.user?.id"
      :visible="teachingStudio.mode === 'open'"
      :diagram-id="currentDiagramId"
      @generating="teachingStudio.generating = $event"
      @close="teachingStudio.mode = 'hidden'"
    />

    <LearningSheetExportNudge v-if="showLearningSheetExportNudge" />
    <LearningSheetFloatBar v-if="showLearningSheetExportNudge" />
    <DragPracticeSetupModal v-if="!teacherOffline" />
    <NovakConceptMapGenerateModal v-if="!teacherOffline" />

    <!-- Collab UI: participant rail, session modal, active-session banner -->
    <CanvasCollabOverlay
      v-if="!teacherOffline && !mindClassroomSlideDeck"
      ref="collabOverlayRef"
      :workshop-code="workshopCode"
      :workshop-visibility="workshopVisibility"
      :participants="participantsWithNames"
      :diagram-id="currentDiagramId"
      :session-diagram-id="sessionDiagramId"
      :session-diagram-title="sessionDiagramTitle"
      :owner-username="ownerUsername"
      :room-idle-remaining-seconds="roomIdleSecondsRemaining"
      :connection-status="connectionStatus"
      @collabSession="handleCollabSession"
      @retryConnection="reconnect"
    />

    <CanvasTranslateProgressBanner v-if="!teacherOffline && !mindClassroomSlideDeck" />

    <KittyCanvasAnchor
      v-if="!teacherOffline && !mindClassroomSlideDeck"
      :visible="showKittyOnCanvas"
      :state="kittyVoicePhase"
      variant="fab"
      :interactive="false"
    />

    <!-- Main canvas area - merged chrome (top bar + toolbar) in CanvasChrome.
         Drag practice uses an inline grid split (canvas | options), never a fixed overlay. -->
    <div
      class="canvas-page__workspace flex-1 relative overflow-hidden min-h-0"
      :class="{
        'mc-slide-lecture-fullscreen': mindClassroomSlideDeck,
        'flex flex-row': !dragPracticeSplitOpen || mindClassroomSlideDeck,
      }"
      :style="
        dragPracticeSplitOpen && !mindClassroomSlideDeck
          ? {
              display: 'grid',
              gridTemplateColumns: 'minmax(0, 1fr) 320px',
              gridTemplateRows: 'minmax(0, 1fr)',
              alignItems: 'stretch',
            }
          : undefined
      "
    >
      <!-- AI brainstorm panel (瀑布流) - left 50%, inset to clear floating toolbars -->
      <Transition name="diagram-brainstorm-slide">
        <div
          v-if="
            !dragPracticeSplitOpen &&
            panelsStore.diagramBrainstormPanel.isOpen &&
            !isViewer &&
            !useMindMapV2 &&
            !mindClassroomSlideDeck
          "
          class="diagram-brainstorm-panel-split shrink-0 flex flex-col bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-2xl shadow-xl overflow-hidden ml-4 mr-2 self-stretch"
          :style="{
            width: '50%',
            minWidth: `${PANEL.DIAGRAM_BRAINSTORM_MIN_WIDTH}px`,
            maxWidth: `${PANEL.DIAGRAM_BRAINSTORM_MAX_WIDTH}px`,
            marginTop: `${PANEL_INSET.TOP}px`,
            marginBottom: `${PANEL_INSET.BOTTOM}px`,
            maxHeight: `calc(var(--mg-vvh, 100dvh) - ${PANEL_INSET.VERTICAL_TOTAL}px)`,
          }"
        >
          <RootConceptModal
            v-if="diagramStore.type === 'concept_map'"
            @close="panelsStore.closeDiagramBrainstorm"
          />
          <DiagramBrainstormPanel
            v-else
            @close="panelsStore.closeDiagramBrainstorm"
          />
        </div>
      </Transition>

      <!-- Expert skeleton concept palette (专家骨架图概念库) - same split layout as AI Brainstorm -->
      <Transition name="diagram-brainstorm-slide">
        <div
          v-if="
            !dragPracticeSplitOpen &&
            expertSkeleton.isOpen.value &&
            diagramStore.type === 'concept_map' &&
            !panelsStore.diagramBrainstormPanel.isOpen &&
            !isViewer &&
            !mindClassroomSlideDeck
          "
          class="diagram-brainstorm-panel-split shrink-0 flex flex-col bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-2xl shadow-xl overflow-hidden ml-4 mr-2 self-stretch"
          :style="{
            width: '50%',
            minWidth: `${PANEL.DIAGRAM_BRAINSTORM_MIN_WIDTH}px`,
            maxWidth: `${PANEL.DIAGRAM_BRAINSTORM_MAX_WIDTH}px`,
            marginTop: `${PANEL_INSET.TOP}px`,
            marginBottom: `${PANEL_INSET.BOTTOM}px`,
            maxHeight: `calc(var(--mg-vvh, 100dvh) - ${PANEL_INSET.VERTICAL_TOTAL}px)`,
          }"
        >
          <ExpertSkeletonPanel @close="expertSkeleton.closePanel" />
        </div>
      </Transition>

      <!-- Diagram column — fills the left grid cell while drag practice is open -->
      <div
        class="canvas-page__diagram min-w-0 relative min-h-0 overflow-hidden"
        :class="{
          'mc-dual-lecture flex flex-row flex-1': mindClassroomSlideDeck,
          'flex flex-row flex-1': !dragPracticeSplitOpen && !mindClassroomSlideDeck,
          'flex h-full flex-col': dragPracticeSplitOpen && !mindClassroomSlideDeck,
        }"
      >
        <div
          class="mc-dual-lecture__canvas flex-1 min-w-0 flex h-full flex-col relative min-h-0 overflow-hidden"
        >
          <CanvasCachedResultNotice />
          <DiagramCanvasHost
            v-if="diagramStore.data"
            v-model:presentation-highlight-strokes="presentationHighlightStrokes"
            v-model:presentation-tool="presentationTool"
            v-model:presentation-highlighter-color="presentationHighlighterColor"
            v-model:presentation-pen-color="presentationPenColor"
            v-model:presentation-stroke-eraser-active="presentationStrokeEraserActive"
            class="w-full flex-1 min-h-0"
            :show-background="true"
            :show-minimap="false"
            :fit-view-on-init="fitViewOnInit"
            :concept-map-initial-topic-fit="false"
            :hand-tool-active="
              showSimplifiedPresentationRail ? presentationHandPanMode : handToolActive
            "
            :presentation-pointer-edit-mode="presentationPointerEditMode"
            :presentation-hand-pan-mode="presentationHandPanMode"
            :collab-locked-node-ids="collabLockedNodeIds"
            :mind-map-slide-focus-node-id="mindMapTourFocusNodeId"
            :mind-map-slide-dim-focus-node-ids="mindMapTourDimFocusNodeIds"
            :presentation-rail-open="presentationRailOpen"
            :presentation-side-toolbar-visible="showMindMapPresentationSideToolbar"
            :input-mode="canvasInputMode"
            :enable-two-finger-slide-swipe="showMindMapSlideOverlay"
            @node-double-click="handleNodeDoubleClick"
          />

          <HanddrawnFocusQuestionPrompt v-if="diagramStore.type === 'concept_map'" />
          <MindMapSidePanel
            v-if="showMindMapSidePanel && activeTool && !dragPracticeSplitOpen"
            :tool="activeTool"
            @close="closeActiveTool"
          />
          <MindClassroomLaunchDialog v-if="showMindClassroomDialog" />
          <MindClassroomLectureOverlay v-if="mindClassroomCanvasTour" />
        </div>
        <MindClassroomSlidePane v-if="mindClassroomSlideDeck" />
      </div>

      <DragPracticePanel v-if="dragPracticeSplitOpen && !mindClassroomSlideDeck" />

      <!-- MindMate floating panel - rounded card, inset to clear floating toolbars -->
      <Transition name="mindmate-slide">
        <div
          v-if="
            showCanvasAiFeatures &&
            panelsStore.mindmatePanel.isOpen &&
            !mindClassroomSlideDeck &&
            !dragPracticeSplitOpen
          "
          class="mindmate-panel-float fixed z-50 flex flex-col bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-2xl shadow-xl overflow-hidden"
          :style="{
            width: `${PANEL.MINDMATE_WIDTH}px`,
            top: `${PANEL_INSET.TOP}px`,
            right: mindMatePanelRight,
            height: `calc(var(--mg-vvh, 100dvh) - ${PANEL_INSET.VERTICAL_TOTAL}px)`,
            minHeight: '400px',
            maxHeight: `calc(var(--mg-vvh, 100dvh) - ${PANEL_INSET.VERTICAL_TOTAL}px)`,
          }"
        >
          <MindmatePanel
            mode="panel"
            class="flex-1 min-h-0 flex flex-col"
            @close="panelsStore.closeMindmate"
          />
        </div>
      </Transition>
    </div>

    <div
      v-if="showConceptMapRibbonPickers"
      class="absolute bottom-14 left-0 right-0 z-30 flex justify-center px-2 pointer-events-none"
    >
      <div
        class="pointer-events-auto flex items-center rounded-xl shadow-lg p-1.5 border border-gray-200/80 dark:border-gray-600/80 bg-white/90 dark:bg-gray-800/90 backdrop-blur-md max-w-[95vw] min-w-0"
      >
        <ConceptMapLabelPicker
          v-if="diagramStore.type === 'concept_map' && relationshipActiveEntry"
        />
        <ConceptMapRootConceptPicker
          v-else-if="
            diagramStore.type === 'concept_map' &&
            rootConceptReviewStore.showPicker &&
            !relationshipActiveEntry
          "
        />
        <ConceptMapFocusReviewPicker
          v-else-if="diagramStore.type === 'concept_map' && focusReviewStore.showPicker"
        />
      </div>
    </div>

    <MindMapClassroomRemote
      v-if="isMindMapRibbonFamily && showBottomBar && !classroomRemoteHidden"
      :zoom="canvasZoom"
      :hand-tool-active="handToolActive"
    />

    <MindMapStatusBar
      v-if="isMindMapRibbonFamily && showBottomBar"
      :zoom="canvasZoom"
      :hand-tool-active="handToolActive"
    />
  </div>
</template>

<style scoped src="./CanvasPage.scoped.css"></style>

<style>
/* Unscoped hard split — canvas keeps a real height so Vue Flow does not collapse */
.canvas-page--drag-practice > .canvas-page__workspace {
  display: grid !important;
  grid-template-columns: minmax(0, 1fr) 320px !important;
  grid-template-rows: minmax(0, 1fr) !important;
  align-items: stretch !important;
  min-height: 0 !important;
  overflow: hidden !important;
}

.canvas-page--drag-practice > .canvas-page__workspace > .canvas-page__diagram {
  display: flex !important;
  flex-direction: column !important;
  width: 100% !important;
  height: 100% !important;
  min-width: 0 !important;
  min-height: 0 !important;
  overflow: hidden !important;
}

.canvas-page--drag-practice .canvas-page__diagram > .mc-dual-lecture__canvas,
.canvas-page--drag-practice .canvas-page__diagram .diagram-canvas,
.canvas-page--drag-practice .canvas-page__diagram .vue-flow-wrapper {
  flex: 1 1 auto !important;
  width: 100% !important;
  height: 100% !important;
  min-height: 0 !important;
}

.canvas-page--drag-practice > .canvas-page__workspace > .drag-practice-pane {
  position: relative !important;
  inset: auto !important;
  width: 100% !important;
  height: 100% !important;
  min-width: 0 !important;
  min-height: 0 !important;
  max-width: none !important;
  margin: 0 !important;
  border-radius: 0 !important;
  box-shadow: none !important;
}
</style>
