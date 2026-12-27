/**
 * Diagram Types - Type definitions for MindGraph diagrams
 */

/** Persisted diagram record id (UUID string from the API). */
export type DiagramId = string

export type DiagramType =
  | 'circle_map'
  | 'bubble_map'
  | 'double_bubble_map'
  | 'tree_map'
  | 'brace_map'
  | 'flow_map'
  | 'multi_flow_map'
  | 'bridge_map'
  | 'concept_map'
  | 'mindmap'
  | 'mind_map'
  | 'diagram'

export type NodeType =
  | 'topic'
  | 'child'
  | 'bubble'
  | 'branch'
  | 'center'
  | 'left'
  | 'right'
  | 'boundary' // Circle map outer boundary ring
  | 'flow' // Flow map step node
  | 'flowSubstep' // Flow map substep node
  | 'brace' // Brace map part node
  | 'label' // Classification dimension label
  | 'summary' // Mind-map v2 sibling-range summary topic
  | 'whole' // Brace-map whole node
  | 'event' // Multi-flow event node
  | 'linking_phrase' // Concept map shared linking phrase node (bipartite model)

export interface NodeStyle {
  backgroundColor?: string
  borderColor?: string
  textColor?: string
  fontSize?: number
  fontFamily?: string
  fontWeight?: 'normal' | 'bold'
  fontStyle?: 'normal' | 'italic'
  textDecoration?: 'none' | 'underline' | 'line-through' | 'underline line-through'
  textAlign?: 'left' | 'center' | 'right'
  borderWidth?: number
  borderStyle?: 'solid' | 'dashed' | 'dotted' | 'double' | 'dash-dot' | 'dash-dot-dot'
  borderRadius?: number
  /** Mind-map node silhouette: rounded | rectangle | oval | underline */
  nodeShape?: 'rounded' | 'rectangle' | 'oval' | 'underline'
  /** Rainbow L2+ left identity bar (px). 0 clears a previous bar. */
  accentBarWidth?: number
  accentBarColor?: string
  width?: number
  height?: number
  size?: number // Uniform size for perfect circles (diameter)
  minWidth?: number // Minimum width (for multi-flow map visual balance)
  noWrap?: boolean // Prevent text wrapping in circle/bubble nodes
}

export interface Position {
  x: number
  y: number
}

// Base node interface - flat structure with child IDs
export interface DiagramNode {
  id: string
  text: string
  /** Smaller second line. Absent means the single-language layout. */
  textSecondary?: string
  type: NodeType
  position?: Position
  style?: NodeStyle
  childIds?: string[] // Child node IDs for flat storage
  parentId?: string
  data?: Record<string, unknown> // Custom data for specific diagram types
}

// Hierarchical node for tree operations - children are actual nodes
export interface HierarchicalNode extends Omit<DiagramNode, 'childIds'> {
  children?: HierarchicalNode[]
}

// Extended node type for tree layout operations with positions
export interface LayoutNode extends HierarchicalNode {
  x?: number
  y?: number
  children?: LayoutNode[]
}

export interface Connection {
  id: string
  source: string
  target: string
  label?: string
  edgeType?: string // Optional edge type override (e.g., 'step', 'tree', 'straight')
  sourcePosition?: 'top' | 'bottom' | 'left' | 'right' // Handle position on source node
  targetPosition?: 'top' | 'bottom' | 'left' | 'right' // Handle position on target node
  sourceHandle?: string // Specific handle ID on source node
  targetHandle?: string // Specific handle ID on target node
  style?: {
    strokeColor?: string
    strokeWidth?: number
    strokeDasharray?: string
  }
  /** Concept map: unified arrowhead state. Cycle: none → clicked-side → other-side → both → none */
  arrowheadDirection?: 'none' | 'source' | 'target' | 'both'
  /** When true, arrowheadDirection was manually set by the user and won't auto-update on node move */
  arrowheadLocked?: boolean
  /** When true, explicit sourceHandle/targetHandle are preserved instead of recomputed by angle heuristics */
  handlesLocked?: boolean
  /** Concept map: direct concept-to-concept edge without any linking phrase node or inline label */
  noLinkingPhrase?: boolean
  /**
   * Concept map: when this connection was created by dragging from a relationship label,
   * stores the id of that parent relationship edge so `CurvedEdge` can route the bezier
   * path visually from the parent label position instead of the anchor node handle.
   */
  linkedFromConnectionId?: string
  /**
   * Mind-map association: apex offset from the endpoint midpoint (flow coords).
   * The curve passes through midpoint + offset.
   */
  curveOffset?: { x: number; y: number }
}

/** Styles keyed by stable mind-map path (`topic`, `r/0`, `l/1/2`, …). */
export type MindMapCanvasStylesByPath = Record<string, NodeStyle>

export interface MindMapCanvasLegacyBucket {
  node_styles_by_path?: MindMapCanvasStylesByPath
}

export interface MindMapCanvasV2Bucket {
  node_styles_by_path?: MindMapCanvasStylesByPath
  theme?: string
  /** Persisted with v2 only — cleared from live data on classic canvas. */
  diagram_style?: string
  collapsed_paths?: string[]
  branch_numbering?: boolean
  branch_numbering_prefix?: string
  branch_numbering_nested?: string
  /** Diagram-wide v2 layout knobs. Classic canvas does not keep this. */
  layout?: Record<string, number>
}

/** Independent visual state for classic vs new mind-map canvas. */
export interface MindMapCanvasStyleBuckets {
  legacy?: MindMapCanvasLegacyBucket
  v2?: MindMapCanvasV2Bucket
}

