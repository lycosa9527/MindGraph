<script setup lang="ts">
import { computed, toValue } from 'vue'

import type { GraphNode } from '@vue-flow/core'

import { useLanguage } from '@/composables/core/useLanguage'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import {
  getBranchMoveCircleStyle,
  getBranchMoveGhostStyle,
  getDropTargetStyle,
} from '@/composables/diagramCanvas'
import { dropPreviewShapeClass } from '@/composables/diagramCanvas/diagramCanvasZoomPaneStyles'
import type { MindMapBrainstormDragPreviewState } from '@/composables/diagramCanvas/useDiagramCanvasMindMapBrainstormDrop'
import type { DropTarget } from '@/composables/editor/useBranchMoveDrag'
import type { useBranchMoveDrag } from '@/composables/editor/useBranchMoveDrag'
import {
  NOVAK_CONCEPT_NODE_STYLE,
  resolveConceptMapEdgeStrokeColor,
  resolveConceptMapThemePalette,
} from '@/config/novakConceptMapStyle'
import type { MindGraphNode } from '@/types/vueflow'

type BranchMove = ReturnType<typeof useBranchMoveDrag>

const props = defineProps<{
  branchMove: BranchMove
  paletteDragPreview?: MindMapBrainstormDragPreviewState | null
  /** Returns current Vue Flow nodes (for branch-move drop target sizing). */
  getVueFlowNodes: () => GraphNode[]
  linkPreviewPath: string | null
  linkDragCursor: { x: number; y: number } | null
  linkDragTargetNodeId: string | null
  showConceptLinkPreview: boolean
  linkPreviewShowArrow: boolean
  linkPreviewNoLinkingPhrase?: boolean
  showLinkPreviewPill?: boolean
}>()

const diagramStore = useDiagramSession()
const { currentLanguage } = useLanguage()
const linkPreviewStroke = computed(() =>
  resolveConceptMapEdgeStrokeColor(diagramStore.data?._mindmap_theme)
)
const linkPreviewFill = computed(
  () =>
    resolveConceptMapThemePalette(diagramStore.data?._mindmap_theme)?.conceptBackgroundColor ??
    NOVAK_CONCEPT_NODE_STYLE.backgroundColor ??
    '#e9eefa'
)
const directLinkBadgeLabel = computed(() => {
  if (currentLanguage.value === 'zh') return '直连（无连接词）'
  if (currentLanguage.value === 'zh-tw') return '直連（無連接詞）'
  return 'Direct link'
})
const directLinkBadgeWidth = computed(() =>
  currentLanguage.value === 'zh' || currentLanguage.value === 'zh-tw' ? 108 : 74
)
const linkPreviewMidpoint = computed(() => {
  const path = props.linkPreviewPath
  if (!path) return null
  const match = /^M\s*(-?[\d.]+)[,\s]+(-?[\d.]+)\s+L\s*(-?[\d.]+)[,\s]+(-?[\d.]+)/.exec(path)
  if (!match) return null
  const x1 = Number(match[1])
  const y1 = Number(match[2])
  const x2 = Number(match[3])
  const y2 = Number(match[4])
  if ([x1, y1, x2, y2].some((v) => !Number.isFinite(v))) return null
  return { x: (x1 + x2) / 2, y: (y1 + y2) / 2 }
})

const dragState = computed(() => toValue(props.branchMove.state))

const paletteDrag = computed(() => props.paletteDragPreview ?? null)

const paletteGhostLayoutStyle = computed(() =>
  getBranchMoveGhostStyle({
    cursorPos: paletteDrag.value?.cursorPos ?? null,
    ghost: paletteDrag.value?.draggedGhost ?? null,
  })
)

const paletteDropTargetShapeClass = computed((): string => {
  const target = paletteDrag.value?.dropTarget
  if (!target) return ''
  const node = props.getVueFlowNodes().find((n) => n.id === target.nodeId) as
    MindGraphNode | undefined
  return dropPreviewShapeClass(node, target.type)
})

const ghostLayoutStyle = computed(() =>
  getBranchMoveGhostStyle({
    cursorPos: dragState.value.cursorPos,
    ghost: dragState.value.draggedGhost,
  })
)

const dropTargetShapeClass = computed((): string => {
  const target = dragState.value.dropTarget
  if (!target) return ''
  const node = props.getVueFlowNodes().find((n) => n.id === target.nodeId) as
    MindGraphNode | undefined
  return dropPreviewShapeClass(node, target.type)
})
</script>

