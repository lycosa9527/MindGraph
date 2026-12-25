import { DEFAULT_CENTER_X } from '@/composables/diagrams/layoutConfig'
import { syncMindMapConnectionStrokeColorsForCanvasMode } from '@/config/mindMapGeometry'
import {
  compactMindMapLayoutOverrides,
  mindMapLayoutFromSpec,
  resolveMindMapLayout,
  sanitizeMindMapLayoutOverrides,
} from '@/config/mindMapLayoutOverrides'
import {
  isRainbowMindMapTheme,
  syncRainbowMindMapConnectionColors,
} from '@/config/mindMapVibrantThemes'
import type { MindMapCanvasMode } from '@/stores/ui'
import type {
  DiagramData,
  DiagramNode,
  MindMapCanvasStyleBuckets,
  MindMapCanvasStylesByPath,
  NodeStyle,
} from '@/types'
import {
  deleteMindMapNumberingLiveFields,
  writeMindMapNumberingLiveFields,
} from '@/utils/mindMapBranchNumbering'
import { isMindMapV2FamilyMode, layoutMindMapCanvasMode } from '@/utils/mindMapCanvasMode'

import { loadMindMapSpec, nodesAndConnectionsToMindMapSpec } from '../specLoader'
import { emitCtxEvent, getMindMapCurveExtents } from './events'
import {
  pruneMindMapCollapsedPaths,
  remapMindMapCollapsedPathsAfterReload,
  remapMindMapNodeIdsAfterReload,
  setMindMapCollapsedPaths,
} from './mindMapCollapse'
import { applyMindMapStylesByPath, collectMindMapStylesByPath } from './mindMapStylePreservation'
import type { DiagramContext } from './types'

function isMindMapType(type: string | null | undefined): boolean {
  return type === 'mindmap' || type === 'mind_map'
}

function ensureMindMapCanvasBuckets(data: DiagramData): MindMapCanvasStyleBuckets {
  if (!data._mindmap_canvas) {
    data._mindmap_canvas = {}
  }
  return data._mindmap_canvas
}

function stylesMapToRecord(map: Map<string, NodeStyle>): MindMapCanvasStylesByPath {
  return Object.fromEntries(map)
}

function stylesRecordToMap(record: MindMapCanvasStylesByPath | undefined): Map<string, NodeStyle> {
  if (!record) return new Map()
  return new Map(Object.entries(record))
}

/** Strip v2-only fields before persisting classic canvas styles. */
export function sanitizeLegacyNodeStyle(style: NodeStyle): NodeStyle {
  const cleaned = { ...style }
  delete cleaned.nodeShape
  delete cleaned.backgroundColor
  delete cleaned.borderColor
  delete cleaned.fontFamily
  delete cleaned.borderWidth
  return cleaned
}

function sanitizeLegacyStylesByPath(styles: MindMapCanvasStylesByPath): MindMapCanvasStylesByPath {
  const out: MindMapCanvasStylesByPath = {}
  for (const [pathKey, style] of Object.entries(styles)) {
    out[pathKey] = sanitizeLegacyNodeStyle(style)
  }
  return out
}

/** Strip v2-only fields from a persisted _node_styles map (legacy canvas load). */
export function sanitizeLegacyNodeStylesRecord(
  record: Record<string, NodeStyle>
): Record<string, NodeStyle> {
  const out: Record<string, NodeStyle> = {}
  for (const [nodeId, style] of Object.entries(record)) {
    out[nodeId] = sanitizeLegacyNodeStyle(style)
  }
  return out
}

function hasMindMapNodes(data: DiagramData): boolean {
  return Boolean(data.nodes?.length)
}

/** Persist live diagram styles into the bucket for the given canvas mode. */
export function snapshotMindMapCanvasBucket(data: DiagramData, mode: MindMapCanvasMode): void {
  if (!hasMindMapNodes(data)) return

  const connections = data.connections ?? []
  const buckets = ensureMindMapCanvasBuckets(data)
  const stylesByPath = collectMindMapStylesByPath(data.nodes, connections, data._node_styles)
  const stylesRecord =
    mode === 'legacy'
      ? sanitizeLegacyStylesByPath(stylesMapToRecord(stylesByPath))
      : stylesMapToRecord(stylesByPath)

  if (mode === 'legacy') {
    buckets.legacy = { node_styles_by_path: stylesRecord }
    return
  }

  buckets.v2 = {
    node_styles_by_path: stylesMapToRecord(stylesByPath),
    theme: data._mindmap_theme,
    diagram_style: data._mindmap_diagram_style,
    collapsed_paths: data._collapsed_paths?.length ? [...data._collapsed_paths] : undefined,
    branch_numbering: data._mindmap_branch_numbering === true,
    branch_numbering_prefix: data._mindmap_branch_numbering_prefix,
    branch_numbering_nested: data._mindmap_branch_numbering_nested,
    layout: sanitizeMindMapLayoutOverrides(data._mindmap_layout),
  }
}

