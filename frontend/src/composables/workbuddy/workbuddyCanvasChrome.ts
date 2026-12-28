/**
 * Remaining native ribbon, format, classroom, share, and generate commands.
 */
import {
  diagramRibbonCapabilities,
  isMindMapDiagramType,
} from '@/canvas-ribbon/diagramRibbonCapabilities'
import {
  applyFormatBrushToNode,
  handleFormatBrush,
} from '@/composables/canvasToolbar/useCanvasFormatBrush'
import { setFollowNodeStyleToolbar } from '@/composables/canvasToolbar/useFollowNodeStyleToolbar'
import { useMindMapSideToolbarState } from '@/composables/canvasToolbar/useMindMapSideToolbarState'
import { joinLabelAndMathSnippet } from '@/composables/core/markdownKatexDelimiter'
import { eventBus } from '@/composables/core/useEventBus'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import { loadImportedDiagramSpec } from '@/composables/editor/useDiagramImport'
import {
  requestClassroomNext,
  requestClassroomPrev,
  requestClassroomRestart,
  requestClassroomStart,
  requestClassroomStop,
  requestClassroomTogglePause,
} from '@/composables/mindMap/classroomCommands'
import { peekDiagramSourceLock } from '@/composables/mindMap/useDiagramSourceLock'
import { requestCanvasSuggestion } from '@/composables/mindmate/canvasSuggestionRelay'
import type { MindMapDiagramStyleId } from '@/config/mindMapDiagramStyles'
import type { MindMapThemeId } from '@/config/mindMapThemes'
import { i18n } from '@/i18n'
import { shouldReplaceLabelWithMathInsert } from '@/stores/diagram/diagramDefaultLabels'
import { useSavedDiagramsStore } from '@/stores/savedDiagrams'
import { apiRequestJson } from '@/utils/apiClient'
import { conceptMapRelationshipsFromCanvas } from '@/utils/conceptMapPersist'
import { conceptMapCanvasImportMismatchKey } from '@/utils/importedDiagramSpec'
import { decodeMgFileToJsonText } from '@/utils/mgInterchange'
import { computeMindMapAssociationHandles } from '@/utils/mindMapAssociationLine'
import {
  isMindMapNumberingGlyphStyle,
  isMindMapNumberingNestedStyle,
} from '@/utils/mindMapBranchNumbering'
import { MIND_MAP_ASSOCIATION_EDGE_TYPE } from '@/utils/mindMapLocation'
import { isMindMapSummaryNode, isMindMapSummaryNodeId } from '@/utils/mindMapSummary'
import type { NodeShape } from '@/utils/nodeShapeStyle'

import {
  hitOrLookupError,
  resolveWorkbuddyNode,
  resolveWorkbuddyNodes,
} from './workbuddyCanvasLookup'
import { workbuddyLiveSnapshot } from './workbuddyCanvasSnapshot'
import type { WorkbuddyCommandResult } from './workbuddyCanvasTeaching'

const NODE_SHAPES = new Set<NodeShape>(['rounded', 'rectangle', 'oval', 'underline'])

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

function decodeBase64Buffer(raw: string): ArrayBuffer | null {
  try {
    const binary = atob(raw.replace(/\s/g, ''))
    const bytes = new Uint8Array(binary.length)
    for (let index = 0; index < binary.length; index += 1) {
      bytes[index] = binary.charCodeAt(index)
    }
    return bytes.buffer
  } catch {
    return null
  }
}

