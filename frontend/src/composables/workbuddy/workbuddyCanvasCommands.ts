/**
 * Native canvas command dispatcher for WorkBuddy voice tools.
 * Calls the same store / event-bus paths as the ribbon and side panels.
 */
import { diagramRibbonCapabilities } from '@/canvas-ribbon/diagramRibbonCapabilities'
import { VALID_DIAGRAM_TYPES } from '@/composables/canvasPage/diagramTypeMaps'
import { switchCanvasDiagramType } from '@/composables/canvasPage/switchCanvasDiagramType'
import { useCanvasDiagramTranslate } from '@/composables/canvasToolbar/useCanvasDiagramTranslate'
import { useMindMapSideToolbarState } from '@/composables/canvasToolbar/useMindMapSideToolbarState'
import { eventBus } from '@/composables/core/useEventBus'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import { executeKittyAgentAction } from '@/composables/kitty/kittyAgentActions'
import { useCanvasLlmMenu } from '@/composables/llm/useCanvasLlmMenu'
import { isDragPracticeDiagramLocked } from '@/composables/mindMap/dragPracticeMode'
import { useUIStore } from '@/stores'
import { getMindMapCollapsedPaths, isMindMapPathCollapsed } from '@/stores/diagram/mindMapCollapse'
import type { DiagramType } from '@/types'

import { runWorkbuddyChromeCommand } from './workbuddyCanvasChrome'
import { runWorkbuddyDelete } from './workbuddyCanvasDelete'
import {
  WORKBUDDY_NODE_EDIT_COMMANDS,
  WORKBUDDY_VIEW_COMMANDS,
  refuseWorkbuddyCanvasGate,
} from './workbuddyCanvasGates'
import { runWorkbuddyInsert } from './workbuddyCanvasInsert'
import {
  type WorkbuddyNodeHit,
  ambiguousNodeMessage,
  lookupWorkbuddyNode,
  resolveWorkbuddyNodes,
} from './workbuddyCanvasLookup'
import { notifyWorkbuddyCanvasResult } from './workbuddyCanvasNotify'
import { readExpectedRev, workbuddyCanvasRev } from './workbuddyCanvasRev'
import { workbuddyLiveSnapshot } from './workbuddyCanvasSnapshot'
import {
  type WorkbuddyCommandResult,
  dragPracticeSnapshot,
  runWorkbuddyTeachingCommand,
} from './workbuddyCanvasTeaching'

const CONFIRM_COMMANDS = new Set([
  'reset_template',
  'delete_snapshot',
  'exit_learning_sheet',
  'switch_diagram_type',
  'import_spec',
  'import_mg',
])

function fail(error: string, message?: string): WorkbuddyCommandResult {
  return { ok: false, error, message }
}

function ok(result?: Record<string, unknown>): WorkbuddyCommandResult {
  return { ok: true, result }
}

function str(params: Record<string, unknown>, ...keys: string[]): string {
  for (const key of keys) {
    const value = params[key]
    if (typeof value === 'string' && value.trim()) return value.trim()
  }
  return ''
}

function selectHit(nodeId: string): void {
  const store = useDiagramSession()
  store.selectNodes([nodeId])
}

function requireHit(
  params: Record<string, unknown>
): { hit: WorkbuddyNodeHit } | WorkbuddyCommandResult {
  const lookup = lookupWorkbuddyNode(params)
  if (lookup.status === 'hit') return { hit: lookup.hit }
  if (lookup.status === 'ambiguous') {
    return fail('node_ambiguous', ambiguousNodeMessage(lookup.candidates))
  }
  return fail('node_not_found')
}

function isHit(
  value: { hit: WorkbuddyNodeHit } | WorkbuddyCommandResult
): value is { hit: WorkbuddyNodeHit } {
  return 'hit' in value
}

