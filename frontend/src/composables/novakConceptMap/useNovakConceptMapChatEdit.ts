/**
 * Conversational incremental editor client for Novak hierarchical concept maps.
 *
 * Calls `POST /api/novak-concept-map/chat-edit` with the live Canvas Persist Spec,
 * measured DOM dimensions, active selection, and recent chat history. Applies
 * returned mutations with undo history snapshots, active `_mindmap_theme` preservation,
 * post-measure added-node overlap clearance, and smooth viewport framing.
 */
import type { NodeDimensionsMap } from '@/composables/diagrams/conceptMapHandles'
import { canvasRunModel } from '@/config/canvasLlmMenu'
import { applyThemeToConceptMapSpec } from '@/config/novakConceptMapStyle'
import type { LocaleCode } from '@/i18n/locales'
import { translateForUiLocale } from '@/i18n/translateForUiLocale'
import type { DiagramSession } from '@/stores/diagram'
import type { OneSentenceClarifyChoice } from '@/stores/oneSentence'
import type { DiagramNode } from '@/types'
import { authFetch } from '@/utils/api'

export interface NovakChatHistoryTurn {
  role: string
  content: string
}

export interface NovakChatEditSummary {
  added_node_ids: string[]
  deleted_node_ids: string[]
  updated_node_ids: string[]
  added_connection_ids: string[]
  deleted_connection_ids: string[]
  expanded_anchor_id?: string | null
  applied_ops?: string[]
  warnings?: string[]
}

export interface NovakChatEditOutcome {
  ok: boolean
  mutated: boolean
  reply: string
  summary?: NovakChatEditSummary
  clarifyChoices: OneSentenceClarifyChoice[]
}

interface LocalMeasuredBox {
  id: string
  x: number
  y: number
  width: number
  height: number
}

const LOCAL_CLEARANCE_PX = 18

function measureBox(node: DiagramNode, dims?: NodeDimensionsMap): LocalMeasuredBox {
  const m = dims?.[node.id]
  const estW = typeof node.data?.estimatedWidth === 'number' ? node.data.estimatedWidth : undefined
  const estH =
    typeof node.data?.estimatedHeight === 'number' ? node.data.estimatedHeight : undefined
  const isPhrase = node.type === 'linking_phrase'
  return {
    id: node.id,
    x: node.position?.x ?? 0,
    y: node.position?.y ?? 0,
    width: m?.width ?? node.style?.width ?? estW ?? (isPhrase ? 84 : 128),
    height: m?.height ?? node.style?.height ?? estH ?? (isPhrase ? 26 : 42),
  }
}

/**
 * Push ONLY newly added nodes away from any real-DOM overlap against existing
 * canvas nodes or sibling newly added nodes, keeping untouched nodes stationary.
 */
export function resolveLocalAddedNodeOverlaps(
  nodes: DiagramNode[],
  addedNodeIds: readonly string[],
  nodeDimensions?: NodeDimensionsMap
): Array<{ id: string; x: number; y: number }> {
  if (!addedNodeIds.length || nodes.length <= 1) return []
  const addedSet = new Set(addedNodeIds)
  const boxes = nodes.map((node) => measureBox(node, nodeDimensions))
  const origPos = new Map(boxes.map((b) => [b.id, { x: b.x, y: b.y }]))

  for (let pass = 0; pass < 6; pass += 1) {
    let moved = false
    for (const box of boxes) {
      if (!addedSet.has(box.id)) continue
      for (const other of boxes) {
        if (other.id === box.id) continue
        const ox =
          Math.min(box.x + box.width, other.x + other.width) -
          Math.max(box.x, other.x) +
          LOCAL_CLEARANCE_PX
        const oy =
          Math.min(box.y + box.height, other.y + other.height) -
          Math.max(box.y, other.y) +
          LOCAL_CLEARANCE_PX
        if (ox <= 0 || oy <= 0) continue

        moved = true
        const bcx = box.x + box.width / 2
        const bcy = box.y + box.height / 2
        const ocx = other.x + other.width / 2
        const ocy = other.y + other.height / 2
        if (ox <= oy) {
          box.x = Math.round((box.x + (bcx >= ocx ? ox + 3 : -(ox + 3))) * 10) / 10
        } else {
          box.y = Math.round((box.y + (bcy >= ocy ? oy + 3 : -(oy + 3))) * 10) / 10
        }
      }
    }
    if (!moved) break
  }

  const patches: Array<{ id: string; x: number; y: number }> = []
  for (const box of boxes) {
    if (!addedSet.has(box.id)) continue
    const orig = origPos.get(box.id)
    if (!orig) continue
    if (Math.abs(box.x - orig.x) > 0.5 || Math.abs(box.y - orig.y) > 0.5) {
      patches.push({ id: box.id, x: box.x, y: box.y })
    }
  }
  return patches
}

function collectMeasuredDims(
  dims: NodeDimensionsMap | undefined
): Record<string, { width: number; height: number }> {
  const out: Record<string, { width: number; height: number }> = {}
  if (!dims) return out
  for (const [id, box] of Object.entries(dims)) {
    if (box && Number.isFinite(box.width) && Number.isFinite(box.height) && box.width > 0) {
      out[id] = { width: box.width, height: box.height }
    }
  }
  return out
}