<template>
  <div
    v-if="dragState.active && dragState.cursorPos"
    class="branch-move-overlay pointer-events-none"
    style="position: absolute; inset: 0; z-index: 1000"
  >
    <div
      v-if="dragState.draggedGhost && ghostLayoutStyle"
      class="branch-move-ghost"
      :class="[
        dragState.draggedGhost.shapeClass,
        dragState.draggedGhost.variant === 'underline'
          ? 'branch-move-ghost--underline'
          : 'branch-move-ghost--standard',
      ]"
      :style="{
        ...ghostLayoutStyle,
        backgroundColor: dragState.draggedGhost.backgroundColor,
        color: dragState.draggedGhost.textColor,
        borderColor: dragState.draggedGhost.borderColor,
        fontSize: dragState.draggedGhost.fontSize,
        fontWeight: dragState.draggedGhost.fontWeight,
        borderRadius: dragState.draggedGhost.borderRadius,
      }"
    >
      <span class="branch-move-ghost__label">{{ dragState.draggedGhost.label }}</span>
      <span
        v-if="dragState.draggedGhost.variant === 'underline'"
        class="branch-move-ghost__underline"
        :style="{ backgroundColor: dragState.draggedGhost.borderColor }"
      />
    </div>
    <div
      v-else
      class="branch-move-circle"
      :style="getBranchMoveCircleStyle(dragState)"
    />
    <div
      v-if="dragState.dropTarget"
      class="branch-move-drop-preview"
      :class="dropTargetShapeClass"
      :style="getDropTargetStyle(getVueFlowNodes, dragState.dropTarget as DropTarget)"
    />
  </div>
  <div
    v-if="paletteDrag?.active && paletteDrag.cursorPos"
    class="branch-move-overlay pointer-events-none"
    style="position: absolute; inset: 0; z-index: 1000"
  >
    <div
      v-if="paletteDrag.draggedGhost && paletteGhostLayoutStyle"
      class="branch-move-ghost"
      :class="[
        paletteDrag.draggedGhost.shapeClass,
        paletteDrag.draggedGhost.variant === 'underline'
          ? 'branch-move-ghost--underline'
          : 'branch-move-ghost--standard',
      ]"
      :style="{
        ...paletteGhostLayoutStyle,
        backgroundColor: paletteDrag.draggedGhost.backgroundColor,
        color: paletteDrag.draggedGhost.textColor,
        borderColor: paletteDrag.draggedGhost.borderColor,
        fontSize: paletteDrag.draggedGhost.fontSize,
        fontWeight: paletteDrag.draggedGhost.fontWeight,
        borderRadius: paletteDrag.draggedGhost.borderRadius,
      }"
    >
      <span class="branch-move-ghost__label">{{ paletteDrag.draggedGhost.label }}</span>
      <span
        v-if="paletteDrag.draggedGhost.variant === 'underline'"
        class="branch-move-ghost__underline"
        :style="{ backgroundColor: paletteDrag.draggedGhost.borderColor }"
      />
    </div>
    <div
      v-if="paletteDrag.dropTarget"
      class="branch-move-drop-preview"
      :class="paletteDropTargetShapeClass"
      :style="getDropTargetStyle(getVueFlowNodes, paletteDrag.dropTarget as DropTarget)"
    />
  </div>
  <svg
    v-if="linkPreviewPath && linkDragCursor && showConceptLinkPreview"
    class="concept-map-link-preview pointer-events-none"
    style="position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; z-index: 10"
  >
    <defs>
      <marker
        id="concept-map-link-preview-arrow"
        markerWidth="10"
        markerHeight="10"
        refX="8"
        refY="5"
        orient="auto"
        markerUnits="userSpaceOnUse"
      >
        <path
          d="M0,0 L0,10 L10,5 z"
          :fill="linkPreviewStroke"
          opacity="0.6"
        />
      </marker>
    </defs>
    <path
      :d="linkPreviewPath"
      fill="none"
      :stroke="linkPreviewStroke"
      stroke-width="2"
      :opacity="linkPreviewNoLinkingPhrase ? 0.85 : 0.6"
      :marker-end="linkPreviewShowArrow ? 'url(#concept-map-link-preview-arrow)' : undefined"
    />
    <g
      v-if="linkPreviewNoLinkingPhrase && linkPreviewMidpoint"
      class="concept-map-direct-link-badge"
      :transform="`translate(${linkPreviewMidpoint.x}, ${linkPreviewMidpoint.y - 16})`"
    >
      <rect
        :x="-directLinkBadgeWidth / 2"
        y="-11"
        :width="directLinkBadgeWidth"
        height="22"
        rx="11"
        ry="11"
        fill="#ffffff"
        :stroke="linkPreviewStroke"
        stroke-width="1.2"
        opacity="0.95"
      />
      <text
        x="0"
        y="4"
        text-anchor="middle"
        font-size="11"
        font-weight="600"
        :fill="linkPreviewStroke"
      >
        {{ directLinkBadgeLabel }}
      </text>
    </g>
    <rect
      v-if="showLinkPreviewPill !== false && !linkDragTargetNodeId"
      :x="linkDragCursor.x - 40"
      :y="linkDragCursor.y - 18"
      width="80"
      height="36"
      rx="10"
      ry="10"
      :fill="linkPreviewFill"
      :stroke="linkPreviewStroke"
      stroke-width="2"
      class="concept-map-link-preview-pill"
      opacity="0.7"
    />
  </svg>
</template>
