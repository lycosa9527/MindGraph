import { isThinkingMapDiagramType } from '@/canvas-ribbon/diagramRibbonCapabilities'
import { eventBus } from '@/composables/core/useEventBus'
import { DEFAULT_CENTER_X, DEFAULT_NODE_WIDTH } from '@/composables/diagrams/layoutConfig'
import { mindMapDiagramStyleUsesLayeredBranchColors } from '@/config/mindMapDiagramStyles'
import { syncMindMapConnectionStrokeColors } from '@/config/mindMapGeometry'
import {
  compactMindMapLayoutOverrides,
  mindMapLayoutFromSpec,
  resolveMindMapLayout,
  withMindMapLayoutScope,
} from '@/config/mindMapLayoutOverrides'
import {
  getMindMapThemeForDiagram,
  mindMapStyleFromTheme,
  nodeHasMindMapThemeColors,
} from '@/config/mindMapThemes'
import { applyRainbowMindMapColors, isRainbowMindMapTheme } from '@/config/mindMapVibrantThemes'
import {
  compactThinkingMapLayoutOverrides,
  isThinkingMapLayoutType,
  resolveThinkingMapLayout,
  sanitizeThinkingMapLayoutOverrides,
  withThinkingMapLayoutScope,
} from '@/config/thinkingMapLayoutOverrides'
import { preloadDiagramLanguageCatalogs } from '@/diagramBilingual/insertLabel'
import { readDiagramLanguages } from '@/diagramBilingual/mirror'
import type { Connection, DiagramData, DiagramNode, DiagramType } from '@/types'
import {
  remapCollabConnectionEndpoints,
  spliceCollabConnection,
} from '@/utils/collabConnectionInsert'
import { normalizeAllConceptMapTopicRootLabels } from '@/utils/conceptMapTopicRootEdge'
import {
  DOUBLE_BUBBLE_LEFT_TOPIC_ID,
  DOUBLE_BUBBLE_RIGHT_TOPIC_ID,
  isDoubleBubbleRoleNode,
  readDoubleBubbleIndex,
} from '@/utils/doubleBubbleMapIdentity'
import { resolveFlowMapSubstepArrangement } from '@/utils/flowMapSubstepArrangement'
import {
  LLM_EXPORT_ATTRIBUTION_KEY,
  clearLlmExportAttribution,
  readLlmExportAttribution,
} from '@/utils/llmExportWatermark'
import { readMindMapAdornments } from '@/utils/mindMapAdornments'
import { isMindMapV2FamilyMode, resolveSessionMindMapCanvasMode } from '@/utils/mindMapCanvasMode'
import { materializeImportedMindMapAssociations } from '@/utils/mindMapFileImportAssociations'
import { scheduleMindMapRelayoutWhenFontsLoad } from '@/utils/mindMapFontRelayout'
import {
  collapseDuplicateMindMapNodes,
  migrateMindMapIdentityIds,
  mindMapPatchCarriesBranchIdentity,
  resolveMindMapAliasId,
  resolveMindMapPatchTargetId,
  stampCollabMindMapPeers,
} from '@/utils/mindMapIdentityMigrate'
import { beginMindMapSpecLoadSession, markMindMapLoadStage } from '@/utils/mindMapLoadDebug'
import { resolveThinkingMapAliasId } from '@/utils/thinkingMapIdentity'

import { useConceptMapRelationshipStore } from '../conceptMapRelationship'
import {
  clearDefaultTemplateCache,
  defaultTemplateForUi,
  estimateMultiFlowTopicWidth,
  loadSpecForDiagramType,
  recalculateBubbleMapLayout,
  recalculateTreeMapLayout,
} from '../specLoader'
import type { DoubleBubbleMeasureHint } from '../specLoader/doubleBubbleMap'
import {
  collectFlowMapSpecFromNodes,
  orderFlowStepNodes,
  resolveFlowMapOrientation,
} from '../specLoader/flowMapSubsteps'
import {
  learningSheetLayoutSecondary,
  learningSheetLayoutText,
} from '../specLoader/mindMapLearningSheet'
import { relayoutLoadedSpecNodes } from '../specLoader/relayoutLoadedSpec'
import { useUIStore } from '../ui'
import { getMindMapCurveExtents } from './events'
import {
  hydrateMindMapCanvasStylesOnLoad,
  snapshotMindMapCanvasBucket,
} from './mindMapCanvasModeSwitch'
import { restackLoadedMindMapV2Nodes } from './mindMapDisplayLayout'
import { cancelMindMapPendingInlineEdit, clearMindMapEditingNodeId } from './mindMapOps'
import { resyncMindMapConnectionStrokeColorsForActiveMode } from './mindMapStylePreservation'
import { rematerializeMindMapSummaryNodes } from './mindMapSummaryLayout'
import {
  mergeReloadedConnections,
  mergeReloadedNodeFields,
  nodeLabelSignature,
  structuralSessionCarry,
} from './structuralSpecReload'
import type { DiagramContext, LoadFromSpecOptions } from './types'