function normalizeClarifyChoices(raw: unknown): OneSentenceClarifyChoice[] {
  if (!Array.isArray(raw)) return []
  const list: OneSentenceClarifyChoice[] = []
  for (const item of raw) {
    if (item && typeof item === 'object') {
      const rec = item as Record<string, unknown>
      const label = typeof rec.label === 'string' ? rec.label.trim() : ''
      const idx = typeof rec.index === 'number' && rec.index > 0 ? rec.index : list.length + 1
      if (label) {
        list.push({ index: idx, label })
      }
    } else if (typeof item === 'string' && item.trim()) {
      list.push({ index: list.length + 1, label: item.trim() })
    }
  }
  return list
}

function schedulePostEditLocalClearance(
  diagramStore: DiagramSession,
  addedNodeIds: readonly string[]
): void {
  if (!addedNodeIds.length) return
  const runSweep = () => {
    const nodes = diagramStore.data?.nodes ?? []
    const patches = resolveLocalAddedNodeOverlaps(nodes, addedNodeIds, diagramStore.nodeDimensions)
    for (const patch of patches) {
      diagramStore.updateNodePosition(patch.id, { x: patch.x, y: patch.y })
    }
    diagramStore.viewBus.emit('view:fit_to_canvas_requested', { animate: true })
  }
  if (typeof window !== 'undefined') {
    window.setTimeout(runSweep, 160)
  } else {
    runSweep()
  }
}

export async function executeNovakConceptMapChatEdit(params: {
  instruction: string
  diagramStore: DiagramSession
  history: NovakChatHistoryTurn[]
  language: string
  canvasModelChoice: string
  customLlmEnabled: boolean
  diagramId?: string | null
}): Promise<NovakChatEditOutcome> {
  const {
    instruction,
    diagramStore,
    history,
    language,
    canvasModelChoice,
    customLlmEnabled,
    diagramId,
  } = params

  const data = diagramStore.data
  const liveSpec: Record<string, unknown> = {
    type: 'concept_map',
    topic: data?.topic ?? '',
    focus_question: (data as Record<string, unknown> | null)?.focus_question ?? '',
    _mindmap_theme: data?._mindmap_theme,
    novak_meta: (data as Record<string, unknown> | null)?.novak_meta,
    nodes: data?.nodes ?? [],
    connections: data?.connections ?? [],
  }

  const model = canvasRunModel(canvasModelChoice, customLlmEnabled)
  const response = await authFetch('/api/novak-concept-map/chat-edit', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      instruction,
      spec: liveSpec,
      selected_node_ids: [...diagramStore.selectedNodes],
      selected_connection_id: diagramStore.selectedConnectionId ?? null,
      measured_dims: collectMeasuredDims(diagramStore.nodeDimensions),
      history: history.slice(-6),
      language,
      model,
      ...(diagramId ? { diagram_id: diagramId } : {}),
    }),
  })

  if (!response.ok) {
    const errBody = await response.json().catch(() => ({}))
    const detail =
      typeof (errBody as { detail?: unknown }).detail === 'string'
        ? (errBody as { detail: string }).detail
        : `HTTP ${response.status}`
    return {
      ok: false,
      mutated: false,
      reply: detail,
      clarifyChoices: [],
    }
  }

  const payload = (await response.json()) as {
    success?: boolean
    mutated?: boolean
    reply?: string
    spec?: Record<string, unknown>
    summary?: NovakChatEditSummary
    clarify_choices?: unknown
  }

  const clarifyChoices = normalizeClarifyChoices(payload.clarify_choices)
  const reply =
    typeof payload.reply === 'string' && payload.reply.trim()
      ? payload.reply.trim()
      : translateForUiLocale(
          'conceptMap.novak.chatEditUpdated',
          (language.toLowerCase().startsWith('zh') ? 'zh' : 'en') as LocaleCode
        )

  if (payload.mutated && payload.spec && typeof payload.spec === 'object') {
    const activeTheme = diagramStore.data?._mindmap_theme
    const specToApply = activeTheme
      ? applyThemeToConceptMapSpec(payload.spec, activeTheme)
      : payload.spec

    diagramStore.seedHistoryBaselineIfEmpty('initial')
    const loaded = diagramStore.loadFromSpec(specToApply, 'concept_map', {
      structuralEdit: true,
      emitLoaded: false,
    })
    if (loaded) {
      diagramStore.pushHistory('novak_chat_edit')
      const addedIds = payload.summary?.added_node_ids ?? []
      const deletedIds = payload.summary?.deleted_node_ids ?? []
      if (deletedIds.length > 0 && addedIds.length === 0) {
        diagramStore.clearSelection()
      } else if (addedIds.length > 0) {
        const addedConceptIds = addedIds.filter((id) => {
          const node = diagramStore.data?.nodes?.find((n) => n.id === id)
          return node && node.type !== 'linking_phrase'
        })
        if (addedConceptIds.length > 0) {
          diagramStore.selectNodes(addedConceptIds)
        }
        schedulePostEditLocalClearance(diagramStore, addedIds)
      }
    }
  }

  return {
    ok: payload.success !== false,
    mutated: Boolean(payload.mutated),
    reply,
    summary: payload.summary,
    clarifyChoices,
  }
}
