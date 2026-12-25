/**
 * WorkBuddy teaching commands: drag practice and learning sheet.
 */
import { eventBus } from '@/composables/core/useEventBus'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import { isDragPracticeDiagramLocked } from '@/composables/mindMap/dragPracticeMode'
import {
  dragPracticeBlankIds,
  dragPracticeChips,
  dragPracticeDropOnNode,
  dragPracticeFilledIds,
  exitDragPractice,
  openDragPractice,
  restartDragPractice,
  startDragPracticeFromCustomPick,
  startDragPracticeFromFullBlank,
  startDragPracticeFromRandom,
  startDragPracticeWithExistingBlanks,
  toggleDragPracticeBlank,
} from '@/composables/mindMap/useDragPractice'
import {
  handleLearningSheetPickNodeClick,
  useLearningSheetCustomMode,
} from '@/composables/mindMap/useLearningSheetCustomMode'

import { resolveWorkbuddyNode } from './workbuddyCanvasLookup'

export type WorkbuddyCommandResult = {
  ok: boolean
  error?: string
  message?: string
  result?: Record<string, unknown>
  snapshot?: Record<string, unknown>
}

function fail(error: string, message?: string): WorkbuddyCommandResult {
  return { ok: false, error, message }
}

function ok(result?: Record<string, unknown>): WorkbuddyCommandResult {
  return { ok: true, result }
}

export function dragPracticeSnapshot(): Record<string, unknown> {
  return {
    locked: isDragPracticeDiagramLocked(),
    blanks: dragPracticeBlankIds.value,
    filled: dragPracticeFilledIds.value,
    chips: dragPracticeChips.value.map((chip) => ({
      id: chip.id,
      nodeId: chip.nodeId,
      text: chip.text,
    })),
  }
}

export function runWorkbuddyTeachingCommand(
  command: string,
  params: Record<string, unknown>
): WorkbuddyCommandResult | null {
  const store = useDiagramSession()

  if (command === 'open_drag_practice') {
    openDragPractice()
    return ok(dragPracticeSnapshot())
  }
  if (command === 'start_drag_practice') {
    const mode = String(params.mode ?? 'random')
    if (mode === 'full') startDragPracticeFromFullBlank()
    else if (mode === 'custom') startDragPracticeFromCustomPick()
    else if (mode === 'existing') startDragPracticeWithExistingBlanks()
    else startDragPracticeFromRandom()
    return ok(dragPracticeSnapshot())
  }
  if (command === 'toggle_drag_practice_blank') {
    const node = resolveWorkbuddyNode(params)
    if (!node) return fail('node_not_found')
    toggleDragPracticeBlank(node.id)
    return ok(dragPracticeSnapshot())
  }
  if (command === 'drop_drag_practice_chip') {
    const chip = String(params.chip ?? params.text ?? '').trim()
    if (!chip) return fail('missing_chip')
    let blank = resolveWorkbuddyNode({
      node_id: params.blank_id ?? params.node_id,
      node: params.blank ?? params.target,
    })
    if (!blank) {
      const open = dragPracticeBlankIds.value.filter(
        (id) => !dragPracticeFilledIds.value.includes(id)
      )
      if (open.length === 1) {
        blank = { id: open[0], text: '' }
      } else {
        return fail('ambiguous_blank', 'Name the blank to fill.')
      }
    }
    const placed = dragPracticeDropOnNode(blank.id, chip)
    return placed ? ok(dragPracticeSnapshot()) : fail('drop_rejected')
  }
  if (command === 'restart_drag_practice') {
    restartDragPractice()
    return ok(dragPracticeSnapshot())
  }
  if (command === 'exit_drag_practice') {
    exitDragPractice()
    return ok(dragPracticeSnapshot())
  }

  if (command === 'start_learning_sheet') {
    const sheet = useLearningSheetCustomMode()
    const mode = String(params.mode ?? '')
    if (mode === 'full') sheet.startFullBlankLearningSheet()
    else if (mode === 'random') sheet.startRandomLearningSheet()
    else if (mode === 'custom') sheet.activatePick()
    else return fail('need_blank_mode', 'Ask 全部留空 / 随机留空 / 自定义.')
    return ok({ is_learning_sheet: store.isLearningSheet })
  }
  if (command === 'blank_learning_sheet_node') {
    const sheet = useLearningSheetCustomMode()
    const node = resolveWorkbuddyNode(params)
    if (!node) return fail('node_not_found')
    if (!store.isLearningSheet) sheet.activatePick()
    handleLearningSheetPickNodeClick(node.id)
    return ok({ node_id: node.id })
  }
  if (command === 'set_learning_sheet_answers') {
    const show = params.show !== false
    store.setLearningSheetShowAnswers(show)
    return ok({ show_answers: show })
  }
  if (command === 'exit_learning_sheet') {
    if (params.confirm !== true) {
      return fail('needs_confirm', 'Exit learning sheet and restore the diagram?')
    }
    void useLearningSheetCustomMode().exitLearningSheet()
    return ok()
  }
  if (command === 'save_learning_sheet') {
    eventBus.emit('canvas:save_requested', {})
    return ok({ is_learning_sheet: true })
  }
  return null
}