function centerTargetParams(
  type: string | null | undefined,
  params: Record<string, unknown>
): Record<string, unknown> {
  const side = str(params, 'side', 'node_id')
  const spokenCenter = str(params, 'node')
  if (type === 'double_bubble_map') {
    if (side === 'right' || side === 'right-topic' || side === 'right_topic') {
      return { node_id: 'right-topic' }
    }
    if (side === 'left' || side === 'left-topic' || side === 'left_topic') {
      return { node_id: 'left-topic' }
    }
    if (spokenCenter) return { node: spokenCenter }
    return { node_id: 'left-topic' }
  }
  if (type === 'brace_map') return { node_id: 'brace-whole' }
  if (type === 'tree_map') return { node_id: 'tree-topic' }
  if (type === 'flow_map') return { node_id: 'flow-topic' }
  if (type === 'multi_flow_map') return { node_id: 'event' }
  if (type === 'bridge_map') return { node_id: 'dimension-label' }
  return { node_id: 'topic' }
}

function withLiveSnapshot(result: WorkbuddyCommandResult): WorkbuddyCommandResult {
  try {
    return { ...result, snapshot: workbuddyLiveSnapshot() }
  } catch {
    return result
  }
}

function refuseStaleRev(
  command: string,
  params: Record<string, unknown>
): WorkbuddyCommandResult | null {
  if (WORKBUDDY_VIEW_COMMANDS.has(command)) return null
  const expected = readExpectedRev(params)
  if (!expected) return null
  if (expected === workbuddyCanvasRev()) return null
  return fail(
    'stale_snapshot',
    'The canvas changed. Use the returned snapshot ids and retry with the new rev.'
  )
}

