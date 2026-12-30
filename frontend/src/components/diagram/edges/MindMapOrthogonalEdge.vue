<script setup lang="ts">
/**
 * MindMapOrthogonalEdge — 2px orthogonal connectors (decorative; not interactive).
 */
import { computed } from 'vue'

import { type EdgeProps, useVueFlow } from '@vue-flow/core'

import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import { useMindMapExportOutlineWireframeActive } from '@/composables/mindMap/useMindMapExportOutlineWireframe'
import { resolveMindMapNodeShape } from '@/config/mindMapDiagramStyles'
import {
  MIND_MAP_GEOMETRY,
  resolveMindMapTopicBorderColor,
  resolveMindMapTopicStemWidth,
} from '@/config/mindMapGeometry'
import {
  mindMapLayoutConnectionAnchorY,
  mindMapUnderlineStrokeWidth,
  readMindMapLayoutForMeasure,
} from '@/config/mindMapLayoutOverrides'
import type { MindGraphEdgeData, MindGraphNodeData, NodeStyle } from '@/types'
import { resolveMindMapEdgeEndpoint, resolveMindMapNodeStyle } from '@/utils/mindMapEdgeEndpoints'
import { mindMapNodeSide } from '@/utils/mindMapLocation'
import {
  buildMindMapBracketBusPath,
  computeMindMapSharedTrunkX,
} from '@/utils/mindMapOrthogonalPath'
import {
  mindMapOrthogonalSiblingGroupKey,
  mindMapOrthogonalSpineEdgeId,
} from '@/utils/mindMapOrthogonalSiblings'
import { resolveMindMapOutlineWireframeEdgeStroke } from '@/utils/mindMapOutlineWireframeStyle'

const props = defineProps<EdgeProps<MindGraphEdgeData>>()

const diagramStore = useDiagramSession()
const { nodes: vueFlowNodes } = useVueFlow(diagramStore.vueFlowId)
const exportOutlineActive = useMindMapExportOutlineWireframeActive()
const preservedNodeStyles = computed(
  () => (diagramStore.data?._node_styles ?? {}) as Record<string, NodeStyle>
)

/** Mind-map layout measurements — same source as recalculateMindMapV2ColumnPositions. */
const mindMapWidths = computed(() => diagramStore.mindMapNodeWidths as Record<string, number>)
const mindMapHeights = computed(() => diagramStore.mindMapNodeHeights as Record<string, number>)
const mindMapTopicActualWidth = computed(() => diagramStore.mindMapTopicActualWidth)
const fallbackDimensions = computed(
  () => diagramStore.nodeDimensions as Record<string, { width: number; height: number }>
)

function measuredSize(nodeId: string | undefined): { width: number; height: number } | undefined {
  if (!nodeId) return undefined
  const w = mindMapWidths.value[nodeId]
  const h = mindMapHeights.value[nodeId]
  const fallback = fallbackDimensions.value[nodeId]
  if (w === undefined && h === undefined && !fallback) return undefined
  return {
    width: w ?? fallback?.width,
    height: h ?? fallback?.height,
  }
}

/** Painted topic box for stem endpoints (not inflated layout column width). */
function topicStemSize(topicNode: (typeof vueFlowNodes.value)[number]): {
  width: number
  height: number
} {
  const estimateW = (topicNode.data?.estimatedWidth as number | undefined) ?? 120
  const topicMeasured = measuredSize('topic')
  const measuredW =
    mindMapTopicActualWidth.value ?? topicMeasured?.width ?? topicNode.dimensions?.width
  const width = resolveMindMapTopicStemWidth(measuredW, estimateW)

  const height =
    topicMeasured?.height ??
    topicNode.dimensions?.height ??
    (topicNode.data?.estimatedHeight as number | undefined) ??
    48

  return { width, height }
}

const diagramStyleId = computed(
  () => diagramStore.data?._mindmap_diagram_style as string | undefined
)

function nodeShape(
  node: (typeof vueFlowNodes.value)[number] | undefined,
  style: NodeStyle | undefined
) {
  if (!node) return 'rounded' as const
  return resolveMindMapNodeShape(
    {
      id: node.id,
      type: node.id === 'topic' ? 'topic' : 'branch',
      style,
    },
    diagramStyleId.value
  )
}

