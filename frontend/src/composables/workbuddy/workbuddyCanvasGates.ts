/**
 * Native canvas locks that WorkBuddy must honor before mutating the open map.
 */
import { isCollabGuestAiBlocked } from '@/composables/collab/useCollabGuestAiGate'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import { isDiagramWriteLocked } from '@/composables/kitty/useDiagramWriteLock'
import { isNodeExplainLocked } from '@/composables/mindMap/nodeExplainEditGate'
import { isDiagramPresentationReadOnly } from '@/stores/diagram/presentationReadOnlyGuard'
import { useLearningAssignmentCanvasStore } from '@/stores/learningAssignmentCanvas'

import { resolveWorkbuddyNode } from './workbuddyCanvasLookup'
import type { WorkbuddyCommandResult } from './workbuddyCanvasTeaching'

export const WORKBUDDY_NODE_EDIT_COMMANDS = new Set([
  'add_node',
  'insert_action',
  'update_node',
  'update_center',
  'set_secondary_text',
  'delete_node',
  'delete_summary',
  'move_node',
  'copy_nodes',
  'cut_nodes',
  'paste_nodes',
  'collapse_node',
  'expand_node',
  'undo',
  'redo',
  'empty_node',
  'insert_icon',
  'insert_link',
  'insert_image',
  'insert_formula',
  'insert_summary',
  'insert_association',
  'insert_line_break',
  'clear_adornments',
  'outline_edit',
  'format_painter_apply',
  'set_text_style',
  'set_node_shape',
  'set_node_style',
  'reset_node_style',
  'add_relationship',
  'update_relationship',
  'delete_relationship',
  'set_structure',
  'set_flow_structure',
  'toggle_flow_orientation',
  'set_appearance',
  'set_numbering_prefix',
  'set_numbering_nested',
  'set_branch_numbering',
  'set_content_level',
  'import_spec',
  'import_mg',
  'reset_template',
  'apply_recommendation',
])

const AI_COMMANDS = new Set([
  'auto_complete',
  'topic_generate',
  'auto_complete_branch',
  'ai_subgraph',
  'explain_node',
  'open_mindmate',
  'ask_mindmate',
  'open_brainstorm',
  'start_inline_recommendations',
  'translate',
  'one_sentence',
  'doc_generate_text',
  'document_summary_text',
  'web_generate',
  'concept_generate',
  'teach_students',
  'classroom_start',
])

export const WORKBUDDY_VIEW_COMMANDS = new Set([
  'read_live',
  'read_outline',
  'read_practice',
  'select_node',
  'select_nodes',
  'zoom_in',
  'zoom_out',
  'zoom_set',
  'fit_view',
  'toggle_hand',
  'toggle_line_mode',
  'start_presentation',
  'start_speech_mode',
  'start_carousel',
  'presentation_next',
  'presentation_prev',
  'presentation_exit',
  'exit_presentation',
  'classroom_next',
  'classroom_prev',
  'classroom_pause',
  'classroom_stop',
  'classroom_restart',
  'open_side_tool',
  'format_painter_copy',
  'set_follow_node',
  'select_llm',
  'recalc_layout',
  'close_mindmate',
])

function fail(error: string, message?: string): WorkbuddyCommandResult {
  return { ok: false, error, message }
}

function aiCapability(
  command: string
):
  | 'topic_generate'
  | 'node_subgraph'
  | 'node_explain'
  | 'mind_classroom'
  | 'ai_brainstorm'
  | 'file_generate'
  | 'web_generate'
  | 'translate'
  | 'ai_assist' {
  if (
    command === 'auto_complete' ||
    command === 'topic_generate' ||
    command === 'concept_generate'
  ) {
    return 'topic_generate'
  }
  if (command === 'auto_complete_branch' || command === 'ai_subgraph') return 'node_subgraph'
  if (command === 'explain_node') return 'node_explain'
  if (command === 'classroom_start') return 'mind_classroom'
  if (command === 'open_brainstorm' || command === 'start_inline_recommendations') {
    return 'ai_brainstorm'
  }
  if (command === 'web_generate') return 'web_generate'
  if (command === 'doc_generate_text' || command === 'document_summary_text') return 'file_generate'
  if (command === 'translate') return 'translate'
  return 'ai_assist'
}

export function refuseWorkbuddyCanvasGate(
  command: string,
  params: Record<string, unknown>
): WorkbuddyCommandResult | null {
  if (WORKBUDDY_VIEW_COMMANDS.has(command)) return null

  const store = useDiagramSession()
  const homework = useLearningAssignmentCanvasStore()
  const mutation = WORKBUDDY_NODE_EDIT_COMMANDS.has(command) || AI_COMMANDS.has(command)

  if (homework.isHomeworkLocked) {
    return fail('homework_locked', 'This homework is submitted and locked.')
  }
  if (mutation && isDiagramPresentationReadOnly({ isReadonly: store.isReadonly })) {
    return fail('readonly', 'The canvas is read-only right now.')
  }
  if (WORKBUDDY_NODE_EDIT_COMMANDS.has(command) && isDiagramWriteLocked()) {
    return fail('write_locked', 'Wait until the current AI edit finishes.')
  }

  const hit = resolveWorkbuddyNode(params)
  const foreign = store.collabForeignLockedNodeIds
  if (
    WORKBUDDY_NODE_EDIT_COMMANDS.has(command) &&
    hit &&
    foreign &&
    typeof foreign.has === 'function' &&
    foreign.has(hit.id)
  ) {
    return fail('collab_locked', 'Another collaborator is editing that node.')
  }

  if (AI_COMMANDS.has(command)) {
    const guestBlocked = isCollabGuestAiBlocked(
      Boolean(store.collabSessionActive),
      store.collabIsDiagramOwner !== false
    )
    if (guestBlocked) {
      return fail('collab_ai_blocked', 'Only the diagram owner can run AI in collab.')
    }
    if (!homework.can(aiCapability(command))) {
      return fail('ai_blocked', 'AI is not allowed for this account or homework.')
    }
  }

  if (command === 'explain_node') {
    const locked = isNodeExplainLocked({
      editingNodeId: store.mindMapEditingNodeId,
      pendingEditNodeId: store.mindMapPendingEditNodeId,
    })
    if (locked) {
      return fail('explain_locked', 'Confirm the node text before explaining it.')
    }
  }

  return null
}