function retainMeasuredDimensions(ctx: DiagramContext, newNodes: DiagramNode[]): void {
  const surviving = new Set(newNodes.map((node) => node.id))

  const widths = ctx.mindMapNodeWidths.value
  for (const id of Object.keys(widths)) {
    if (!surviving.has(id)) delete widths[id]
  }

  const heights = ctx.mindMapNodeHeights.value
  for (const id of Object.keys(heights)) {
    if (!surviving.has(id)) delete heights[id]
  }
}

function stylesByPathForMode(data: DiagramData, mode: MindMapCanvasMode): Map<string, NodeStyle> {
  const buckets = data._mindmap_canvas
  if (isMindMapV2FamilyMode(mode)) {
    return stylesRecordToMap(buckets?.v2?.node_styles_by_path)
  }
  const legacy = buckets?.legacy?.node_styles_by_path
  return stylesRecordToMap(legacy ? sanitizeLegacyStylesByPath(legacy) : undefined)
}

/**
 * Apply saved per-mode buckets after load (or when UI mode differs from inline _node_styles).
 */
export function hydrateMindMapCanvasStylesOnLoad(data: DiagramData, mode: MindMapCanvasMode): void {
  if (!hasMindMapNodes(data)) return

  const connections = data.connections ?? []
  const bucketStyles = stylesByPathForMode(data, mode)

  if (bucketStyles.size > 0) {
    const themeId = isMindMapV2FamilyMode(mode)
      ? (data._mindmap_canvas?.v2?.theme ?? data._mindmap_theme)
      : undefined
    const diagramStyleId = isMindMapV2FamilyMode(mode)
      ? (data._mindmap_canvas?.v2?.diagram_style ?? data._mindmap_diagram_style)
      : undefined
    data._node_styles = applyMindMapStylesByPath(
      data.nodes,
      connections,
      bucketStyles,
      themeId,
      diagramStyleId,
      undefined,
      mode
    )
    if (mode === 'legacy') {
      for (const node of data.nodes) {
        if (node.style) {
          node.style = sanitizeLegacyNodeStyle(node.style)
        }
      }
      if (data._node_styles) {
        data._node_styles = sanitizeLegacyNodeStylesRecord(data._node_styles)
      }
    }
  } else if (mode === 'legacy' && data._node_styles) {
    data._node_styles = sanitizeLegacyNodeStylesRecord(data._node_styles)
    for (const node of data.nodes) {
      if (node.style) {
        node.style = sanitizeLegacyNodeStyle(node.style)
      }
    }
  }

  if (isMindMapV2FamilyMode(mode)) {
    const theme = data._mindmap_canvas?.v2?.theme ?? data._mindmap_theme
    if (theme) {
      data._mindmap_theme = theme
    }
    const diagramStyle = data._mindmap_canvas?.v2?.diagram_style ?? data._mindmap_diagram_style
    if (diagramStyle) {
      data._mindmap_diagram_style = diagramStyle
    }
    const collapsed = data._mindmap_canvas?.v2?.collapsed_paths ?? data._collapsed_paths
    if (collapsed?.length) {
      setMindMapCollapsedPaths(data as Record<string, unknown>, collapsed)
    }
    writeMindMapNumberingLiveFields(
      data,
      {
        branch_numbering: data._mindmap_branch_numbering === true,
        branch_numbering_prefix:
          data._mindmap_branch_numbering_prefix ??
          data._mindmap_canvas?.v2?.branch_numbering_prefix,
        branch_numbering_nested:
          data._mindmap_branch_numbering_nested ??
          data._mindmap_canvas?.v2?.branch_numbering_nested,
      },
      data
    )
    if (data._mindmap_canvas?.v2) {
      data._mindmap_canvas.v2.branch_numbering = data._mindmap_branch_numbering === true
    }
    const layout = compactMindMapLayoutOverrides(
      resolveMindMapLayout(mindMapLayoutFromSpec(data as Record<string, unknown>))
    )
    if (layout) {
      data._mindmap_layout = layout
    } else {
      delete data._mindmap_layout
    }
  } else {
    delete data._mindmap_theme
    delete data._mindmap_diagram_style
    delete data._mindmap_layout
    deleteMindMapNumberingLiveFields(data)
    setMindMapCollapsedPaths(data as Record<string, unknown>, [])
  }

  if (connections.length > 0) {
    if (
      isMindMapV2FamilyMode(mode) &&
      isRainbowMindMapTheme(data._mindmap_theme ?? data._mindmap_canvas?.v2?.theme)
    ) {
      syncRainbowMindMapConnectionColors(connections, data.nodes)
    } else {
      syncMindMapConnectionStrokeColorsForCanvasMode(connections, data.nodes, mode)
    }
  }
}

/**
 * Full canvas-mode reconciliation: snapshot outgoing mode, reload tree for new handles/layout,
 * restore target mode bucket, sync connection colors.
 */
