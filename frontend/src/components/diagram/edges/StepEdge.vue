<script setup lang="ts">
/**
 * StepEdge - Orthogonal step connection edge for tree maps
 * Creates T-shaped and L-shaped connectors with right-angle turns
 * Matches the old JS tree-renderer.js implementation
 *
 * Custom path calculation ensures consistent T-shape:
 * - Vertical line down from source
 * - Horizontal line at midpoint
 * - Vertical line down to target
 */
import { computed } from 'vue'

import { EdgeLabelRenderer, type EdgeProps, useVueFlow } from '@vue-flow/core'

import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import type { MindGraphEdgeData } from '@/types'
import { diagramEdgeStrokeStyle } from '@/utils/thinkingMapChrome'
import { TREE_DIMENSION_LABEL_ID, TREE_TOPIC_NODE_ID } from '@/utils/treeMapIdentity'
import { TREE_MAP_DIMENSION_GAP_BELOW } from '@/utils/treeMapLabelLayout'

const props = defineProps<EdgeProps<MindGraphEdgeData>>()
const diagramStore = useDiagramSession()
const { getEdges, getNodes } = useVueFlow(diagramStore.vueFlowId)

function nodeTopY(nodeId: string): number | undefined {
  const node = getNodes.value.find((item) => item.id === nodeId)
  if (!node) return undefined
  const positioned = node as { computedPosition?: { y: number }; position: { y: number } }
  return positioned.computedPosition?.y ?? positioned.position.y
}

// One bus for every step leaving the same source. A per-target midpoint
// stacks the bars when an underline node is a few pixels shorter.
function sharedTargetTop(targetY: number): number {
  const tops = getEdges.value
    .filter((edge) => edge.source === props.source && edge.type === 'step')
    .map((edge) => nodeTopY(edge.target))
    .filter((y): y is number => y !== undefined)
  return tops.length ? Math.min(...tops) : targetY
}

// Calculate custom orthogonal path for consistent T-shape
// Path: source -> down to midY -> horizontal to targetX -> down to target
const path = computed(() => {
  const { sourceX, sourceY, targetX, targetY } = props
  const nearestTop = sharedTargetTop(targetY)
  const label =
    props.source === TREE_TOPIC_NODE_ID
      ? getNodes.value.find((node) => node.id === TREE_DIMENSION_LABEL_ID)
      : undefined
  const top = label ? nodeTopY(label.id) : undefined
  const height = label?.dimensions?.height ?? 0
  const bottom =
    top !== undefined && height > 0 ? top + height : nearestTop - TREE_MAP_DIMENSION_GAP_BELOW
  const clearLabel = top !== undefined && top >= sourceY && bottom > top && bottom < nearestTop
  const midY = ((clearLabel ? bottom : sourceY) + nearestTop) / 2

  // Interrupt even a straight stem: the dimension label has a transparent background.
  const stem = clearLabel
    ? `M ${sourceX} ${sourceY} L ${sourceX} ${top} M ${sourceX} ${bottom}`
    : `M ${sourceX} ${sourceY}`
  const edgePath =
    Math.abs(sourceX - targetX) < 1
      ? `${stem} L ${targetX} ${targetY}`
      : `${stem} L ${sourceX} ${midY} L ${targetX} ${midY} L ${targetX} ${targetY}`

  // Label position at midpoint
  const labelX = (sourceX + targetX) / 2
  const labelY = midY

  return { edgePath, labelX, labelY }
})

const edgeStyle = computed(() => ({
  ...diagramEdgeStrokeStyle(
    props.data?.diagramType,
    props.data?.style?.strokeColor,
    props.data?.style?.strokeWidth,
    '#bbb',
    2
  ),
  strokeDasharray: props.data?.style?.strokeDasharray || 'none',
  strokeLinecap: 'butt' as const,
  strokeLinejoin: 'miter' as const,
}))
</script>

<template>
  <path
    :id="id"
    class="vue-flow__edge-path step-edge"
    :d="path.edgePath"
    :style="edgeStyle"
  />

  <!-- Edge label -->
  <EdgeLabelRenderer v-if="data?.label">
    <div
      class="edge-label absolute bg-white px-2 py-1 rounded text-xs text-gray-600 shadow-sm pointer-events-none"
      :style="{
        transform: `translate(-50%, -50%) translate(${path.labelX}px, ${path.labelY}px)`,
      }"
    >
      {{ data.label }}
    </div>
  </EdgeLabelRenderer>
</template>

<style scoped>
.step-edge {
  fill: none;
  transition: stroke 0.2s ease;
}

.step-edge:hover {
  stroke: #999;
}

.edge-label {
  font-size: 11px;
  white-space: nowrap;
}
</style>