async function dispatchWorkbuddyCanvasCommand(
  command: string,
  params: Record<string, unknown>
): Promise<WorkbuddyCommandResult> {
  const name = command.trim()
  if (!name) return fail('missing_command')
  if (CONFIRM_COMMANDS.has(name) && params.confirm !== true) {
    return fail('needs_confirm', `Confirm ${name} before applying.`)
  }
  if (isDragPracticeDiagramLocked() && WORKBUDDY_NODE_EDIT_COMMANDS.has(name)) {
    return fail('practice_locked', 'Exit drag practice before editing the diagram.')
  }
  const gated = refuseWorkbuddyCanvasGate(name, params)
  if (gated) return gated

  const teaching = runWorkbuddyTeachingCommand(name, params)
  if (teaching) return teaching

  const chrome = await runWorkbuddyChromeCommand(name, params)
  if (chrome) return chrome

  const store = useDiagramSession()
  const caps = diagramRibbonCapabilities(store.type, true)

  if (name === 'read_practice') return ok(dragPracticeSnapshot())

  if (name === 'select_node' || name === 'select_nodes') {
    if (!Array.isArray(params.node_ids)) {
      const required = requireHit(params)
      if (!isHit(required)) return required
      store.selectNodes([required.hit.id])
      return ok({ selected: [required.hit.id] })
    }
    const hits = resolveWorkbuddyNodes(params)
    if (!hits.length) return fail('node_not_found')
    store.selectNodes(hits.map((hit) => hit.id))
    return ok({ selected: hits.map((hit) => hit.id) })
  }

  if (name === 'insert_action' || name === 'add_node') {
    const insertId = str(params, 'insert', 'insert_id', 'category', 'role')
    return runWorkbuddyInsert(insertId, params)
  }

  if (name === 'update_node' || name === 'update_center' || name === 'set_secondary_text') {
    const required =
      name === 'update_center'
        ? requireHit(centerTargetParams(store.type, params))
        : requireHit(params)
    if (!isHit(required)) return required
    const hit = required.hit
    const text = str(params, 'new_text', 'text', 'secondary')
    if (!text) return fail('missing_text')
    if (name === 'set_secondary_text') store.updateNode(hit.id, { textSecondary: text })
    else store.updateNode(hit.id, { text })
    return ok({ node_id: hit.id })
  }

  if (name === 'delete_node') {
    const required = requireHit(params)
    if (!isHit(required)) return required
    return runWorkbuddyDelete(required.hit.id)
  }

  if (name === 'empty_node') {
    const required = requireHit(params)
    if (!isHit(required)) return required
    store.emptyNode(required.hit.id)
    return ok({ node_id: required.hit.id })
  }

  if (name === 'move_node') {
    const required = requireHit(params)
    if (!isHit(required)) return required
    const targetType = (str(params, 'target_type', 'relation') || 'child') as
      'topic' | 'child' | 'before' | 'after' | 'sibling'
    const targetLookup = lookupWorkbuddyNode({
      node_id: params.target_id,
      node: params.target_node ?? params.parent,
    })
    if (targetLookup.status === 'ambiguous') {
      return fail('node_ambiguous', ambiguousNodeMessage(targetLookup.candidates))
    }
    const targetId = targetLookup.status === 'hit' ? targetLookup.hit.id : undefined
    const moved = store.moveMindMapBranch(required.hit.id, targetType, targetId)
    return moved ? ok({ node_id: required.hit.id }) : fail('move_rejected')
  }

  if (name === 'copy_nodes' || name === 'cut_nodes') {
    if (!Array.isArray(params.node_ids)) {
      const required = requireHit(params)
      if (!isHit(required)) return required
      store.selectNodes([required.hit.id])
      if (name === 'cut_nodes') store.cutSelectedNodes()
      else store.copySelectedNodes()
      return ok({ copied: [required.hit.id] })
    }
    const hits = resolveWorkbuddyNodes(params)
    if (!hits.length) return fail('node_not_found')
    store.selectNodes(hits.map((hit) => hit.id))
    if (name === 'cut_nodes') store.cutSelectedNodes()
    else store.copySelectedNodes()
    return ok({ copied: hits.map((hit) => hit.id) })
  }

  if (name === 'paste_nodes') {
    if (!store.canPaste) return fail('clipboard_empty')
    store.pasteClipboardAt({ anchorNodeId: store.selectedNodes[0] })
    return ok()
  }

  if (name === 'collapse_node' || name === 'expand_node') {
    const required = requireHit(params)
    if (!isHit(required)) return required
    const hit = required.hit
    const collapsed = isMindMapPathCollapsed(
      hit.id,
      store.data?.connections ?? [],
      getMindMapCollapsedPaths(store.data)
    )
    const wantCollapsed = name === 'collapse_node'
    if (collapsed !== wantCollapsed) store.toggleMindMapCollapse(hit.id)
    return ok({ node_id: hit.id, collapsed: wantCollapsed })
  }

  if (name === 'undo') {
    store.undo()
    return ok()
  }
  if (name === 'redo') {
    store.redo()
    return ok()
  }

  if (name === 'save') {
    const folderId = str(params, 'folder_id')
    eventBus.emit('canvas:save_requested', folderId ? { folderId } : {})
    return ok()
  }
  if (name === 'export' || name === 'export_worksheet_pdf' || name === 'export_worksheet_docx') {
    const format =
      name === 'export_worksheet_pdf'
        ? 'pdf'
        : name === 'export_worksheet_docx'
          ? 'worksheet_docx'
          : str(params, 'format') || 'png'
    eventBus.emit('toolbar:export_requested', { format })
    return ok({ format })
  }
  if (name === 'worksheet_text') {
    eventBus.emit('toolbar:worksheet_text_requested', {
      preferLearningSheet: params.learning_sheet === true,
    })
    return ok()
  }
  if (name === 'recall_snapshot') {
    eventBus.emit('snapshot:recall_requested', { versionNumber: Number(params.version) })
    return ok()
  }
  if (name === 'delete_snapshot') {
    eventBus.emit('snapshot:delete_requested', { versionNumber: Number(params.version) })
    return ok()
  }
  if (name === 'rename_snapshot') {
    eventBus.emit('snapshot:rename_requested', { versionNumber: Number(params.version) })
    return ok()
  }
  if (name === 'restore_current_snapshot') {
    eventBus.emit('snapshot:current_requested', {})
    return ok()
  }
  if (name === 'reset_template') {
    const diagramType = store.type
    if (!diagramType) return fail('missing_type')
    store.loadDefaultTemplate(diagramType)
    eventBus.emit('view:fit_to_canvas_requested', { animate: true, userInitiated: true })
    return ok()
  }
  if (name === 'set_structure') {
    const mode = str(params, 'mode')
    if (mode !== 'balanced' && mode !== 'right') return fail('invalid_structure')
    const applied = store.setMindMapStructureMode(mode)
    return applied ? ok({ mode }) : fail('structure_rejected')
  }
  if (name === 'toggle_flow_orientation') {
    store.toggleFlowMapOrientation()
    return ok()
  }
  if (name === 'set_flow_structure') {
    const mode = str(params, 'mode')
    if (mode !== 'row' && mode !== 'stack' && mode !== 'vertical') {
      return fail('invalid_flow_structure')
    }
    const applied = store.setFlowMapStructureMode(mode)
    return applied ? ok({ mode }) : fail('flow_structure_rejected')
  }
  if (name === 'zoom_in') {
    eventBus.emit('view:zoom_in_requested', {})
    return ok()
  }
  if (name === 'zoom_out') {
    eventBus.emit('view:zoom_out_requested', {})
    return ok()
  }
  if (name === 'zoom_set') {
    eventBus.emit('view:zoom_set_requested', { zoom: Number(params.percent ?? 100) / 100 })
    return ok()
  }
  if (name === 'fit_view') {
    eventBus.emit('view:fit_to_canvas_requested', { animate: true, userInitiated: true })
    return ok()
  }
  if (name === 'toggle_hand') {
    eventBus.emit('view:hand_tool_toggle_requested', {
      active: typeof params.active === 'boolean' ? params.active : undefined,
    })
    return ok()
  }
  if (name === 'toggle_line_mode') {
    useUIStore().toggleWireframe()
    return ok()
  }
  if (name === 'start_presentation') {
    eventBus.emit('presentation:start_requested', {})
    return ok()
  }
  if (name === 'start_speech_mode' || name === 'start_carousel') {
    eventBus.emit('presentation:slides_requested', {})
    return ok()
  }
  if (name === 'open_collab') {
    const mode = str(params, 'mode') || 'organization'
    if (mode !== 'organization' && mode !== 'network' && mode !== 'stop') {
      return fail('invalid_collab_mode')
    }
    eventBus.emit('collab:open_requested', { mode })
    return ok()
  }
  if (name === 'open_side_tool') {
    const tool = str(params, 'tool')
    if (
      tool === 'outline' ||
      tool === 'waterfall' ||
      tool === 'learning_sheet' ||
      tool === 'one_sentence' ||
      tool === 'document_summary'
    ) {
      useMindMapSideToolbarState().openTool(tool)
      return ok({ tool })
    }
    return fail('unknown_side_tool')
  }
  if (name === 'auto_complete' || name === 'topic_generate') {
    executeKittyAgentAction('auto_complete', params)
    return ok()
  }
  if (name === 'auto_complete_branch' || name === 'ai_subgraph') {
    const required = requireHit(params)
    if (!isHit(required)) return required
    const hit = required.hit
    if (name === 'ai_subgraph' && !caps.subgraph) return fail('unsupported_for_type')
    eventBus.emit('mindmap:ai_subgraph_requested', { nodeId: hit.id })
    executeKittyAgentAction('auto_complete_branch', { node_id: hit.id, node_label: hit.text })
    return ok({ node_id: hit.id })
  }
  if (name === 'explain_node') {
    const required = requireHit(params)
    if (!isHit(required)) return required
    executeKittyAgentAction('explain_node', { node_id: required.hit.id })
    return ok({ node_id: required.hit.id })
  }
  if (name === 'open_mindmate' || name === 'close_mindmate' || name === 'ask_mindmate') {
    executeKittyAgentAction(name, params)
    return ok()
  }
  if (name === 'open_brainstorm' || name === 'start_inline_recommendations') {
    const lookup = lookupWorkbuddyNode(params)
    if (lookup.status === 'ambiguous') {
      return fail('node_ambiguous', ambiguousNodeMessage(lookup.candidates))
    }
    const hit = lookup.status === 'hit' ? lookup.hit : null
    if (hit) selectHit(hit.id)
    useMindMapSideToolbarState().openTool('waterfall')
    executeKittyAgentAction('open_ai_brainstorm', params)
    return ok({ node_id: hit?.id ?? null })
  }
  if (name === 'apply_recommendation') {
    const text = str(params, 'text', 'recommendation')
    if (!text) return fail('missing_text')
    eventBus.emit('kitty:add_node_with_recommendations_requested', { text })
    return ok({ text })
  }
  if (name === 'set_content_level' || name === 'set_branch_numbering') {
    executeKittyAgentAction(name, params)
    return ok()
  }
  if (name === 'set_node_style') {
    const required = requireHit(params)
    if (!isHit(required)) return required
    store.updateNode(required.hit.id, { style: params.style ?? params })
    return ok({ node_id: required.hit.id })
  }
  if (name === 'reset_node_style') {
    const required = requireHit(params)
    if (!isHit(required)) return required
    store.clearNodeStyle(required.hit.id)
    return ok({ node_id: required.hit.id })
  }
  if (name === 'recalc_layout') {
    store.recalculateDiagramLayout()
    return ok()
  }
  if (name === 'select_llm') {
    const { selectLlm, llmMenu } = useCanvasLlmMenu()
    const wanted = str(params, 'model', 'llm')
    const row = llmMenu.value.find((item) => item.id === wanted || item.label === wanted)
    if (!row) return fail('unknown_model')
    selectLlm(row.id)
    return ok({ model: row.id })
  }
  if (name === 'switch_diagram_type') {
    const next = str(params, 'diagram_type', 'type') as DiagramType
    if (!VALID_DIAGRAM_TYPES.includes(next)) return fail('unsupported_diagram_type')
    const switched = switchCanvasDiagramType(next, {})
    return switched ? ok({ diagram_type: next }) : fail('switch_rejected')
  }
  if (name === 'translate') {
    const language = str(params, 'language')
    const started = useCanvasDiagramTranslate().armAndStartTranslate(language)
    return started ? ok({ language }) : fail('translate_rejected')
  }
  if (name === 'one_sentence') {
    const side = useMindMapSideToolbarState()
    side.openTool('one_sentence')
    const instruction = str(params, 'instruction', 'text')
    if (instruction) side.runOneSentenceGenerate(instruction)
    return ok()
  }
  return fail('unknown_command', name)
}

function flushHubAfterPaint(command: string, result: WorkbuddyCommandResult): void {
  if (!result.ok) return
  if (WORKBUDDY_VIEW_COMMANDS.has(command)) return
  eventBus.emit('kitty:hub_flush_requested', {})
}

export async function executeWorkbuddyCanvasCommand(
  command: string,
  params: Record<string, unknown>
): Promise<WorkbuddyCommandResult> {
  const name = command.trim()
  try {
    const stale = refuseStaleRev(name, params)
    const result = withLiveSnapshot(
      stale ?? (await dispatchWorkbuddyCanvasCommand(command, params))
    )
    notifyWorkbuddyCanvasResult(name, result)
    flushHubAfterPaint(name, result)
    return result
  } catch (err) {
    const message = err instanceof Error ? err.message : 'command_failed'
    const result = withLiveSnapshot(fail('command_failed', message))
    notifyWorkbuddyCanvasResult(name, result)
    return result
  }
}