export function reconcileMindMapCanvasModeSwitch(
  ctx: DiagramContext,
  previousMode: MindMapCanvasMode,
  newMode: MindMapCanvasMode
): boolean {
  if (previousMode === newMode) return false
  if (isMindMapV2FamilyMode(previousMode) && isMindMapV2FamilyMode(newMode)) {
    return false
  }
  if (!isMindMapType(ctx.type.value)) return false
  if (!ctx.data.value?.nodes?.length) return false

  const data = ctx.data.value
  const oldNodes = data.nodes
  const oldConnections = data.connections ?? []

  snapshotMindMapCanvasBucket(data, previousMode)

  const spec = nodesAndConnectionsToMindMapSpec(oldNodes, oldConnections)
  const result = loadMindMapSpec(
    {
      topic: spec.topic,
      leftBranches: spec.leftBranches,
      rightBranches: spec.rightBranches,
      preserveLeftRight: true,
      _mindmap_layout: data._mindmap_layout ?? data._mindmap_canvas?.v2?.layout,
      _mindmap_canvas: data._mindmap_canvas,
    },
    { canvasMode: layoutMindMapCanvasMode(newMode) }
  )

  const stylesByPath = stylesByPathForMode(data, newMode)
  const v2Bucket = data._mindmap_canvas?.v2

  let themeId: string | null | undefined
  let diagramStyleId: string | null | undefined
  if (isMindMapV2FamilyMode(newMode)) {
    themeId = v2Bucket?.theme ?? data._mindmap_theme
    if (themeId) {
      data._mindmap_theme = themeId
    }
    diagramStyleId = v2Bucket?.diagram_style ?? data._mindmap_diagram_style
    if (diagramStyleId) {
      data._mindmap_diagram_style = diagramStyleId
    }
    const layout = compactMindMapLayoutOverrides(
      resolveMindMapLayout(v2Bucket?.layout ?? data._mindmap_layout)
    )
    if (layout) {
      data._mindmap_layout = layout
    } else {
      delete data._mindmap_layout
    }
    writeMindMapNumberingLiveFields(data, v2Bucket, data)
  } else {
    delete data._mindmap_theme
    delete data._mindmap_diagram_style
    delete data._mindmap_layout
    deleteMindMapNumberingLiveFields(data)
    diagramStyleId = undefined
  }

  const mergedNodeStyles = applyMindMapStylesByPath(
    result.nodes,
    result.connections,
    stylesByPath,
    themeId,
    diagramStyleId,
    undefined,
    newMode
  )

  if (newMode === 'legacy') {
    for (const node of result.nodes) {
      if (node.style) {
        node.style = sanitizeLegacyNodeStyle(node.style)
      }
    }
    for (const [nodeId, style] of Object.entries(mergedNodeStyles)) {
      mergedNodeStyles[nodeId] = sanitizeLegacyNodeStyle(style)
    }
  }

  retainMeasuredDimensions(ctx, result.nodes)

  const previousSelected = [...ctx.selectedNodes.value]

  data.nodes = result.nodes
  data.connections = result.connections
  data._node_styles = mergedNodeStyles

  if (isMindMapV2FamilyMode(newMode)) {
    const collapsedSeed = v2Bucket?.collapsed_paths ?? data._collapsed_paths ?? []
    const remapped = remapMindMapCollapsedPathsAfterReload(
      oldNodes,
      oldConnections,
      result.nodes,
      result.connections,
      collapsedSeed
    )
    const pruned = pruneMindMapCollapsedPaths(result.nodes, result.connections, remapped)
    setMindMapCollapsedPaths(data as Record<string, unknown>, pruned)
  } else {
    setMindMapCollapsedPaths(data as Record<string, unknown>, [])
  }

  ctx.selectedNodes.value = remapMindMapNodeIdsAfterReload(
    previousSelected,
    oldNodes,
    oldConnections,
    result.nodes,
    result.connections
  )

  snapshotMindMapCanvasBucket(data, newMode)

  syncMindMapConnectionStrokeColorsForCanvasMode(data.connections ?? [], data.nodes, newMode)

  ctx.mindMapRecalcTrigger.value += 1
  if (result.nodes.length > 0) {
    const topicNode = result.nodes.find((node) => node.id === 'topic')
    const topicW =
      (topicNode?.data?.estimatedWidth as number | undefined) ??
      (topicNode?.style?.width as number | undefined) ??
      120
    const centerX =
      topicNode?.position != null ? topicNode.position.x + topicW / 2 : DEFAULT_CENTER_X
    ctx.mindMapCurveExtentBaseline.value = getMindMapCurveExtents(result.nodes, centerX)
  }

  if (ctx.pushHistory) {
    ctx.pushHistory('Switch mind map canvas mode')
  }
  emitCtxEvent(ctx, 'diagram:style_changed', { preset: true })
  return true
}