export async function runWorkbuddyChromeCommand(
  command: string,
  params: Record<string, unknown>
): Promise<WorkbuddyCommandResult | null> {
  const store = useDiagramSession()
  const caps = diagramRibbonCapabilities(store.type, true)

  if (command === 'read_live' || command === 'read_outline') {
    return ok(workbuddyLiveSnapshot())
  }

  if (command === 'format_painter_copy') {
    const hit = resolveWorkbuddyNode(params)
    if (hit) store.selectNodes([hit.id])
    if (!store.selectedNodes[0]) return fail('need_selection')
    handleFormatBrush({ lock: params.lock === true })
    return ok({ source: store.selectedNodes[0] })
  }
  if (command === 'format_painter_apply') {
    const looked = hitOrLookupError(params)
    if (!looked.ok) return fail(looked.error, looked.message)
    const applied = applyFormatBrushToNode(looked.hit.id)
    return applied ? ok({ node_id: looked.hit.id }) : fail('format_brush_inactive')
  }

  if (command === 'insert_icon' || command === 'insert_link' || command === 'insert_image') {
    if (!caps.mindMapV2) return fail('unsupported_for_type')
    const looked = hitOrLookupError(params)
    if (!looked.ok) return fail(looked.error, looked.message)
    const hit = looked.hit
    if (command === 'insert_icon') {
      const icon = str(params, 'icon', 'text')
      store.setMindMapNodeIcon(hit.id, icon)
      return ok({ node_id: hit.id, icon })
    }
    if (command === 'insert_link') {
      const href = str(params, 'href', 'url', 'text')
      if (!href) return fail('missing_url')
      const applied = store.setMindMapNodeHref(hit.id, href)
      return applied ? ok({ node_id: hit.id, href }) : fail('link_invalid')
    }
    const imageUrl = str(params, 'url', 'image_url', 'text')
    if (!imageUrl) return fail('missing_url')
    const applied = store.setMindMapNodeImage(hit.id, imageUrl)
    return applied ? ok({ node_id: hit.id, url: imageUrl }) : fail('image_invalid')
  }

  if (command === 'insert_formula') {
    const looked = hitOrLookupError(params)
    const latex = str(params, 'latex', 'text')
    if (!looked.ok) return fail(looked.error, looked.message)
    if (!latex) return fail('missing_text')
    const hit = looked.hit
    const snippet = latex.startsWith('$') ? latex : `$${latex}$`
    const node = store.data?.nodes?.find((item) => item.id === hit.id)
    const base = String(node?.text ?? '')
    const nextText =
      store.type && shouldReplaceLabelWithMathInsert(store.type, hit.id, base)
        ? snippet
        : joinLabelAndMathSnippet(base, snippet)
    store.updateNode(hit.id, { text: nextText })
    return ok({ node_id: hit.id, text: nextText })
  }

  if (command === 'insert_summary') {
    if (!caps.mindMapV2) return fail('unsupported_for_type')
    const hits = resolveWorkbuddyNodes(params)
    if (hits.length) store.selectNodes(hits.map((hit) => hit.id))
    const inserted = store.insertMindMapSummary(str(params, 'text') || '概要')
    return inserted ? ok() : fail('summary_need_siblings')
  }

  if (command === 'delete_summary') {
    if (!caps.mindMapV2) return fail('unsupported_for_type')
    const looked = hitOrLookupError(params)
    if (!looked.ok) return fail(looked.error, looked.message)
    const hit = looked.hit
    const node = store.data?.nodes?.find((item) => item.id === hit.id)
    if (!isMindMapSummaryNodeId(hit.id) && !isMindMapSummaryNode(node)) {
      return fail('not_a_summary')
    }
    const removed = store.removeMindMapNodes([hit.id])
    return removed > 0 ? ok({ node_id: hit.id }) : fail('summary_delete_rejected')
  }

  if (command === 'clear_adornments') {
    if (!caps.mindMapV2) return fail('unsupported_for_type')
    const hits = resolveWorkbuddyNodes(params)
    if (!hits.length) return fail('node_not_found')
    const cleared = store.clearMindMapNodeAdornments(hits.map((hit) => hit.id))
    return ok({ cleared, node_ids: hits.map((hit) => hit.id) })
  }

  if (command === 'insert_association') {
    if (!isMindMapDiagramType(store.type)) return fail('unsupported_for_type')
    const fromLooked = hitOrLookupError({
      node: params.from ?? params.node,
      node_id: params.from_id,
    })
    const toLooked = hitOrLookupError({
      node: params.to ?? params.target,
      node_id: params.to_id ?? params.target_id,
    })
    if (!fromLooked.ok || !toLooked.ok) return fail('need_two_nodes')
    const from = fromLooked.hit
    const to = toLooked.hit
    const nodes = store.data?.nodes ?? []
    const connections = store.data?.connections ?? []
    const sourceNode = nodes.find((node) => node.id === from.id)
    const targetNode = nodes.find((node) => node.id === to.id)
    if (!sourceNode || !targetNode) return fail('node_not_found')
    const extra = {
      edgeType: MIND_MAP_ASSOCIATION_EDGE_TYPE,
      style: { strokeColor: '#64748b', strokeWidth: 2, strokeDasharray: '6 4' },
      ...computeMindMapAssociationHandles(sourceNode, targetNode, { nodes, connections }),
    }
    const created = store.addConnection(from.id, to.id, str(params, 'label'), extra)
    return created ? ok({ connection_id: created }) : fail('association_rejected')
  }

  if (
    command === 'add_relationship' ||
    command === 'update_relationship' ||
    command === 'delete_relationship'
  ) {
    if (store.type !== 'concept_map') return fail('unsupported_for_type')
    if (command === 'add_relationship') {
      const fromLooked = hitOrLookupError({ node: params.from, node_id: params.from_id })
      const toLooked = hitOrLookupError({ node: params.to, node_id: params.to_id })
      if (!fromLooked.ok || !toLooked.ok) return fail('need_two_nodes')
      const label =
        str(params, 'label', 'text') ||
        String(i18n.global.t('canvas.diagram.relationshipPlaceholder'))
      const created = store.addConnection(fromLooked.hit.id, toLooked.hit.id, label)
      return created ? ok({ connection_id: created }) : fail('relationship_rejected')
    }
    const connectionId = str(params, 'connection_id', 'id')
    const from = resolveWorkbuddyNode({ node: params.from, node_id: params.from_id })
    const to = resolveWorkbuddyNode({ node: params.to, node_id: params.to_id })
    const rows = conceptMapRelationshipsFromCanvas(
      store.data?.nodes ?? [],
      store.data?.connections ?? []
    )
    const matched = rows.find((row) => {
      if (connectionId && row.phrase_id === connectionId) {
        return true
      }
      if (!from || !to) return false
      return (
        (row.from_id === from.id && row.to_id === to.id) ||
        (row.from_id === to.id && row.to_id === from.id)
      )
    })
    if (!matched?.phrase_id) return fail('relationship_not_found')
    if (command === 'delete_relationship') {
      const removed = store.removeNode(matched.phrase_id)
      return removed ? ok({ node_id: matched.phrase_id }) : fail('relationship_rejected')
    }
    const label = str(params, 'label', 'text')
    if (!label) return fail('missing_text')
    store.updateNode(matched.phrase_id, { text: label })
    return ok({ node_id: matched.phrase_id, label })
  }

  if (command === 'outline_edit') {
    const looked = hitOrLookupError(params)
    const text = str(params, 'new_text', 'text')
    if (!looked.ok) return fail(looked.error, looked.message)
    if (!text) return fail('missing_text')
    if (!caps.outline) return fail('unsupported_for_type')
    store.updateNode(looked.hit.id, { text })
    return ok({ node_id: looked.hit.id })
  }

  if (command === 'set_numbering_prefix' || command === 'set_numbering_nested') {
    if (!isMindMapDiagramType(store.type)) return fail('unsupported_for_type')
    if (command === 'set_numbering_prefix') {
      const prefix = str(params, 'prefix', 'style')
      if (!isMindMapNumberingGlyphStyle(prefix)) return fail('invalid_prefix')
      store.setMindMapBranchNumberingPrefix(prefix)
      return ok({ prefix })
    }
    const nested = str(params, 'nested', 'style')
    if (!isMindMapNumberingNestedStyle(nested)) return fail('invalid_nested')
    store.setMindMapBranchNumberingNested(nested)
    return ok({ nested })
  }

  if (command === 'set_appearance') {
    if (!caps.mindMapFormat) return fail('unsupported_for_type')
    const themeId = str(params, 'theme', 'theme_id') as MindMapThemeId
    const diagramStyleId = str(params, 'diagram_style', 'style') as MindMapDiagramStyleId
    if (!themeId) return fail('missing_theme')
    store.applyMindMapAppearance({
      themeId,
      diagramStyleId: diagramStyleId || ('classic' as MindMapDiagramStyleId),
    })
    return ok({ theme: themeId, diagram_style: diagramStyleId || 'classic' })
  }

  if (
    command === 'set_text_style' ||
    command === 'set_node_shape' ||
    command === 'set_follow_node'
  ) {
    if (command === 'set_follow_node') {
      setFollowNodeStyleToolbar(params.enabled !== false)
      return ok({ follow: params.enabled !== false })
    }
    const looked = hitOrLookupError(params)
    if (!looked.ok) return fail(looked.error, looked.message)
    const hit = looked.hit
    const node = store.data?.nodes?.find((item) => item.id === hit.id)
    if (!node) return fail('node_not_found')
    if (command === 'set_node_shape') {
      const shape = str(params, 'shape') as NodeShape
      if (!NODE_SHAPES.has(shape)) return fail('invalid_shape')
      store.updateNode(hit.id, { style: { ...(node.style || {}), nodeShape: shape } })
      return ok({ node_id: hit.id, shape })
    }
    const style = { ...(node.style || {}) }
    if (params.bold === true) style.fontWeight = 'bold'
    if (params.bold === false) style.fontWeight = 'normal'
    if (params.italic === true) style.fontStyle = 'italic'
    if (params.italic === false) style.fontStyle = 'normal'
    const align = str(params, 'align')
    if (align === 'left' || align === 'center' || align === 'right') style.textAlign = align
    store.updateNode(hit.id, { style })
    return ok({ node_id: hit.id, style })
  }

  if (command === 'insert_line_break') {
    const looked = hitOrLookupError(params)
    if (!looked.ok) return fail(looked.error, looked.message)
    store.selectNodes([looked.hit.id])
    eventBus.emit('node_editor:insert_line_break', { nodeId: looked.hit.id })
    return ok({ node_id: looked.hit.id })
  }

  if (command === 'classroom_start') {
    if (!caps.mindClassroom) return fail('unsupported_for_type')
    requestClassroomStart(params.reuse !== false)
    return ok()
  }
  if (command === 'classroom_next') {
    requestClassroomNext()
    return ok()
  }
  if (command === 'classroom_prev') {
    requestClassroomPrev()
    return ok()
  }
  if (command === 'classroom_pause') {
    requestClassroomTogglePause()
    return ok()
  }
  if (command === 'classroom_stop') {
    requestClassroomStop()
    return ok()
  }
  if (command === 'classroom_restart') {
    requestClassroomRestart()
    return ok()
  }

  if (command === 'share_link' || command === 'share_email') {
    eventBus.emit('canvas:share_requested', {})
    return ok({ mode: command === 'share_email' ? 'email' : 'link' })
  }
  if (command === 'share_seminar') {
    eventBus.emit('canvas:share_seminar_requested', {})
    return ok()
  }

  if (command === 'presentation_next') {
    eventBus.emit('presentation:next_requested', {})
    return ok()
  }
  if (command === 'presentation_prev') {
    eventBus.emit('presentation:prev_requested', {})
    return ok()
  }
  if (command === 'presentation_exit' || command === 'exit_presentation') {
    eventBus.emit('presentation:exit_requested', {})
    return ok()
  }

  if (command === 'import_spec') {
    const spec = params.spec
    if (!spec || typeof spec !== 'object' || Array.isArray(spec)) return fail('missing_spec')
    const mismatchKey = conceptMapCanvasImportMismatchKey(
      (spec as Record<string, unknown>).type,
      store.type
    )
    if (mismatchKey) return fail('import_rejected', mismatchKey)
    const loaded = loadImportedDiagramSpec(spec as Record<string, unknown>)
    return loaded ? ok() : fail('import_rejected')
  }

  if (command === 'import_mg') {
    const encoded = str(params, 'mg_base64', 'base64')
    if (!encoded) return fail('missing_mg')
    const buffer = decodeBase64Buffer(encoded)
    if (!buffer) return fail('invalid_mg')
    try {
      const jsonText = await decodeMgFileToJsonText(buffer)
      const parsed: unknown = JSON.parse(jsonText)
      if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return fail('invalid_mg')
      const mismatchKey = conceptMapCanvasImportMismatchKey(
        (parsed as Record<string, unknown>).type,
        store.type
      )
      if (mismatchKey) return fail('import_rejected', mismatchKey)
      const loaded = loadImportedDiagramSpec(parsed as Record<string, unknown>)
      return loaded ? ok() : fail('import_rejected')
    } catch {
      return fail('invalid_mg')
    }
  }

  if (command === 'set_knowledge_folder') {
    const diagramId = useSavedDiagramsStore().activeDiagramId
    if (!diagramId) return fail('need_save')
    const raw = params.package_id ?? params.folder_id
    const packageId = raw === null || raw === '' ? null : Number(raw)
    if (packageId !== null && !Number.isFinite(packageId)) return fail('invalid_folder')
    await apiRequestJson(`/api/diagrams/${diagramId}/knowledge-package`, {
      method: 'PUT',
      body: JSON.stringify({ package_id: packageId }),
    })
    return ok({ package_id: packageId })
  }

  if (
    command === 'doc_generate_text' ||
    command === 'document_summary_text' ||
    command === 'web_generate'
  ) {
    if (!caps.docGenerate) return fail('unsupported_for_type')
    const requested = command === 'web_generate' ? 'web' : 'doc'
    const sourceLock = peekDiagramSourceLock()
    if (sourceLock.isLocked(requested)) {
      sourceLock.notifyLocked()
      return fail('source_locked', sourceLock.lockMessage)
    }
    useMindMapSideToolbarState().openTool('document_summary')
    if (command === 'web_generate') {
      const url = str(params, 'url', 'text')
      if (!url) return fail('missing_url')
      eventBus.emit('mindmap:doc_summary_tab', { tab: 'web' })
      eventBus.emit('mindmap:doc_summary_voice_requested', { kind: 'web', url })
      return ok({ url })
    }
    const text = str(params, 'text')
    if (!text) return fail('missing_text')
    eventBus.emit('mindmap:doc_summary_tab', { tab: 'file' })
    eventBus.emit('mindmap:doc_summary_voice_requested', { kind: 'paste', text })
    return ok()
  }

  if (command === 'teach_students') {
    eventBus.emit('panel:open_requested', { panel: 'mindmate', source: 'workbuddy' })
    requestCanvasSuggestion(str(params, 'text') || '请用这张导图给学生讲一遍')
    return ok()
  }

  if (command === 'concept_generate') {
    if (!caps.conceptGenerate) return fail('unsupported_for_type')
    eventBus.emit('diagram:auto_complete_requested', { source: 'workbuddy' })
    return ok()
  }

  return null
}