function seedMindMapMeasuresFromEstimates(
  nodesToStore: DiagramNode[],
  nextWidths: Record<string, number>,
  nextHeights: Record<string, number>
): void {
  for (const node of nodesToStore) {
    if (!node.id || node.type === 'boundary') continue
    const ew = node.data?.estimatedWidth as number | undefined
    const eh = node.data?.estimatedHeight as number | undefined
    if (nextWidths[node.id] === undefined && ew != null && ew > 0) {
      nextWidths[node.id] = ew
    }
    if (nextHeights[node.id] === undefined && eh != null && eh > 0) {
      nextHeights[node.id] = eh
    }
  }
}

export function useSpecIOSlice(ctx: DiagramContext) {
  function loadFromSpec(
    spec: Record<string, unknown>,
    diagramTypeValue: DiagramType,
    options?: LoadFromSpecOptions
  ): boolean {
    if (!spec || !diagramTypeValue) return false

    if (diagramTypeValue === 'mindmap' || diagramTypeValue === 'mind_map') {
      beginMindMapSpecLoadSession()
      markMindMapLoadStage('spec:load:start', { diagramType: diagramTypeValue })
    }

    const structural = options?.structuralEdit === true
    const carriedSession =
      structural && ctx.type.value === diagramTypeValue
        ? structuralSessionCarry(ctx.data.value as Record<string, unknown> | undefined)
        : undefined
    if (!structural) ctx.resetSessionEditCount()
    // Library / template load replaces the tree — drop stale post-add inline-edit retries.
    cancelMindMapPendingInlineEdit(ctx)
    clearMindMapEditingNodeId(ctx)

    // Preserve dimensions of nodes that will be reused (same type reload, e.g. add/delete step).
    // Reused nodes are not remounted by Vue Flow, so ResizeObserver won't re-fire for them.
    // Restoring their known dimensions allows reactive layout correction to fire immediately.
    const prevDimensions: Record<string, { width: number; height: number }> =
      ctx.type.value === diagramTypeValue ? { ...ctx.nodeDimensions.value } : {}
    // A box is only valid for the label it measured; a changed label resizes and re-reports.
    const prevLabels = new Map<string, string>()
    if (ctx.type.value === diagramTypeValue) {
      for (const node of ctx.data.value?.nodes ?? []) {
        if (node.id) prevLabels.set(node.id, nodeLabelSignature(node))
      }
    }

    const prevNodesForStyleMerge =
      (options?.mergePreviousNodeStyles === true || structural) &&
      ctx.type.value === diagramTypeValue &&
      ctx.data.value?.nodes
        ? ctx.data.value.nodes
        : undefined
    const prevConnectionsForStyleMerge =
      (options?.mergePreviousNodeStyles === true || structural) &&
      ctx.type.value === diagramTypeValue &&
      ctx.data.value?.connections
        ? ctx.data.value.connections
        : undefined

    const preserveMindMapMeasures = options?.preserveMindMapMeasures === true
    const preservedMindMapWidths = preserveMindMapMeasures
      ? { ...ctx.mindMapNodeWidths.value }
      : null
    const preservedMindMapHeights = preserveMindMapMeasures
      ? { ...ctx.mindMapNodeHeights.value }
      : null
    const previousTopicText = ctx.data.value?.nodes?.find((node) => node.id === 'topic')?.text
    const preservedTopicWidth = preserveMindMapMeasures ? ctx.mindMapTopicActualWidth.value : null

    ctx.nodeDimensions.value = {}
    ctx.layoutRecalcTrigger.value = 0
    // Readonly / quiet sessions must not clear the editor concept-map picker store.
    if (ctx.emitDiagramEvents && !ctx.isReadonly.value) {
      useConceptMapRelationshipStore().clearAll()
    }

    if (!ctx.setDiagramType(diagramTypeValue)) return false

    const sessionCanvasMode = resolveSessionMindMapCanvasMode(ctx.mindMapCanvasMode.value)

    const loadAndRelayout = () => {
      const loaded = loadSpecForDiagramType(spec, diagramTypeValue, {
        preferLaidOutMindMapNodes: options?.preferLaidOutMindMapNodes,
        mindMapCanvasMode: sessionCanvasMode,
      })
      preloadDiagramLanguageCatalogs(spec.languages)
      const savedCanvas = Array.isArray(spec.nodes) && spec.nodes.length > 0
      return {
        result: loaded,
        nodesToStore: relayoutLoadedSpecNodes(diagramTypeValue, loaded, savedCanvas),
      }
    }
    const loadedPass = isThinkingMapLayoutType(diagramTypeValue)
      ? withThinkingMapLayoutScope(diagramTypeValue, spec._diagram_layout, loadAndRelayout)
      : loadAndRelayout()
    const result = loadedPass.result
    let nodesToStore = loadedPass.nodesToStore

    nodesToStore = mergeReloadedNodeFields(nodesToStore, prevNodesForStyleMerge, structural)

    if (diagramTypeValue === 'mindmap' || diagramTypeValue === 'mind_map') {
      const nextNodeIds = new Set(nodesToStore.map((n) => n.id).filter(Boolean))
      if (preservedMindMapWidths && preservedMindMapHeights) {
        const nextWidths: Record<string, number> = {}
        const nextHeights: Record<string, number> = {}
        for (const id of nextNodeIds) {
          const pw = preservedMindMapWidths[id]
          const ph = preservedMindMapHeights[id]
          if (pw !== undefined) nextWidths[id] = pw
          if (ph !== undefined) nextHeights[id] = ph
        }
        seedMindMapMeasuresFromEstimates(nodesToStore, nextWidths, nextHeights)
        ctx.mindMapNodeWidths.value = nextWidths
        ctx.mindMapNodeHeights.value = nextHeights
        const nextTopicText = nodesToStore.find((node) => node.id === 'topic')?.text
        // A DOM width is only valid for the label it measured. A new generation
        // replaces the topic text, and the old width would place both columns.
        const topicUnchanged = nextTopicText === previousTopicText
        if (!topicUnchanged) delete nextWidths.topic
        ctx.mindMapTopicActualWidth.value =
          topicUnchanged && preservedTopicWidth != null ? preservedTopicWidth : null
      } else {
        const nextWidths: Record<string, number> = {}
        const nextHeights: Record<string, number> = {}
        seedMindMapMeasuresFromEstimates(nodesToStore, nextWidths, nextHeights)
        ctx.mindMapNodeWidths.value = nextWidths
        ctx.mindMapNodeHeights.value = nextHeights
        ctx.mindMapTopicActualWidth.value = nextWidths.topic ?? null
      }
      ctx.mindMapTopicBranchGaps.value = null
      ctx.mindMapRecalcTrigger.value = 0
      // Full spec load owns Y — drop sticky L1 Enter preserve from the prior canvas.
      ctx.mindMapPreserveIncomingY.value = false
      ctx.mindMapPreserveIncomingYNodeId.value = null

      // V2/V3: fill missing node colors from the diagram theme (rainbow is per-L1).
      if (isMindMapV2FamilyMode(sessionCanvasMode)) {
        const themeFromSpec = getMindMapThemeForDiagram(spec as { _mindmap_theme?: string | null })
        const diagramStyleId = (spec as { _mindmap_diagram_style?: string | null })
          ._mindmap_diagram_style
        if (isRainbowMindMapTheme(themeFromSpec.id)) {
          applyRainbowMindMapColors(nodesToStore, result.connections)
        } else {
          nodesToStore = nodesToStore.map((node) => {
            if (node.type === 'boundary' || nodeHasMindMapThemeColors(node.style)) return node
            return {
              ...node,
              style: {
                ...mindMapStyleFromTheme(node, themeFromSpec, diagramStyleId, result.connections),
                ...(node.style || {}),
              },
            }
          })
          const layered = mindMapDiagramStyleUsesLayeredBranchColors(diagramStyleId)
          syncMindMapConnectionStrokeColors(
            result.connections,
            layered ? themeFromSpec.borderColor : themeFromSpec.topicBorderColor
          )
        }
      }

      if (isMindMapV2FamilyMode(sessionCanvasMode)) {
        const restacked = withMindMapLayoutScope(
          resolveMindMapLayout(mindMapLayoutFromSpec(spec)),
          () =>
            restackLoadedMindMapV2Nodes(
              nodesToStore,
              { ...(spec as DiagramData), type: diagramTypeValue },
              result.connections,
              {
                preserveMeasures: preserveMindMapMeasures,
                widths: ctx.mindMapNodeWidths.value,
                heights: ctx.mindMapNodeHeights.value,
                topicWidth: ctx.mindMapTopicActualWidth.value,
              }
            )
        )
        nodesToStore = restacked.nodes
        ctx.mindMapNodeWidths.value = restacked.widths
        ctx.mindMapNodeHeights.value = restacked.heights
        ctx.mindMapTopicActualWidth.value = restacked.topicWidth
        ctx.mindMapTopicBranchGaps.value = restacked.gaps
        scheduleMindMapRelayoutWhenFontsLoad(ctx.scheduleMindMapRecalc)
      }

      if (nodesToStore.length > 0) {
        const topicNode = nodesToStore.find(
          (n) => n.id === 'topic' && (n.type === 'topic' || n.type === 'center')
        )
        const topicW = (topicNode?.data?.estimatedWidth as number | undefined) ?? DEFAULT_NODE_WIDTH
        const centerX =
          topicNode?.position != null ? topicNode.position.x + topicW / 2 : DEFAULT_CENTER_X
        ctx.mindMapCurveExtentBaseline.value = getMindMapCurveExtents(nodesToStore, centerX)
      }

      const measureCount = nodesToStore.filter((n) => n.type !== 'boundary').length
      ctx.armMindMapMeasureBatch(measureCount)
    } else {
      ctx.mindMapCurveExtentBaseline.value = null
    }

    if (diagramTypeValue === 'multi_flow_map') {
      const eventNode = nodesToStore.find((n) => n.id === 'event' || n.type === 'topic')
      ctx.topicNodeWidth.value = withThinkingMapLayoutScope(
        'multi_flow_map',
        spec._diagram_layout,
        () => estimateMultiFlowTopicWidth(eventNode?.text ?? '', eventNode?.style)
      )
    }

    if (ctx.selectedNodes.value.length > 0) {
      const remapped = ctx.selectedNodes.value
        .map((id) => resolveThinkingMapAliasId(diagramTypeValue, id, nodesToStore) ?? id)
        .filter((id) => nodesToStore.some((node) => node.id === id))
      if (remapped.length > 0 || diagramTypeValue === 'flow_map') {
        ctx.selectedNodes.value = [...new Set(remapped)]
      }
    }
    if (diagramTypeValue === 'flow_map') {
      const topic = nodesToStore.find((n) => n.id === 'flow-topic')
      const topicOri = topic?.data?.orientation
      const specOri = spec.orientation
      const orientation =
        topicOri === 'vertical' || topicOri === 'horizontal'
          ? topicOri
          : specOri === 'vertical' || specOri === 'horizontal'
            ? specOri
            : resolveFlowMapOrientation(topic, orderFlowStepNodes(nodesToStore))
      const substepArrangement = resolveFlowMapSubstepArrangement(topic, spec)
      result.metadata = { ...result.metadata, orientation, substepArrangement }
      if (
        topic &&
        (topicOri !== orientation || topic.data?.substepArrangement !== substepArrangement)
      ) {
        nodesToStore = nodesToStore.map((node) =>
          node === topic
            ? { ...node, data: { ...node.data, orientation, substepArrangement } }
            : node
        )
      }
    }

    for (const node of nodesToStore) {
      const ew = node.data?.estimatedWidth as number | undefined
      const eh = node.data?.estimatedHeight as number | undefined
      if (ew && eh && node.id) {
        ctx.nodeDimensions.value[node.id] = { width: ew, height: eh }
      } else if (
        node.id &&
        prevDimensions[node.id] &&
        !ctx.nodeDimensions.value[node.id] &&
        prevLabels.get(node.id) === nodeLabelSignature(node)
      ) {
        // Restore previously measured dimensions for reused nodes (no estimatedWidth in data)
        ctx.nodeDimensions.value[node.id] = prevDimensions[node.id]
      }
    }

    if (!structural) ctx.setExpectedNodeCount(nodesToStore.length)

    const connectionsToStore = mergeReloadedConnections(
      result.connections,
      prevConnectionsForStyleMerge
    )

    ctx.data.value = {
      type: diagramTypeValue,
      nodes: nodesToStore,
      connections: connectionsToStore,
      ...Object.fromEntries(
        Object.entries(spec).filter(
          ([key]) =>
            ![
              'nodes',
              'connections',
              'topic',
              'context',
              'attributes',
              'root',
              'whole',
              'steps',
              'pairs',
              'concepts',
              'event',
              'causes',
              'effects',
              'left',
              'right',
              'similarities',
              'leftDifferences',
              'rightDifferences',
              'leftBranches',
              'rightBranches',
              'analogies',
              'concept_units',
              '_import_meta',
              '_import_hints',
              '_import_cmap_fit_view_pending',
              '_import_cmap_measured_relax_pending',
              '_mindmap_import_associations',
              '_doubleBubbleMapNodeSizes',
              '_doubleBubbleMeasureHints',
              'secondary',
              'llm_results',
            ].includes(key)
        )
      ),
      ...(result.metadata || {}),
    }

    if (carriedSession && ctx.data.value) {
      const record = ctx.data.value as Record<string, unknown>
      for (const [key, value] of Object.entries(carriedSession)) {
        if (record[key] === undefined) record[key] = value
      }
    }

    if (ctx.data.value && isThinkingMapLayoutType(diagramTypeValue)) {
      const layout = sanitizeThinkingMapLayoutOverrides(
        diagramTypeValue,
        ctx.data.value._diagram_layout
      )
      if (layout) ctx.data.value._diagram_layout = layout
      else delete ctx.data.value._diagram_layout
    }

    if (diagramTypeValue === 'mindmap' || diagramTypeValue === 'mind_map') {
      if (ctx.data.value) {
        materializeImportedMindMapAssociations(ctx.data.value, spec._mindmap_import_associations)
        hydrateMindMapCanvasStylesOnLoad(ctx.data.value, sessionCanvasMode)
        resyncMindMapConnectionStrokeColorsForActiveMode(
          diagramTypeValue,
          ctx.data.value.nodes,
          ctx.data.value.connections,
          sessionCanvasMode
        )
        rematerializeMindMapSummaryNodes(
          ctx.data.value,
          ctx.mindMapNodeWidths.value,
          ctx.mindMapNodeHeights.value
        )
      }
    }

    if (diagramTypeValue === 'concept_map' && ctx.data.value?.connections && ctx.data.value.nodes) {
      normalizeAllConceptMapTopicRootLabels(ctx.data.value.connections, ctx.data.value.nodes)
    }

    if (!structural && options?.emitLoaded !== false) {
      const loadedPayload = {
        diagramType: diagramTypeValue,
        skipFit: options?.skipFit === true,
      }
      if (ctx.emitDiagramEvents) {
        eventBus.emit('diagram:loaded', loadedPayload)
      } else {
        // Quiet / Showcase sessions: keep fit listeners on the private view bus.
        ctx.viewBus.emit('diagram:loaded', loadedPayload)
      }
    }
    if (diagramTypeValue === 'mindmap' || diagramTypeValue === 'mind_map') {
      markMindMapLoadStage('spec:load:done', {
        nodeCount: ctx.data.value?.nodes?.length ?? 0,
      })
    }
    return true
  }

  function getDoubleBubbleSpecFromData(): Record<string, unknown> | null {
    if (ctx.type.value !== 'double_bubble_map' || !ctx.data.value?.nodes?.length) return null
    const nodes = ctx.data.value.nodes
    let left = ''
    let right = ''
    const leftNode = nodes.find((n) => n.id === DOUBLE_BUBBLE_LEFT_TOPIC_ID)
    const rightNode = nodes.find((n) => n.id === DOUBLE_BUBBLE_RIGHT_TOPIC_ID)
    if (leftNode) left = learningSheetLayoutText(leftNode).trim()
    if (rightNode) right = learningSheetLayoutText(rightNode).trim()
    const roleNodes = (role: 'similarity' | 'leftDiff' | 'rightDiff') =>
      nodes
        .filter((n) => isDoubleBubbleRoleNode(n, role))
        .sort((a, b) => readDoubleBubbleIndex(a) - readDoubleBubbleIndex(b))
    const simNodes = roleNodes('similarity')
    const leftDiffNodes = roleNodes('leftDiff')
    const rightDiffNodes = roleNodes('rightDiff')
    const similarities = simNodes.map((n) => ({
      id: n.id,
      text: learningSheetLayoutText(n).trim(),
    }))
    const leftDifferences = leftDiffNodes.map((n) => ({
      id: n.id,
      text: learningSheetLayoutText(n).trim(),
    }))
    const rightDifferences = rightDiffNodes.map((n) => ({
      id: n.id,
      text: learningSheetLayoutText(n).trim(),
    }))
    // `size` is the original diameter. Painted capsules and ovals are wider;
    // feeding their DOM width back as the diameter grows blanks on every rebuild.
    const savedRadius = (node: DiagramNode): number | undefined => {
      const size = node.style?.size
      if (size != null && size > 0) return size / 2
      const box = ctx.nodeDimensions.value[node.id] ?? node.style
      if (!box?.width || !box.height) return undefined
      return Math.min(box.width, box.height) / 2
    }

    const _doubleBubbleMeasureHints: Record<string, DoubleBubbleMeasureHint> = {}

    function addMeasureHint(nodeId: string, n: (typeof nodes)[0] | undefined): void {
      if (!n?.style) return
      const { fontSize, fontWeight, fontFamily } = n.style
      if (fontSize == null && fontWeight == null && !fontFamily) return
      const hint: DoubleBubbleMeasureHint = {}
      if (fontSize != null) hint.fontSize = fontSize
      if (fontWeight != null) hint.fontWeight = fontWeight
      if (fontFamily) hint.fontFamily = fontFamily
      _doubleBubbleMeasureHints[nodeId] = hint
    }

    addMeasureHint(DOUBLE_BUBBLE_LEFT_TOPIC_ID, leftNode)
    addMeasureHint(DOUBLE_BUBBLE_RIGHT_TOPIC_ID, rightNode)
    for (const node of [...simNodes, ...leftDiffNodes, ...rightDiffNodes]) {
      addMeasureHint(node.id, node)
    }

    const _doubleBubbleMapNodeSizes: Record<string, unknown> = {}
    if (leftNode) {
      const r = savedRadius(leftNode)
      if (r != null) _doubleBubbleMapNodeSizes['leftTopicR'] = r
    }
    if (rightNode) {
      const r = savedRadius(rightNode)
      if (r != null) _doubleBubbleMapNodeSizes['rightTopicR'] = r
    }
    const simRadii = simNodes.map(savedRadius)
    if (simRadii.some((r) => r != null)) _doubleBubbleMapNodeSizes['simRadii'] = simRadii
    const leftDiffRadii = leftDiffNodes.map(savedRadius)
    if (leftDiffRadii.some((r) => r != null))
      _doubleBubbleMapNodeSizes['leftDiffRadii'] = leftDiffRadii
    const rightDiffRadii = rightDiffNodes.map(savedRadius)
    if (rightDiffRadii.some((r) => r != null))
      _doubleBubbleMapNodeSizes['rightDiffRadii'] = rightDiffRadii

    const gloss = (node: (typeof nodes)[0] | undefined): string =>
      node ? learningSheetLayoutSecondary(node).trim() : ''
    const secondary = {
      left: gloss(leftNode),
      right: gloss(rightNode),
      similarities: simNodes.map((node) => gloss(node)),
      leftDifferences: leftDiffNodes.map((node) => gloss(node)),
      rightDifferences: rightDiffNodes.map((node) => gloss(node)),
    }
    const hasSecondary = [
      secondary.left,
      secondary.right,
      ...secondary.similarities,
      ...secondary.leftDifferences,
      ...secondary.rightDifferences,
    ].some((line) => line.length > 0)
    const languages = (ctx.data.value as { languages?: unknown }).languages
    const bilingual = readDiagramLanguages({ languages }) !== null

    return {
      left,
      right,
      similarities,
      leftDifferences,
      rightDifferences,
      ...(hasSecondary || bilingual ? { secondary } : {}),
      ...(languages && typeof languages === 'object' ? { languages } : {}),
      ...(Object.keys(_doubleBubbleMapNodeSizes).length > 0 ? { _doubleBubbleMapNodeSizes } : {}),
      ...(Object.keys(_doubleBubbleMeasureHints).length > 0 ? { _doubleBubbleMeasureHints } : {}),
    }
  }

  function getSpecForSave(): Record<string, unknown> | null {
    if (!ctx.data.value) return null
    let nodes = ctx.data.value.nodes
    if (ctx.type.value === 'bubble_map' && nodes.length > 0) {
      nodes = recalculateBubbleMapLayout(
        nodes,
        ctx.nodeDimensions.value,
        readMindMapAdornments(ctx.data.value)
      )
    }
    if (ctx.type.value === 'tree_map' && nodes.length > 0) {
      nodes = recalculateTreeMapLayout(
        nodes,
        ctx.nodeDimensions.value,
        readMindMapAdornments(ctx.data.value)
      )
    }
    const spec: Record<string, unknown> = {
      type: ctx.type.value,
      nodes,
      connections: ctx.data.value.connections ?? [],
      _customPositions: ctx.data.value._customPositions,
      _node_styles: ctx.data.value._node_styles,
    }
    if (ctx.type.value === 'flow_map') {
      const dataRoot = ctx.data.value as Record<string, unknown>
      const topicNode = ctx.data.value.nodes.find((n) => n.id === 'flow-topic')
      spec.orientation = dataRoot.orientation ?? 'horizontal'
      spec.substepArrangement = resolveFlowMapSubstepArrangement(topicNode, dataRoot)
    }
    const dataRecord = ctx.data.value as Record<string, unknown>
    if (
      ctx.type.value === 'bridge_map' ||
      ctx.type.value === 'tree_map' ||
      ctx.type.value === 'brace_map'
    ) {
      if (dataRecord.dimension !== undefined) spec.dimension = dataRecord.dimension
      if (dataRecord.relating_factor !== undefined)
        spec.relating_factor = dataRecord.relating_factor
      if (Array.isArray(dataRecord.alternative_dimensions))
        spec.alternative_dimensions = dataRecord.alternative_dimensions
      if (Array.isArray(dataRecord.alternativeDimensions))
        spec.alternative_dimensions = dataRecord.alternativeDimensions
      if (Array.isArray(dataRecord.alternative_dimensions_secondary))
        spec.alternative_dimensions_secondary = dataRecord.alternative_dimensions_secondary
    }
    const hiddenAnswers = (ctx.data.value as { hiddenAnswers?: string[] }).hiddenAnswers
    const d = ctx.data.value as {
      isLearningSheet?: boolean
      is_learning_sheet?: boolean
      learningSheetShowAnswers?: boolean
      learning_sheet_show_answers?: boolean
    }
    const isLS = d?.isLearningSheet === true || d?.is_learning_sheet === true
    if (isLS) spec.is_learning_sheet = true
    if (
      isLS &&
      (d?.learningSheetShowAnswers === false || d?.learning_sheet_show_answers === false)
    ) {
      spec.learning_sheet_show_answers = false
    }
    if (hiddenAnswers?.length) spec.hiddenAnswers = hiddenAnswers
    const baseline = dataRecord.learningSheetBaseline ?? dataRecord.learning_sheet_baseline
    if (isLS && baseline && typeof baseline === 'object') {
      spec.learning_sheet_baseline = baseline
    }
    if (ctx.type.value === 'concept_map') {
      const fq = dataRecord.focus_question
      if (typeof fq === 'string' && fq.trim()) {
        spec.focus_question = fq.trim()
      }
    }
    if (ctx.type.value === 'mindmap' || ctx.type.value === 'mind_map') {
      const canvasMode = resolveSessionMindMapCanvasMode(ctx.mindMapCanvasMode.value)
      snapshotMindMapCanvasBucket(ctx.data.value, canvasMode)
      const canvasBuckets = ctx.data.value._mindmap_canvas
      if (canvasBuckets) {
        spec._mindmap_canvas = canvasBuckets
      }
      const collapsed = dataRecord._collapsed_paths
      if (Array.isArray(collapsed) && collapsed.length > 0) {
        spec._collapsed_paths = collapsed
      }
      if (ctx.data.value._mindmap_theme) {
        spec._mindmap_theme = ctx.data.value._mindmap_theme
      }
      if (ctx.data.value._mindmap_diagram_style) {
        spec._mindmap_diagram_style = ctx.data.value._mindmap_diagram_style
      }
      const layout = compactMindMapLayoutOverrides(
        resolveMindMapLayout(ctx.data.value._mindmap_layout)
      )
      if (layout) {
        spec._mindmap_layout = layout
      }
      if (ctx.data.value._mindmap_branch_numbering === true) {
        spec._mindmap_branch_numbering = true
        spec._mindmap_branch_numbering_prefix = ctx.data.value._mindmap_branch_numbering_prefix
        spec._mindmap_branch_numbering_nested = ctx.data.value._mindmap_branch_numbering_nested
      }
      const summaries = dataRecord._mindmap_summaries
      if (Array.isArray(summaries) && summaries.length > 0) {
        spec._mindmap_summaries = summaries
      }
      const adornments = dataRecord._mindmap_adornments
      if (adornments && typeof adornments === 'object') {
        spec._mindmap_adornments = adornments
      }
    } else if (isThinkingMapDiagramType(ctx.type.value)) {
      if (ctx.data.value._mindmap_theme) {
        spec._mindmap_theme = ctx.data.value._mindmap_theme
      }
      const adornments = dataRecord._mindmap_adornments
      if (adornments && typeof adornments === 'object') {
        spec._mindmap_adornments = adornments
      }
      if (isThinkingMapLayoutType(ctx.type.value)) {
        const layout = compactThinkingMapLayoutOverrides(
          ctx.type.value,
          resolveThinkingMapLayout(ctx.type.value, ctx.data.value._diagram_layout)
        )
        if (layout) spec._diagram_layout = layout
      }
    }
    const attribution = readLlmExportAttribution(dataRecord)
    if (attribution) {
      spec[LLM_EXPORT_ATTRIBUTION_KEY] = attribution
    }
    const languages = readDiagramLanguages(dataRecord)
    if (languages) spec.languages = languages
    return spec
  }

  function buildFlowMapSpecFromNodes(): Record<string, unknown> | null {
    if (!ctx.data.value || ctx.type.value !== 'flow_map') return null
    const topicNode = ctx.data.value.nodes.find((n) => n.id === 'flow-topic')
    const title = topicNode?.text ?? (ctx.data.value as Record<string, unknown>).title ?? ''
    const collected = collectFlowMapSpecFromNodes(ctx.data.value.nodes)
    const dataRoot = ctx.data.value as Record<string, unknown>
    const orientation = dataRoot.orientation ?? 'horizontal'
    const substepArrangement = resolveFlowMapSubstepArrangement(topicNode, dataRoot)
    const byId = new Map(ctx.data.value.nodes.map((node) => [node.id, node]))
    const lineOf = (id: string | undefined): string => {
      const node = byId.get(id ?? '')
      return node ? learningSheetLayoutSecondary(node).trim() : ''
    }
    const secondary = {
      title: String(topicNode?.textSecondary ?? '').trim(),
      steps: collected.steps.map((step) => lineOf(step.id)),
      substeps: collected.substeps.map((group) => ({
        substeps: group.substeps.map((child) =>
          lineOf(typeof child === 'string' ? undefined : child.id)
        ),
      })),
    }
    const hasSecondary =
      secondary.title.length > 0 ||
      secondary.steps.some((line) => line.length > 0) ||
      secondary.substeps.some((group) => group.substeps.some((line) => line.length > 0))
    const languages = (ctx.data.value as { languages?: unknown }).languages
    const bilingual = readDiagramLanguages({ languages }) !== null
    return {
      title,
      steps: collected.steps,
      substeps: collected.substeps,
      orientation,
      substepArrangement,
      ...(hasSecondary || bilingual ? { secondary } : {}),
      ...(languages && typeof languages === 'object' ? { languages } : {}),
    }
  }

  function loadDefaultTemplate(diagramTypeValue: DiagramType): boolean {
    // Always rebuild blanks so template edits (and HMR) are not stuck behind CACHE.
    clearDefaultTemplateCache()
    const template = defaultTemplateForUi(diagramTypeValue, useUIStore())
    if (!template) return false
    return loadFromSpec(template, diagramTypeValue)
  }

  function mergeGranularUpdate(
    updatedNodes?: Array<Record<string, unknown>>,
    updatedConnections?: Array<Record<string, unknown>>,
    deletedNodeIds?: string[],
    deletedConnectionIds?: string[]
  ): boolean {
    if (!ctx.data.value) return false

    const liveNodes = ctx.data.value.nodes
    const mindMap = ctx.type.value === 'mindmap' || ctx.type.value === 'mind_map'
    const divergentLive = new Map<string, string>()
    const remapPatchId = (hint: string): string => {
      const bound = divergentLive.get(hint)
      if (bound) return bound
      if (mindMap) {
        return resolveMindMapAliasId(hint, liveNodes) ?? hint
      }
      return resolveThinkingMapAliasId(ctx.type.value, hint, liveNodes) ?? hint
    }
    const deletedHints = deletedNodeIds ? deletedNodeIds.filter(Boolean).map(remapPatchId) : []
    const deletedThisBatch = new Set(deletedHints)

    if (deletedHints.length > 0) {
      const toDelete = new Set(deletedHints)
      ctx.data.value.nodes = ctx.data.value.nodes.filter((n) => !toDelete.has(n.id))
    }

    if (deletedConnectionIds && deletedConnectionIds.length > 0) {
      const toDelete = new Set(deletedConnectionIds.filter(Boolean))
      if (ctx.data.value.connections) {
        ctx.data.value.connections = ctx.data.value.connections.filter(
          (c) => !toDelete.has((c as unknown as Record<string, unknown>).id as string)
        )
      }
    }

    if (updatedNodes && updatedNodes.length > 0) {
      for (const updatedNode of updatedNodes) {
        const rawId = updatedNode.id as string
        if (!rawId) continue
        const patchData =
          updatedNode.data != null && typeof updatedNode.data === 'object'
            ? (updatedNode.data as Record<string, unknown>)
            : undefined
        const nodeId = mindMap
          ? (resolveMindMapPatchTargetId(rawId, patchData, liveNodes) ?? rawId)
          : remapPatchId(rawId)
        if (deletedThisBatch.has(nodeId)) continue
        if (nodeId !== rawId) {
          divergentLive.set(rawId, nodeId)
          updatedNode.id = nodeId
        }

        const existingIndex = ctx.data.value.nodes.findIndex((n) => n.id === nodeId)
        if (existingIndex >= 0) {
          const previous = ctx.data.value.nodes[existingIndex]
          const merged = {
            ...previous,
            ...updatedNode,
          } as DiagramNode
          if (mindMap && nodeId !== rawId) {
            merged.data = stampCollabMindMapPeers(
              previous?.data,
              merged.data,
              rawId,
              patchData,
              nodeId
            )
          }
          // Keep data.label in sync with text so vue-flow nodes always render
          // the latest label regardless of spread order in diagramNodeToVueFlowNode.
          if (typeof merged.text === 'string' && merged.data != null) {
            ;(merged.data as Record<string, unknown>).label = merged.text
          }
          ctx.data.value.nodes[existingIndex] = merged
        } else if (!mindMap || mindMapPatchCarriesBranchIdentity(updatedNode)) {
          const newNode = { ...updatedNode } as unknown as DiagramNode
          if (typeof newNode.text === 'string' && newNode.data != null) {
            ;(newNode.data as Record<string, unknown>).label = newNode.text
          }
          ctx.data.value.nodes.push(newNode)
        }
      }
    }

    if (updatedConnections && updatedConnections.length > 0) {
      for (const updatedConn of updatedConnections) {
        const remapped = remapCollabConnectionEndpoints(updatedConn, remapPatchId)

        let conns: Connection[]
        if (ctx.data.value.connections) {
          conns = ctx.data.value.connections
        } else {
          conns = []
          ctx.data.value.connections = conns
        }

        spliceCollabConnection(
          conns as Array<{ id?: string; source?: string; target?: string }>,
          remapped
        )
      }
    }

    if (ctx.type.value === 'concept_map' && ctx.data.value?.connections && ctx.data.value.nodes) {
      normalizeAllConceptMapTopicRootLabels(ctx.data.value.connections, ctx.data.value.nodes)
    }

    const nodeIdSet = new Set(ctx.data.value.nodes.map((n) => n.id))
    if (ctx.data.value.connections?.length) {
      ctx.data.value.connections = ctx.data.value.connections.filter(
        (c) => nodeIdSet.has(c.source) && nodeIdSet.has(c.target)
      )
    }

    if (ctx.type.value === 'mindmap' || ctx.type.value === 'mind_map') {
      const styles = ctx.data.value._node_styles
      const migrated = migrateMindMapIdentityIds(
        ctx.data.value.nodes,
        ctx.data.value.connections ?? [],
        styles
      )
      ctx.data.value.nodes = migrated.nodes
      ctx.data.value.connections = migrated.connections
      if (migrated.nodeStyles) {
        ctx.data.value._node_styles = migrated.nodeStyles
      }
      const collapsed = collapseDuplicateMindMapNodes(
        ctx.data.value.nodes,
        ctx.data.value.connections ?? [],
        ctx.data.value._node_styles
      )
      ctx.data.value.nodes = collapsed.nodes
      ctx.data.value.connections = collapsed.connections
      if (collapsed.nodeStyles) {
        ctx.data.value._node_styles = collapsed.nodeStyles
      }
    }

    const hadRemoteEdit =
      Boolean(updatedNodes?.length) ||
      Boolean(updatedConnections?.length) ||
      Boolean(deletedNodeIds?.length) ||
      Boolean(deletedConnectionIds?.length)
    if (hadRemoteEdit) {
      clearLlmExportAttribution(ctx.data.value as Record<string, unknown>)
    }
    return true
  }

  return {
    loadFromSpec,
    getDoubleBubbleSpecFromData,
    getSpecForSave,
    buildFlowMapSpecFromNodes,
    loadDefaultTemplate,
    mergeGranularUpdate,
  }
}
