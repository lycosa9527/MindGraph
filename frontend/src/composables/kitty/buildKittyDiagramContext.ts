/**
 * Build Voice/Kitty WebSocket context from the diagram store (session_context parity).
 */
import { isThinkingMapDiagramType } from '@/canvas-ribbon/diagramRibbonCapabilities'
import { buildDiagramData } from '@/composables/aiBrainstorm/diagramDataBuilder'
import {
  buildKittyChildren,
  buildKittyClickWheelNodes,
  kittyNodeDisplayText,
} from '@/composables/kitty/kittyDiagramChildren'
import { getDiagramWriteLockHolder } from '@/composables/kitty/useDiagramWriteLock'
import type { KittyAgentContext } from '@/composables/kitty/useKittyAgent'
import { resolveMindMapAudienceInstructions } from '@/composables/mindMap/audience/aiContentLevelInstructions'
import { useAiContentLevelStore } from '@/stores/aiContentLevel'
import { type DiagramSession, useDiagramStore } from '@/stores/diagram'
import { useLLMResultsStore } from '@/stores/llmResults'
import { useSavedDiagramsStore } from '@/stores/savedDiagrams'
import { useUIStore } from '@/stores/ui'
import type { DiagramType } from '@/types'
import { attachMindMapLiveSpecExtras, isMindMapDiagramType } from '@/utils/mindMapLiveSpecExtras'

/** Kitty writes in the account's output language (registry code, e.g. `zh-hant`, `ja`). */
export function kittyOutputLanguage(): string {
  return String(useUIStore().promptLanguage || 'zh')
}

export {
  buildKittyChildren,
  resolveKittyChildNodeId,
} from '@/composables/kitty/kittyDiagramChildren'

type VoiceContextNode = {
  id: string
  text?: string
  type?: string
  data?: Record<string, unknown>
}

function nodeDisplayText(node: VoiceContextNode): string {
  return kittyNodeDisplayText(node)
}

export function buildKittyDiagramContext(
  diagramStore: DiagramSession | ReturnType<typeof useDiagramStore>,
  activePanel: string,
  options?: { oneSentencePhase?: 'create' | 'edit' }
): KittyAgentContext {
  const savedDiagramsStore = useSavedDiagramsStore()
  const dt = (diagramStore.type ?? 'circle_map') as DiagramType
  const data = diagramStore.data
  const nodes = data?.nodes ?? []
  const vueNodes = nodes.map((n) => ({
    id: n.id,
    text: nodeDisplayText(n),
    type: n.type,
  }))
  const base = buildDiagramData(dt, vueNodes, {
    connections: data?.connections,
    focusQuestionFromSpec:
      typeof data?.focus_question === 'string' ? data.focus_question : undefined,
  })
  // Mind map: prefer connection-order wheel list so branch_index matches canvas.
  const children =
    dt === 'mindmap' || dt === 'mind_map'
      ? buildKittyClickWheelNodes(dt, nodes, data?.connections ?? []).map((n) => ({
          id: n.id,
          index: n.index,
          text: n.text,
        }))
      : buildKittyChildren(dt, nodes)
  // Pinia nodes/connections are the live SoT for Hub + live_context recovery.
  // Flat children[] remains for Kitty indexing / Omni prompts only.
  const diagram_data: Record<string, unknown> = {
    ...base,
    diagram_type: dt,
    children,
    nodes: nodes.map((n) => ({ ...n })),
    connections: (data?.connections ?? []).map((c) => ({ ...c })),
    selected_nodes: [...diagramStore.selectedNodes],
  }
  // loadFromSpec rebuilds mindmaps from text; visuals need top-level extras.
  if (isMindMapDiagramType(dt) && data) {
    attachMindMapLiveSpecExtras(diagram_data, data as Record<string, unknown>)
  } else if (isThinkingMapDiagramType(dt) && data?._diagram_layout) {
    diagram_data._diagram_layout = data._diagram_layout
  }
  if (dt === 'concept_map' && data?.connections?.length) {
    const textById = new Map(nodes.map((n) => [n.id, nodeDisplayText(n)]))
    diagram_data.relationships = data.connections.map((c) => ({
      from: textById.get(c.source) ?? c.source,
      to: textById.get(c.target) ?? c.target,
      label: typeof c.label === 'string' ? c.label : '',
    }))
  }
  if (typeof data?.focus_question === 'string' && data.focus_question.length > 0) {
    diagram_data.focus_question = data.focus_question
  }
  const displayTitle = String(diagramStore.effectiveTitle ?? diagramStore.title ?? '').trim()
  const selectedLlmModel = useLLMResultsStore().canvasModelChoice
  const audienceInstructions = isMindMapDiagramType(dt)
    ? resolveMindMapAudienceInstructions(kittyOutputLanguage())
    : undefined
  const contentLevel = useAiContentLevelStore().level

  return {
    diagram_type: dt,
    active_panel: activePanel,
    selected_nodes: [...diagramStore.selectedNodes],
    diagram_data,
    diagram_library_id: savedDiagramsStore.activeDiagramId ?? null,
    diagram_display_title: displayTitle,
    interaction_language: kittyOutputLanguage(),
    one_sentence_phase: options?.oneSentencePhase,
    diagram_write_lock: { holder: getDiagramWriteLockHolder() },
    selected_llm_model: selectedLlmModel,
    ai_content_level: contentLevel,
    ...(audienceInstructions ? { audience_instructions: audienceInstructions } : {}),
  }
}

/**
 * Voice session context when Kitty is opened from the mobile hub (no canvas / diagram task).
 */
export function buildStandaloneKittyLandingContext(): KittyAgentContext {
  return {
    diagram_type: 'circle_map',
    active_panel: 'none',
    selected_nodes: [],
    diagram_data: {
      diagram_type: 'circle_map',
      children: [],
      center: { text: '' },
    },
    diagram_library_id: null,
    diagram_display_title: '',
    interaction_language: kittyOutputLanguage(),
    selected_llm_model: useLLMResultsStore().canvasModelChoice,
  }
}

/**
 * Prefer the live diagram in Pinia (e.g. after mobile canvas → Kitty hub); otherwise hub landing stub.
 */
export function buildKittyContextPreferStore(activePanel = 'none'): KittyAgentContext {
  const diagramStore = useDiagramStore()
  if (diagramStore.type != null && diagramStore.data != null) {
    return buildKittyDiagramContext(diagramStore, activePanel)
  }
  return buildStandaloneKittyLandingContext()
}
