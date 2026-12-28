import { nextTick } from 'vue'

import { isThinkingMapDiagramType } from '@/canvas-ribbon/diagramRibbonCapabilities'
import { pickFormatBrushStyle } from '@/composables/canvasToolbar/formatBrushStyle'
import type { MindMapDiagramStyleId } from '@/config/mindMapDiagramStyles'
import {
  getMindMapDiagramStyleById,
  mindMapDiagramStyleUsesLayeredBranchColors,
  mindMapNodeShapeFromPreset,
} from '@/config/mindMapDiagramStyles'
import { MIND_MAP_GEOMETRY, syncMindMapConnectionStrokeColors } from '@/config/mindMapGeometry'
import {
  type MindMapLayoutKnob,
  type MindMapLayoutOverrides,
  compactMindMapLayoutOverrides,
  resolveMindMapLayout,
  sanitizeMindMapLayoutOverrides,
} from '@/config/mindMapLayoutOverrides'
import { type MindMapThemeId, getMindMapThemeById } from '@/config/mindMapThemes'
import {
  applyRainbowMindMapColors,
  isRainbowMindMapTheme,
  mindMapLayeredBranchColorsForNode,
  mindMapLayeredCenterTopicColors,
  syncRainbowMindMapConnectionColors,
} from '@/config/mindMapVibrantThemes'
import type { DiagramNode, NodeStyle } from '@/types'
import {
  DEFAULT_MIND_MAP_NUMBERING_NESTED,
  DEFAULT_MIND_MAP_NUMBERING_PREFIX,
  type MindMapNumberingGlyphStyle,
  type MindMapNumberingNestedStyle,
  invalidateMindMapBranchNumberMapCache,
  mindMapBranchNumberMapFromData,
  resolveMindMapBranchNumberingNested,
  resolveMindMapBranchNumberingPrefix,
} from '@/utils/mindMapBranchNumbering'
import { isSessionMindMapV2VisualDesignActive } from '@/utils/mindMapCanvasMode'
import { restoreThinkingMapDefaultNodeColors } from '@/utils/thinkingMapNodePaint'

import { estimateMindMapBranchSizes } from '../specLoader/mindMapNumberingEstimate'
import { emitCtxEvent } from './events'
import { snapshotMindMapCanvasBucket } from './mindMapCanvasModeSwitch'
import { createMindMapBoxMeasurer } from './mindMapTextEditSize'
import type { DiagramContext } from './types'

