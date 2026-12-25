/**
 * Toast feedback for WorkBuddy canvas commands, matching native ribbon notices.
 */
import { notify } from '@/composables/core/notifications'

import type { WorkbuddyCommandResult } from './workbuddyCanvasTeaching'

const SILENT_SUCCESS = new Set([
  'read_live',
  'read_outline',
  'read_practice',
  'save',
  'save_learning_sheet',
  'export',
  'export_worksheet_pdf',
  'export_worksheet_docx',
  'format_painter_copy',
  'format_painter_apply',
  'select_node',
  'select_nodes',
  'zoom_in',
  'zoom_out',
  'zoom_set',
  'fit_view',
  'toggle_hand',
  'toggle_line_mode',
  'share_link',
  'share_email',
  'share_seminar',
  'open_side_tool',
  'presentation_next',
  'presentation_prev',
  'presentation_exit',
  'exit_presentation',
  'start_presentation',
  'start_speech_mode',
  'start_carousel',
  'classroom_next',
  'classroom_prev',
  'classroom_pause',
  'classroom_stop',
  'classroom_restart',
])

const ERROR_KEYS: Record<string, string> = {
  needs_confirm: 'canvas.workbuddy.needsConfirm',
  node_not_found: 'canvas.workbuddy.nodeNotFound',
  node_ambiguous: 'canvas.workbuddy.nodeAmbiguous',
  stale_snapshot: 'canvas.workbuddy.staleSnapshot',
  need_insert: 'canvas.workbuddy.needInsert',
  delete_rejected: 'canvas.workbuddy.deleteRejected',
  need_selection: 'canvas.toolbar.selectNodesFirst',
  practice_locked: 'canvas.workbuddy.practiceLocked',
  homework_locked: 'canvas.workbuddy.homeworkLocked',
  readonly: 'canvas.workbuddy.readonly',
  write_locked: 'canvas.workbuddy.writeLocked',
  collab_locked: 'canvas.workbuddy.collabLocked',
  collab_ai_blocked: 'canvas.toolbar.collabAiBlocked',
  ai_blocked: 'canvas.workbuddy.aiBlocked',
  explain_locked: 'canvas.workbuddy.explainLocked',
  unknown_command: 'canvas.workbuddy.unknownCommand',
  missing_command: 'canvas.workbuddy.unknownCommand',
}

export function notifyWorkbuddyCanvasResult(command: string, result: WorkbuddyCommandResult): void {
  if (result.ok) {
    if (SILENT_SUCCESS.has(command)) return
    notify.successKey('canvas.workbuddy.applied')
    return
  }
  if (result.error === 'source_locked') return
  const key = ERROR_KEYS[result.error ?? ''] ?? 'canvas.workbuddy.failed'
  notify.warningKey(key)
}

export function notifyWorkbuddyStructuralApplied(): void {
  notify.successKey('canvas.workbuddy.applied')
}