function edgeEndpoint(
  node: (typeof vueFlowNodes.value)[number] | undefined,
  role: 'source' | 'target',
  fallback: { x: number; y: number }
) {
  const style = resolveMindMapNodeStyle(
    node?.id,
    node?.data as MindGraphNodeData | undefined,
    preservedNodeStyles.value
  )
  return resolveMindMapEdgeEndpoint(
    node,
    role,
    fallback,
    style,
    measuredSize(node?.id),
    diagramStyleId.value
  )
}

const isFromTopic = computed(() => props.source === 'topic')

function branchSide(nodeId: string | undefined): 'left' | 'right' | null {
  if (!nodeId) return null
  return mindMapNodeSide(nodeId, {
    nodes: diagramStore.data?.nodes,
    connections: diagramStore.data?.connections,
  })
}

const siblingEdges = computed(() => {
  const key = mindMapOrthogonalSiblingGroupKey(props.source, props.target, branchSide)
  return diagramStore.mindMapOrthogonalSiblingsByGroup.get(key) ?? []
})

const topicAnchor = computed(() => {
  if (!isFromTopic.value) return null
  const topicNode = vueFlowNodes.value.find((n) => n.id === 'topic')
  if (!topicNode?.position) return null

  const { width: w, height: h } = topicStemSize(topicNode)

  const topicStyle = resolveMindMapNodeStyle(
    'topic',
    topicNode.data as MindGraphNodeData | undefined,
    preservedNodeStyles.value
  )
  const shape = nodeShape(topicNode, topicStyle)
  const side = branchSide(props.target)
  const baseX = side === 'left' ? topicNode.position.x : topicNode.position.x + w

  return edgeEndpoint(topicNode, 'source', {
    x: baseX,
    y: mindMapLayoutConnectionAnchorY(topicNode.position.y, h, shape),
  })
})

const sourceNode = computed(() => vueFlowNodes.value.find((n) => n.id === props.source))
const targetNode = computed(() => vueFlowNodes.value.find((n) => n.id === props.target))

const anchorPoint = computed(() => {
  if (topicAnchor.value) {
    return topicAnchor.value
  }
  return edgeEndpoint(sourceNode.value, 'source', {
    x: props.sourceX,
    y: props.sourceY,
  })
})

function resolveTargetPoint(
  node: (typeof vueFlowNodes.value)[number] | undefined,
  fallback: { x: number; y: number }
) {
  return edgeEndpoint(node, 'target', fallback)
}

const targetPoint = computed(() =>
  resolveTargetPoint(targetNode.value, {
    x: props.targetX,
    y: props.targetY,
  })
)

/** Resolve sibling join points once (shared by trunk X + bus Y + spine). */
const siblingTargetPoints = computed(() =>
  siblingEdges.value.map((edge) => {
    const node = vueFlowNodes.value.find((n) => n.id === edge.target)
    // Store sibling map is MindGraphEdge (no Vue Flow targetX/Y); resolve from nodes.
    const fallback =
      edge.target === props.target
        ? { x: props.targetX, y: props.targetY }
        : {
            x: node?.position?.x ?? props.targetX,
            y: node?.position?.y ?? props.targetY,
          }
    return resolveTargetPoint(node, fallback)
  })
)

const siblingTargetYs = computed(() => siblingTargetPoints.value.map((point) => point.y))

const siblingTargetXs = computed(() => siblingTargetPoints.value.map((point) => point.x))

/** One edge per sibling group paints the shared stem + spine + all stubs. */
const drawsBusSpine = computed(() => {
  const siblings = siblingEdges.value
  if (siblings.length <= 1) return true
  return mindMapOrthogonalSpineEdgeId(siblings) === props.id
})

const sharedTrunkX = computed(() => {
  return computeMindMapSharedTrunkX(anchorPoint.value.x, siblingTargetXs.value, targetPoint.value.x)
})

