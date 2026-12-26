/**
 * Drop the previous diagram from the canvas before a library fetch so the old
 * toolbar / nodes never paint across the await. Callers must flush dirty
 * autosave first when a save API is available.
 */
import { applyDiagramTypeForCanvasChrome } from '@/composables/canvasPage/diagramTypeMaps'
import { leaveCanvasCollabRoom } from '@/composables/canvasPage/leaveCanvasCollabRoom'
import { canvasVirtualKeyboardOpen } from '@/composables/canvasToolbar/useCanvasVirtualKeyboardOpen'
import { resetMindMapSideToolbarState } from '@/composables/canvasToolbar/useMindMapSideToolbarState'
import { abortCanvasNodeImageGeneration } from '@/composables/mindMap/canvasNodeImageGeneration'
import { resetDragPracticeUi } from '@/composables/mindMap/useDragPractice'
import { resetLearningSheetCustomModeUi } from '@/composables/mindMap/useLearningSheetCustomMode'
import { teardownMindClassroomLecture } from '@/composables/mindMap/useMindClassroomLecture'
import {
  useConceptMapFocusReviewStore,
  useConceptMapRelationshipStore,
  useDiagramStore,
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
import { useSavedDiagramsStore } from '@/stores/savedDiagrams'
import type { DiagramType } from '@/types'

/**
 * Close live UI tied to the previous diagram without wiping other diagrams'
 * keyed palette / brainstorm session maps (those are restored on reopen).
 */
function clearEphemeralUiForLibrarySwitch(): void {
  useLLMResultsStore().reset()
  useInlineRecommendationsStore().reset()
  useConceptMapFocusReviewStore().clear()
  useConceptMapRootConceptReviewStore().clear()
  useMindMapSubgraphPreviewStore().clear()
  abortCanvasNodeImageGeneration()
  useDiagramTranslateUiStore().abortTranslate()
  useConceptMapRelationshipStore().clearAll()

  const panelsStore = usePanelsStore()
  panelsStore.closeAllPanels()
  panelsStore.clearDiagramBrainstormState({ clearSessions: false })
  panelsStore.clearAiBrainstormState({ clearSessions: false })

  useKittySessionStore().resetSessionUi()
  useCanvasNodeIndicatorsStore().clearAll()
  resetLearningSheetCustomModeUi()
  resetDragPracticeUi()
  resetMindMapSideToolbarState()
  canvasVirtualKeyboardOpen.value = false
  teardownMindClassroomLecture({ restoreViewport: false })
  useMindClassroomStore().closeModal()
}

export function unloadCanvasForLibrarySwitch(nextDiagramType: string | null | undefined): void {
  const diagramStore = useDiagramStore()
  const savedDiagramsStore = useSavedDiagramsStore()

  // Leave the previous room before reset so diffs cannot land in the old session.
  leaveCanvasCollabRoom()
  diagramStore.reset()

  savedDiagramsStore.clearActiveDiagram()
  applyDiagramTypeForCanvasChrome(
    (diagramType: DiagramType) => diagramStore.setDiagramType(diagramType),
    nextDiagramType
  )
  clearEphemeralUiForLibrarySwitch()
}
