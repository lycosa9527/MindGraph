/**
 * Which ribbon tools a diagram type may show.
 * Mind-map v2 layout, numbering, and path tools stay off for every other type.
 * Thinking maps and concept maps share the mind-map tab strip. Mind-map-only
 * layout, numbering, and path tools stay off.
 */
import { isTeacherOffline } from '@/teacher/runtime'

const THINKING_MAP_TYPES = new Set([
  'circle_map',
  'bubble_map',
  'double_bubble_map',
  'tree_map',
  'brace_map',
  'flow_map',
  'multi_flow_map',
  'bridge_map',
])

export type DiagramRibbonCapabilities = {
  /** Child / sibling mutations. Classic and new mind maps. */
  mindMapTree: boolean
  /** Structure, numbering, summaries, adornments, subgraph, outline. */
  mindMapV2: boolean
  /** Diagram-wide layout knobs. Mind-map v2 and the eight thinking maps. */
  advancedLayout: boolean
  /** Node style, text style, appearance, and follow-node. */
  mindMapFormat: boolean
  /** Eight thinking maps (not concept maps, not mind maps). */
  thinkingMapChrome: boolean
  flowOrientation: boolean
  /** Substep row/stack structure switch (flow map only). */
  flowSubstepArrangement: boolean
  conceptMap: boolean
  waterfall: boolean
  oneSentence: boolean
  topicGenerate: boolean
  conceptGenerate: boolean
  /** Node explain. Mind maps, thinking maps, and concept maps. */
  explain: boolean
  /** Mind classroom. Mind maps, thinking maps, and concept maps. */
  mindClassroom: boolean
  /** File / web / voice summary. Mind-map v2 only. */
  docGenerate: boolean
  /** Three-mode blanking panel. Mind-map v2, thinking maps, and concept maps. */
  learningSheetPanel: boolean
  /** 层级大纲. Mind-map v2 and the eight thinking maps. */
  outline: boolean
  /** Status-bar hand-gesture guide. Mind-map v2 and the eight thinking maps. */
  gestureGuide: boolean
  /** AI subgraph. Mind-map v2, concept maps, tree maps, and brace maps. */
  subgraph: boolean
  /** PNG / SVG / PDF / .mg. Mind-map v2 keeps its shorter menu. */
  standardExport: boolean
  /** 节点轮播. Mind-map v2, double-bubble, flow, tree, and brace maps. */
  nodeCarousel: boolean
}

const MIND_MAP_TYPES = new Set(['mindmap', 'mind_map'])

/** Thinking maps whose AI tab and node toolbar keep 智能生成子图. */
const AI_SUBGRAPH_THINKING_MAP_TYPES = new Set(['tree_map', 'brace_map'])

export function isMindMapDiagramType(type: string | null | undefined): boolean {
  return typeof type === 'string' && MIND_MAP_TYPES.has(type)
}

export function isThinkingMapDiagramType(type: string | null | undefined): boolean {
  return typeof type === 'string' && THINKING_MAP_TYPES.has(type)
}

/** Mind-map v2, the eight thinking maps, and concept maps use the tab canvas. */
export function isDiagramRibbonFamily(
  type: string | null | undefined,
  mindMapV2: boolean
): boolean {
  const caps = diagramRibbonCapabilities(type, mindMapV2)
  return caps.mindMapV2 || caps.thinkingMapChrome || caps.conceptMap
}

export function diagramRibbonCapabilities(
  type: string | null | undefined,
  mindMapV2: boolean
): DiagramRibbonCapabilities {
  const mindMap = isMindMapDiagramType(type)
  const thinkingMap = isThinkingMapDiagramType(type)
  const v2 = mindMap && mindMapV2
  const conceptMap = type === 'concept_map'
  const caps: DiagramRibbonCapabilities = {
    mindMapTree: mindMap,
    mindMapV2: v2,
    advancedLayout: v2 || thinkingMap,
    mindMapFormat: v2 || thinkingMap || conceptMap,
    thinkingMapChrome: thinkingMap,
    flowOrientation: type === 'flow_map',
    flowSubstepArrangement: type === 'flow_map',
    conceptMap,
    waterfall: true,
    oneSentence: true,
    topicGenerate: true,
    conceptGenerate: conceptMap,
    explain: mindMap || thinkingMap || conceptMap,
    mindClassroom: mindMap || thinkingMap || conceptMap,
    docGenerate: v2,
    learningSheetPanel: v2 || thinkingMap || conceptMap,
    outline: v2 || thinkingMap,
    gestureGuide: v2 || thinkingMap,
    subgraph:
      v2 || conceptMap || (typeof type === 'string' && AI_SUBGRAPH_THINKING_MAP_TYPES.has(type)),
    standardExport: !v2,
    nodeCarousel:
      v2 ||
      type === 'double_bubble_map' ||
      type === 'flow_map' ||
      type === 'tree_map' ||
      type === 'brace_map',
  }
  if (!isTeacherOffline()) {
    return caps
  }
  return {
    ...caps,
    oneSentence: false,
    topicGenerate: false,
    conceptGenerate: false,
    explain: false,
    docGenerate: false,
    subgraph: false,
    waterfall: false,
    learningSheetPanel: false,
    mindClassroom: false,
  }
}