const targetNodeStyle = computed(() =>
  resolveMindMapNodeStyle(
    targetNode.value?.id,
    targetNode.value?.data as MindGraphNodeData | undefined,
    preservedNodeStyles.value
  )
)

const targetShape = computed(() => nodeShape(targetNode.value, targetNodeStyle.value))

const isSingleUnderlineChild = computed(
  () => siblingTargetYs.value.length === 1 && targetShape.value === 'underline'
)

const path = computed(() => {
  const from = anchorPoint.value
  const to = targetPoint.value
  const trunkX = sharedTrunkX.value
  const ys = siblingTargetYs.value

  const edgePath = buildMindMapBracketBusPath(from.x, from.y, to.x, to.y, trunkX, ys, {
    drawSpine: drawsBusSpine.value,
    siblingToXs: siblingTargetXs.value,
    singleUnderlineChild: isSingleUnderlineChild.value,
  })

  return {
    edgePath,
    labelX: trunkX,
    labelY: (from.y + to.y) / 2,
  }
})

const topicBorderColor = computed(() => {
  const topic = vueFlowNodes.value.find((n) => n.id === 'topic')
  const fromTopic = (topic?.data as MindGraphNodeData | undefined)?.style?.borderColor
  return fromTopic || resolveMindMapTopicBorderColor(null)
})

const edgeStrokeColor = computed(() =>
  exportOutlineActive.value ? resolveMindMapOutlineWireframeEdgeStroke() : topicBorderColor.value
)

const edgeStyle = computed(() => ({
  fill: 'none',
  stroke: edgeStrokeColor.value,
  strokeWidth: props.data?.style?.strokeWidth ?? readMindMapLayoutForMeasure().edgeStrokeWidth,
  strokeOpacity: exportOutlineActive.value ? 1 : MIND_MAP_GEOMETRY.edgeStrokeOpacity,
  strokeDasharray: props.data?.style?.strokeDasharray || 'none',
  strokeLinecap: 'butt' as const,
  strokeLinejoin: 'round' as const,
}))

/**
 * Underline bar for the target node, drawn here (in the SVG edge layer) instead of as an
 * HTML div in the node. Sharing the connector's SVG coordinate space means the join can
 * never seam under the fractional viewport transform (HTML and SVG layers snap to device
 * pixels independently). Spans the full node width at the same midline Y the connector
 * targets. The topic (no incoming edge) still paints its own HTML bar.
 */
const underlineBar = computed(() => {
  if (targetShape.value !== 'underline') return null
  const node = targetNode.value
  if (!node?.position) return null
  const size = measuredSize(node.id)
  const w =
    size?.width ??
    node.dimensions?.width ??
    (node.data?.estimatedWidth as number | undefined) ??
    readMindMapLayoutForMeasure().minWidth
  const y = targetPoint.value.y
  return { d: `M ${node.position.x} ${y} L ${node.position.x + w} ${y}` }
})

const underlineBarStyle = computed(() => ({
  fill: 'none',
  stroke: edgeStrokeColor.value,
  strokeWidth: mindMapUnderlineStrokeWidth(),
  strokeOpacity: exportOutlineActive.value ? 1 : MIND_MAP_GEOMETRY.edgeStrokeOpacity,
  strokeLinecap: 'butt' as const,
}))
</script>

<template>
  <path
    v-if="drawsBusSpine"
    class="mindmap-orthogonal-edge-hit"
    :d="path.edgePath"
    fill="none"
    pointer-events="stroke"
  />
  <path
    v-if="drawsBusSpine"
    :id="id"
    class="vue-flow__edge-path mindmap-orthogonal-edge"
    :d="path.edgePath"
    fill="none"
    :style="edgeStyle"
    pointer-events="none"
  />
  <path
    v-if="underlineBar"
    class="mindmap-underline-bar"
    :d="underlineBar.d"
    fill="none"
    :style="underlineBarStyle"
  />
</template>

<style scoped>
.mindmap-orthogonal-edge,
.mindmap-underline-bar {
  fill: none;
}

.mindmap-orthogonal-edge-hit {
  fill: none;
  stroke: transparent;
  stroke-width: 16;
  stroke-linecap: round;
  stroke-linejoin: round;
}
</style>
