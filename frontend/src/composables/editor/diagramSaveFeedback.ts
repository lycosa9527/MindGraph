import { eventBus } from '@/composables/core/useEventBus'
import type { SaveFlushResult } from '@/composables/editor/useDiagramAutoSave'

export type DiagramSaveBlockReason =
  'llm_generating' | 'subgraph_busy' | 'collab_active' | 'collab_guest'

export interface DiagramSaveGuardState {
  llmGenerating: boolean
  subgraphGenerating: boolean
  collabSessionActive: boolean
  isCollabGuest: boolean
}

export interface DiagramSaveEligibility extends DiagramSaveGuardState {
  authenticated: boolean
  suppressed: boolean
  hasTypeAndData: boolean
  /** Shared-diagram viewer: the canvas is open read-only. */
  readOnly?: boolean
  bypassGeneratingGuard?: boolean
  /**
   * Leave / explicit flush: canvas already holds applied subgraph paste while
   * ``subgraphGenerating`` may still be true until ``finishJob``.
   */
  bypassSubgraphGuard?: boolean
  /** Leave flush: post-load suppress must not drop the last snapshot. */
  bypassSuppressGuard?: boolean
}

/** Shared guard for autosave, flush, and per-LLM-round persistence. */
export function canPerformDiagramSave(state: DiagramSaveEligibility): boolean {
  if (!state.authenticated || !state.hasTypeAndData) return false
  if (!state.bypassGeneratingGuard && state.llmGenerating) return false
  if (!state.bypassSubgraphGuard && state.subgraphGenerating) return false
  if (!state.bypassSuppressGuard && state.suppressed) return false
  if (state.isCollabGuest || state.collabSessionActive) return false
  if (state.readOnly) return false
  return true
}

export function shouldAutoSaveAfterLlmModelCompleted(success: boolean | undefined): boolean {
  return success === true
}

export function buildDiagramSaveGuardState(deps: {
  llmGenerating: boolean
  subgraphGenerating: boolean
  collabSessionActive: boolean
  isCollabGuest: boolean
}): DiagramSaveGuardState {
  return {
    llmGenerating: deps.llmGenerating,
    subgraphGenerating: deps.subgraphGenerating,
    collabSessionActive: deps.collabSessionActive,
    isCollabGuest: deps.isCollabGuest,
  }
}

export function resolveDiagramSaveBlockReason(
  state: DiagramSaveGuardState
): DiagramSaveBlockReason | null {
  if (state.llmGenerating) return 'llm_generating'
  if (state.subgraphGenerating) return 'subgraph_busy'
  if (state.collabSessionActive) return 'collab_active'
  if (state.isCollabGuest) return 'collab_guest'
  return null
}

export function saveBlockReasonToMessageKey(reason: DiagramSaveBlockReason): string {
  switch (reason) {
    case 'llm_generating':
      return 'editor.saveWaitForGeneration'
    case 'subgraph_busy':
      return 'editor.saveBlockedSubgraphPreview'
    case 'collab_active':
      return 'editor.saveBlockedCollabActive'
    case 'collab_guest':
      return 'editor.saveBlockedCollabGuest'
  }
}

export function saveFlushFailureMessageKey(result: SaveFlushResult): string | null {
  if (result.saved) return null
  switch (result.reason) {
    case 'skipped_empty':
      return 'editor.saveNothingToSave'
    case 'error':
    case 'skipped_guards':
      return 'editor.saveFailed'
    default:
      return null
  }
}

/**
 * A successful explicit save records one history version.
 * Autosave and leave flush persist the library row and do not call this.
 */
export function shouldRecordManualSaveSnapshot(result: SaveFlushResult): boolean {
  return result.saved === true
}

export function requestManualSaveSnapshot(): void {
  eventBus.emit('snapshot:requested', { silent: true })
}

export function recordManualSaveSnapshot(result: SaveFlushResult): void {
  if (!shouldRecordManualSaveSnapshot(result)) return
  requestManualSaveSnapshot()
}

export interface DiagramSaveFlushFeedbackOptions {
  flush: () => Promise<SaveFlushResult>
  guardState: DiagramSaveGuardState
  t: (key: string) => string
  notifySuccess: (message: string) => void
  notifyWarning: (message: string) => void
  onSlotsFull?: () => void
}

export async function flushDiagramSaveWithFeedback(
  options: DiagramSaveFlushFeedbackOptions
): Promise<SaveFlushResult> {
  const blockReason = resolveDiagramSaveBlockReason(options.guardState)
  if (blockReason) {
    options.notifyWarning(options.t(saveBlockReasonToMessageKey(blockReason)))
    return { saved: false, reason: 'skipped_guards' }
  }

  const result = await options.flush()
  if (result.saved) {
    options.notifySuccess(options.t('editor.savedSuccess'))
    return result
  }
  if (result.reason === 'skipped_slots_full') {
    options.onSlotsFull?.()
    return result
  }

  const failureKey = saveFlushFailureMessageKey(result)
  if (failureKey) {
    options.notifyWarning(options.t(failureKey))
  }
  return result
}
