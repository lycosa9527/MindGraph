/**
 * Live canvas snapshot for WorkBuddy read_diagram.
 */
import { diagramInsertActions } from '@/canvas-ribbon/diagramInsertActions'
import { diagramRibbonCapabilities } from '@/canvas-ribbon/diagramRibbonCapabilities'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import { isDragPracticeDiagramLocked } from '@/composables/mindMap/dragPracticeMode'
import { peekDiagramSourceLock } from '@/composables/mindMap/useDiagramSourceLock'
import { useSavedDiagramsStore } from '@/stores/savedDiagrams'

import { listWorkbuddyNodeViews, workbuddyDiagramGroups } from './workbuddyCanvasNodeMeta'
import { dragPracticeSnapshot } from './workbuddyCanvasTeaching'

export function workbuddyLiveSnapshot(): Record<string, unknown> {
  const store = useDiagramSession()
  const saved = useSavedDiagramsStore()
  const sourceLock = peekDiagramSourceLock()
  const mindMapV2 = store.mindMapCanvasMode !== 'legacy'
  const nodes = listWorkbuddyNodeViews()
  const groups = workbuddyDiagramGroups(nodes)
  return {
    diagram_type: store.type,
    title: store.effectiveTitle ?? store.title ?? '',
    library_id: saved.activeDiagramId,
    nodes,
    ...(groups ? { groups } : {}),
    selected_nodes: [...store.selectedNodes],
    is_learning_sheet: Boolean(store.isLearningSheet),
    learning_sheet_show_answers: store.learningSheetShowAnswers !== false,
    generation_source: sourceLock.lockedKind,
    source_lock_message: sourceLock.lockMessage,
    dirty: !saved.activeDiagramId || store.sessionEditCount > 0,
    saved: Boolean(saved.activeDiagramId) && store.sessionEditCount === 0,
    session_edit_count: store.sessionEditCount,
    practice_locked: isDragPracticeDiagramLocked(),
    drag_practice: dragPracticeSnapshot(),
    capabilities: diagramRibbonCapabilities(store.type, mindMapV2),
    insert_actions: diagramInsertActions(store.type).map((row) => row.id),
  }
}
