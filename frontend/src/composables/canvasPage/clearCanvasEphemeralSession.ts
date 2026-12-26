/**
 * Shared Pinia / module clears for canvas Reset and leave-canvas teardown.
 * Does not touch diagram data, autosave, collab sessions, or emit reset_requested.
 */
import { resetFormatBrushState } from '@/composables/canvasToolbar/useCanvasFormatBrush'
import { canvasVirtualKeyboardOpen } from '@/composables/canvasToolbar/useCanvasVirtualKeyboardOpen'
import { resetMindMapSideToolbarState } from '@/composables/canvasToolbar/useMindMapSideToolbarState'
import { abortCanvasNodeImageGeneration } from '@/composables/mindMap/canvasNodeImageGeneration'
import { resetDragPracticeUi } from '@/composables/mindMap/useDragPractice'
import { resetLearningSheetCustomModeUi } from '@/composables/mindMap/useLearningSheetCustomMode'
import { teardownMindClassroomLecture } from '@/composables/mindMap/useMindClassroomLecture'
import {
  useAiContentLevelStore,
  useConceptMapFocusReviewStore,
  useConceptMapRelationshipStore,
  useInlineRecommendationsStore,
  useLLMResultsStore,
  useMindClassroomStore,
  usePanelsStore,
} from '@/stores'
import { useCanvasNodeIndicatorsStore } from '@/stores/canvasNodeIndicators'
import { useConceptMapRootConceptReviewStore } from '@/stores/conceptMapRootConceptReview'
import { useDiagramTranslateUiStore } from '@/stores/diagramTranslateUi'
import { useKittySessionStore } from '@/stores/kittySession'
import { useMindMapSubgraphPreviewStore } from '@/stores/mindMapSubgraphPreview'
import { useOrgGenerationCacheNoticeStore } from '@/stores/orgGenerationCacheNotice'

export function clearCanvasEphemeralSession(): void {
  useLLMResultsStore().reset()
  useInlineRecommendationsStore().reset()
  useConceptMapFocusReviewStore().clear()
  useConceptMapRootConceptReviewStore().clear()
  useMindMapSubgraphPreviewStore().clear()
  abortCanvasNodeImageGeneration()
  useDiagramTranslateUiStore().abortTranslate()
  useConceptMapRelationshipStore().clearAll()
  usePanelsStore().reset()
  useKittySessionStore().resetSessionUi()
  useCanvasNodeIndicatorsStore().clearAll()
  useOrgGenerationCacheNoticeStore().hide()
  resetLearningSheetCustomModeUi()
  resetDragPracticeUi()
  resetMindMapSideToolbarState()
  resetFormatBrushState()
  canvasVirtualKeyboardOpen.value = false
  useAiContentLevelStore().resetGeneratedLevelSession()
  const classroom = useMindClassroomStore()
  teardownMindClassroomLecture()
  classroom.closeModal()
}