/** Nested topics attached to a mind-map summary (not part of the main tree). */
export interface MindMapSummaryChildSpec {
  text: string
  textSecondary?: string
  children?: MindMapSummaryChildSpec[]
}

/** Brace chrome drawn around the covered sibling range. */
export type MindMapSummaryKind = 'brace' | 'bracket' | 'paren'

/** Stroke pattern for the summary brace, range box, and connector. */
export type MindMapSummaryLineStyle = 'solid' | 'dashed' | 'dotted'

/** XMind-style 概要: brace over consecutive siblings plus a summary topic. */
export interface MindMapSummarySpec {
  id: string
  text: string
  textSecondary?: string
  coveredPaths: string[]
  children?: MindMapSummaryChildSpec[]
  kind?: MindMapSummaryKind
  lineStyle?: MindMapSummaryLineStyle
  strokeColor?: string
  strokeWidth?: number
}

export type MindMapSummaryChromePatch = {
  kind?: MindMapSummaryKind
  lineStyle?: MindMapSummaryLineStyle
  strokeColor?: string
  strokeWidth?: number
}

/** Path-keyed icon / link / image that survives topic+children rebuilds. */
export interface MindMapNodeAdornment {
  icon?: string
  href?: string
  imageUrl?: string
}

export type MindMapAdornmentsByPath = Record<string, MindMapNodeAdornment>

export interface DiagramLanguages {
  primary: string
  secondary: string
}

export interface DiagramData {
  type: DiagramType
  nodes: DiagramNode[]
  connections: Connection[]
  /** File language pair for a bilingual diagram. Display follows this, not the chrome toggle. */
  languages?: DiagramLanguages
  /** Concept map (standard mode): guiding question persisted with the diagram */
  focus_question?: string
  metadata?: {
    title?: string
    description?: string
    createdAt?: string
    updatedAt?: string
  }
  /** Per-node custom style overrides (persisted across sessions) */
  _node_styles?: Record<string, NodeStyle>
  /** Active mind-map color theme (new nodes inherit this instead of default rainbow) */
  _mindmap_theme?: string
  /** Mind map node shape combo preset (topic + branch depth shapes) */
  _mindmap_diagram_style?: string
  /** V2: show computed un-editable branch number prefixes */
  _mindmap_branch_numbering?: boolean
  /** V2: L1 prefix glyph style */
  _mindmap_branch_numbering_prefix?: string
  /** V2: L2+ nested style (`outline` or a glyph id) */
  _mindmap_branch_numbering_nested?: string
  /** Mind map: stable path keys of branches with collapsed subtrees */
  _collapsed_paths?: string[]
  /** Mind map: per-canvas-mode style snapshots (classic vs new canvas) */
  _mindmap_canvas?: MindMapCanvasStyleBuckets
  /** Mind map v2: diagram-wide wrap, padding, gaps, and connector stroke */
  _mindmap_layout?: Record<string, number>
  /** Thinking map: diagram-wide wrap, gaps, and related layout knobs */
  _diagram_layout?: Record<string, number>
  /** Mind map v2: XMind-style summary braces (sibling ranges) */
  _mindmap_summaries?: MindMapSummarySpec[]
  /** Mind map v2: icon / link / image keyed by stable path */
  _mindmap_adornments?: MindMapAdornmentsByPath
  /** Custom positions set by user dragging (distinct from auto-layout) */
  _customPositions?: Record<string, Position>
  /**
   * Untouched LLM generation credit for PNG watermark (model + audience).
   * Cleared on the first user edit.
   */
  _llm_export_attribution?: { model: string; level: string }
  /** Index signature for dynamic property access (e.g., 'attributes', 'steps', etc.) */
  [key: string]: unknown
}

export interface HistoryEntry {
  data: DiagramData
  timestamp: number
  action: string
}

export interface DiagramSession {
  sessionId: string
  type: DiagramType
  data: DiagramData
  createdAt: string
  updatedAt: string
}

/**
 * DiagramSpec is an alias for DiagramData, used in operations/history
 * for compatibility with legacy code patterns.
 */
export type DiagramSpec = DiagramData

/** Tools available in browser fullscreen presentation mode */
export type PresentationToolId = 'laser' | 'spotlight' | 'highlighter' | 'pen' | 'timer'

/** Mind map presentation rail tools */
export type MindMapPresentationToolId =
  'pointer' | 'hand' | 'laser' | 'highlighter' | 'pen' | 'spotlight' | 'timer' | 'slides'

/** Tools with an inline parameter panel; clicking again returns to pointer. */
export const MIND_MAP_PRESENTATION_EXPANDABLE_TOOLS = [
  'laser',
  'highlighter',
  'pen',
  'spotlight',
] as const satisfies readonly MindMapPresentationToolId[]

/** Freehand strokes in presentation highlighter mode (Vue Flow coordinates). */
export interface PresentationHighlightStroke {
  points: { x: number; y: number }[]
  /** SVG stroke color (e.g. rgba) */
  color: string
  /**
   * Pointer scale from presentation store when the stroke started (highlighter vs pen are independent).
   * Omitted on legacy strokes: renderer falls back to current tool props.
   */
  pointerScale?: number
  /**
   * Role factor when the stroke started (e.g. 1.42 highlighter vs 1 pen).
   * Omitted on legacy strokes: renderer falls back to current tool props.
   */
  strokeRoleScale?: number
  /** Tool used when the stroke was drawn; legacy strokes infer from strokeRoleScale. */
  strokeTool?: 'pen' | 'highlighter'
}