export function useNodeStylesSlice(ctx: DiagramContext) {
  const { data } = ctx

  function saveNodeStyle(nodeId: string, style: Partial<NodeStyle>): void {
    if (!data.value) return

    if (!data.value._node_styles) {
      data.value._node_styles = {}
    }

    data.value._node_styles[nodeId] = pickFormatBrushStyle({
      ...(data.value._node_styles[nodeId] || {}),
      ...style,
    })

    emitCtxEvent(ctx, 'diagram:style_changed', { nodeId, style: data.value._node_styles[nodeId] })
  }

  function getNodeStyle(nodeId: string): NodeStyle | undefined {
    return data.value?._node_styles?.[nodeId]
  }

  function clearNodeStyle(nodeId: string): void {
    if (data.value?._node_styles?.[nodeId]) {
      delete data.value._node_styles[nodeId]
      emitCtxEvent(ctx, 'diagram:style_changed', { nodeId, style: null })
    }
  }

  function clearAllNodeStyles(): void {
    if (data.value) {
      data.value._node_styles = {}
      emitCtxEvent(ctx, 'diagram:style_changed', { all: true })
    }
  }

  function isTopicNode(node: DiagramNode): boolean {
    return node.type === 'topic' || node.type === 'center'
  }

  function applyMindMapDiagramStyleShapes(diagramStyleId: MindMapDiagramStyleId): void {
    if (!data.value?.nodes.length) return
    const nodes = data.value.nodes
    const measure = createMindMapBoxMeasurer(data.value)

    const preset = getMindMapDiagramStyleById(diagramStyleId)
    let shapeChanged = false

    nodes.forEach((node, nodeIndex) => {
      if (node.type === 'boundary') return
      const shape = mindMapNodeShapeFromPreset(node, preset)
      const currentShape = node.style?.nodeShape
      if (currentShape === shape) return

      shapeChanged = true
      const mergedStyle: Partial<NodeStyle> = {
        ...(node.style || {}),
        nodeShape: shape,
      }
      const updated = { ...node, style: mergedStyle }
      const { width, height } = measure(updated)
      nodes[nodeIndex] = {
        ...updated,
        data: { ...node.data, estimatedWidth: width, estimatedHeight: height },
      }
      if (node.id === 'topic') ctx.mindMapTopicActualWidth.value = null
      delete ctx.nodeDimensions.value[node.id]
      delete ctx.mindMapNodeWidths.value[node.id]
      delete ctx.mindMapNodeHeights.value[node.id]
    })

    if (shapeChanged) {
      // Shape regime change: leave sticky L1-Enter preserve so Y can full-restack.
      ctx.mindMapPreserveIncomingY.value = false
      ctx.mindMapPreserveIncomingYNodeId.value = null
      ctx.scheduleMindMapRecalc()
    }
  }

  function applyStylePreset(
    preset: {
      backgroundColor: string
      textColor: string
      borderColor: string
      topicBackgroundColor: string
      topicTextColor: string
      topicBorderColor: string
    },
    options?: {
      mindMapThemeId?: MindMapThemeId
      diagramStyleId?: MindMapDiagramStyleId
      skipHistory?: boolean
    }
  ): void {
    const nodes = data.value?.nodes
    if (!nodes) return

    const layeredBranches = mindMapDiagramStyleUsesLayeredBranchColors(
      options?.diagramStyleId ?? data.value?._mindmap_diagram_style
    )

    nodes.forEach((node) => {
      if (node.type === 'boundary') return
      if (node.type === 'linking_phrase') {
        const nodeIndex = nodes.findIndex((n) => n.id === node.id)
        if (nodeIndex !== -1 && nodes[nodeIndex].style?.backgroundColor) {
          const nextStyle = { ...(nodes[nodeIndex].style || {}) }
          delete nextStyle.backgroundColor
          delete nextStyle.borderColor
          nodes[nodeIndex] = { ...nodes[nodeIndex], style: nextStyle }
        }
        return
      }

      const useTopic = isTopicNode(node)
      let branchColors: Partial<NodeStyle> | null = null
      if (!useTopic && layeredBranches) {
        branchColors = mindMapLayeredBranchColorsForNode(
          node.id,
          preset.borderColor,
          data.value?.connections,
          node
        )
      }
      const centerTopic =
        layeredBranches && useTopic ? mindMapLayeredCenterTopicColors(preset) : null

      const mergedStyle: Partial<NodeStyle> = {
        ...(node.style || {}),
        backgroundColor: useTopic
          ? (centerTopic?.topicBackgroundColor ?? preset.topicBackgroundColor)
          : (branchColors?.backgroundColor ?? preset.backgroundColor),
        textColor: useTopic
          ? (centerTopic?.topicTextColor ?? preset.topicTextColor)
          : (branchColors?.textColor ?? preset.textColor),
        borderColor: useTopic
          ? (centerTopic?.topicBorderColor ?? preset.topicBorderColor)
          : (branchColors?.borderColor ?? preset.borderColor),
      }
      if (isThinkingMapDiagramType(ctx.type.value)) {
        delete mergedStyle.accentBarColor
        delete mergedStyle.accentBarWidth
        if (!mergedStyle.borderWidth) {
          mergedStyle.borderWidth = MIND_MAP_GEOMETRY.borderWidth
        }
      }
      const nodeIndex = nodes.findIndex((n) => n.id === node.id)
      if (nodeIndex !== -1) {
        const current = nodes[nodeIndex]
        nodes[nodeIndex] = {
          ...current,
          style: mergedStyle,
        }
      }
    })
    const diagramType = data.value?.type
    if (diagramType === 'concept_map' && data.value?.connections) {
      data.value.connections.forEach((conn) => {
        conn.style = {
          ...(conn.style || {}),
          strokeColor: preset.borderColor,
        }
      })
    } else if (
      isSessionMindMapV2VisualDesignActive(ctx.mindMapCanvasMode.value) &&
      data.value?.connections &&
      (diagramType === 'mindmap' || diagramType === 'mind_map')
    ) {
      if (options?.mindMapThemeId && isRainbowMindMapTheme(options.mindMapThemeId)) {
        syncRainbowMindMapConnectionColors(data.value.connections, nodes)
      } else {
        const strokeColor = layeredBranches ? preset.borderColor : preset.topicBorderColor
        syncMindMapConnectionStrokeColors(data.value.connections, strokeColor)
      }
      if (options?.mindMapThemeId) {
        data.value._mindmap_theme = options.mindMapThemeId
      }
    }
    if (!options?.skipHistory) {
      ctx.pushHistory('Apply style preset')
    }
    emitCtxEvent(ctx, 'diagram:style_changed', { preset: true })
  }

  function applyMindMapAppearance(options: {
    themeId: MindMapThemeId
    diagramStyleId: MindMapDiagramStyleId
  }): void {
    const nodes = data.value?.nodes
    const connections = data.value?.connections
    if (!nodes?.length) return

    const isMindMap = ctx.type.value === 'mindmap' || ctx.type.value === 'mind_map'
    const thinkingMap = isThinkingMapDiagramType(ctx.type.value)
    if (data.value) {
      data.value._mindmap_theme = options.themeId
      if (isMindMap) {
        data.value._mindmap_diagram_style = options.diagramStyleId
      }
    }

    if (thinkingMap && isRainbowMindMapTheme(options.themeId)) {
      restoreThinkingMapDefaultNodeColors(ctx.type.value, nodes, connections)
    } else if (isMindMap && isRainbowMindMapTheme(options.themeId)) {
      applyRainbowMindMapColors(nodes, connections ?? [])
    } else {
      const theme = getMindMapThemeById(options.themeId)
      applyStylePreset(theme, {
        mindMapThemeId: isMindMap ? options.themeId : undefined,
        diagramStyleId: isMindMap ? options.diagramStyleId : undefined,
        skipHistory: true,
      })
    }

    if (isMindMap) {
      applyMindMapDiagramStyleShapes(options.diagramStyleId)
    }
    ctx.pushHistory('Apply mind map appearance')
    emitCtxEvent(ctx, 'diagram:style_changed', {
      preset: true,
      diagramStyleId: options.diagramStyleId,
    })
  }

  function refreshMindMapNumberingEstimates(options?: { preserveIncomingY?: boolean }): void {
    const nodes = data.value?.nodes
    if (!nodes?.length) return
    invalidateMindMapBranchNumberMapCache()
    ctx.beginMindMapNumberingLayoutHold()
    const numberMap = mindMapBranchNumberMapFromData(data.value)
    const sizes = estimateMindMapBranchSizes(
      nodes,
      numberMap,
      data.value?.connections,
      data.value?._mindmap_diagram_style as string | undefined
    )
    const nextWidths = { ...ctx.mindMapNodeWidths.value }
    const nextHeights = { ...ctx.mindMapNodeHeights.value }
    const nextDimensions = { ...ctx.nodeDimensions.value }
    let dimensionsChanged = false
    for (const node of nodes) {
      const size = sizes.get(node.id)
      if (!size) continue
      const nodeData = node.data ?? {}
      if (node.data == null) node.data = nodeData
      nodeData.estimatedWidth = size.width
      nodeData.estimatedHeight = size.height
      nextWidths[node.id] = size.width
      nextHeights[node.id] = size.height
      if (node.id in nextDimensions) {
        delete nextDimensions[node.id]
        dimensionsChanged = true
      }
    }
    ctx.mindMapNodeWidths.value = nextWidths
    ctx.mindMapNodeHeights.value = nextHeights
    if (dimensionsChanged) {
      ctx.nodeDimensions.value = nextDimensions
    }
    if (!options?.preserveIncomingY) {
      ctx.mindMapPreserveIncomingY.value = false
      ctx.mindMapPreserveIncomingYNodeId.value = null
    }
    ctx.scheduleMindMapRecalc()
    void nextTick(() => {
      ctx.scheduleMindMapRecalc()
    })
  }

  function applyMindMapLayout(
    next: MindMapLayoutOverrides | null,
    options?: { recordHistory?: boolean }
  ): void {
    if (!data.value) return
    if (!isSessionMindMapV2VisualDesignActive(ctx.mindMapCanvasMode.value)) return
    const resolved = resolveMindMapLayout(next ?? undefined)
    const compact = compactMindMapLayoutOverrides(resolved)
    if (compact) {
      data.value._mindmap_layout = compact
    } else {
      delete data.value._mindmap_layout
    }
    snapshotMindMapCanvasBucket(data.value, 'v2')
    ctx.mindMapNodeWidths.value = {}
    ctx.mindMapNodeHeights.value = {}
    ctx.mindMapTopicActualWidth.value = null
    ctx.nodeDimensions.value = {}
    refreshMindMapNumberingEstimates()
    if (options?.recordHistory !== false) {
      ctx.pushHistory(next ? 'Change mind map layout' : 'Reset mind map layout')
    }
    emitCtxEvent(ctx, 'diagram:style_changed', { layout: compact ?? null })
  }

  function setMindMapLayoutKnob(
    key: MindMapLayoutKnob,
    value: number,
    options?: { recordHistory?: boolean }
  ): void {
    if (!data.value) return
    const current = sanitizeMindMapLayoutOverrides(data.value._mindmap_layout) ?? {}
    applyMindMapLayout({ ...current, [key]: value }, options)
  }

  function persistNumberingCanvasBucket(): void {
    if (!data.value) return
    if (!isSessionMindMapV2VisualDesignActive(ctx.mindMapCanvasMode.value)) return
    snapshotMindMapCanvasBucket(data.value, 'v2')
  }

  function setMindMapBranchNumbering(enabled: boolean): void {
    if (!data.value) return
    data.value._mindmap_branch_numbering = enabled
    if (enabled) {
      if (!data.value._mindmap_branch_numbering_prefix) {
        data.value._mindmap_branch_numbering_prefix = DEFAULT_MIND_MAP_NUMBERING_PREFIX
      }
      if (!data.value._mindmap_branch_numbering_nested) {
        data.value._mindmap_branch_numbering_nested = DEFAULT_MIND_MAP_NUMBERING_NESTED
      }
    }
    persistNumberingCanvasBucket()
    refreshMindMapNumberingEstimates()
    ctx.pushHistory(enabled ? 'Enable branch numbering' : 'Hide branch numbering')
    emitCtxEvent(ctx, 'diagram:style_changed', { numbering: enabled })
  }

  function setMindMapBranchNumberingPrefix(style: MindMapNumberingGlyphStyle): void {
    if (!data.value) return
    const next = resolveMindMapBranchNumberingPrefix(style)
    const alreadyOn = data.value._mindmap_branch_numbering === true
    if (alreadyOn && data.value._mindmap_branch_numbering_prefix === next) return
    data.value._mindmap_branch_numbering = true
    data.value._mindmap_branch_numbering_prefix = next
    persistNumberingCanvasBucket()
    refreshMindMapNumberingEstimates()
    ctx.pushHistory('Change numbering prefix style')
    emitCtxEvent(ctx, 'diagram:style_changed', { numberingPrefix: style })
  }

  function setMindMapBranchNumberingNested(style: MindMapNumberingNestedStyle): void {
    if (!data.value) return
    const next = resolveMindMapBranchNumberingNested(style)
    const alreadyOn = data.value._mindmap_branch_numbering === true
    if (alreadyOn && data.value._mindmap_branch_numbering_nested === next) return
    data.value._mindmap_branch_numbering = true
    data.value._mindmap_branch_numbering_nested = next
    persistNumberingCanvasBucket()
    refreshMindMapNumberingEstimates()
    ctx.pushHistory('Change numbering nested style')
    emitCtxEvent(ctx, 'diagram:style_changed', { numberingNested: style })
  }

  return {
    saveNodeStyle,
    getNodeStyle,
    clearNodeStyle,
    clearAllNodeStyles,
    applyStylePreset,
    applyMindMapAppearance,
    setMindMapBranchNumbering,
    setMindMapBranchNumberingPrefix,
    setMindMapBranchNumberingNested,
    refreshMindMapNumberingEstimates,
    applyMindMapLayout,
    setMindMapLayoutKnob,
  }
}
