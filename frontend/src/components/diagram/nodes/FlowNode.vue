<script setup lang="ts">
/**
 * FlowNode - Step node for flow maps
 * Represents sequential steps in a process flow
 * Supports inline text editing on double-click
 * Uses mindmap branch color palette for multi-flow map causes/effects
 */
import { computed, inject, nextTick, onMounted, ref } from 'vue'

import { Handle, Position } from '@vue-flow/core'

import { X } from '@lucide/vue'

import { useLanguage } from '@/composables'
import { eventBus } from '@/composables/core/useEventBus'
import { useTheme } from '@/composables/core/useTheme'
import { useDiagramNodeTextReadonly } from '@/composables/diagram/useDiagramNodeTextReadonly'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import { useThinkingMapImageFit } from '@/composables/diagram/useThinkingMapImageFit'
import { useThinkingMapTypographyRemeasure } from '@/composables/diagram/useThinkingMapTypographyRemeasure'
import { useNodeDimensions } from '@/composables/editor/useNodeDimensions'
import { useLearningSheetBlankFrame } from '@/composables/mindMap/useLearningSheetBlankFrame'
import { MIND_MAP_GEOMETRY } from '@/config/mindMapGeometry'
import { MIND_MAP_RAINBOW_TOPIC_COLORS } from '@/config/mindMapVibrantThemes'
import { getMindmapBranchColor } from '@/config/mindmapColors'
import { readFlowMapLayout, readMultiFlowMapLayout } from '@/config/thinkingMapLayoutOverrides'
import { diagramPaintFontFamily } from '@/fonts/diagramCanvasFonts'
import type { MindGraphNodeProps } from '@/types'
import { getBorderStyleProps } from '@/utils/borderStyleUtils'
import { DIAGRAM_NODE_FONT_STACK } from '@/utils/diagramNodeFontStack'
import { isFlowMapStepNode } from '@/utils/flowMapIdentity'
import { flowPillContentMaxPx } from '@/utils/flowPillBox'
import { labelWithNodeIcon } from '@/utils/mindMapAdornments'
import { resolveThinkingMapDisplayMaxWidthPx } from '@/utils/mindMapTextWrap'
import { isMultiFlowCauseNode, isMultiFlowEffectNode } from '@/utils/multiFlowMapIdentity'
import { paintNodeShape } from '@/utils/nodeShapeStyle'
import {
  THINKING_MAP_LEAF_TEXT,
  thinkingMapBorderWidth,
  thinkingMapBoxPadding,
  thinkingMapDisplayedFontSize,
} from '@/utils/thinkingMapChrome'
import { thinkingMapDisplayedNodeColors } from '@/utils/thinkingMapNodePaint'

import InlineEditableText from './InlineEditableText.vue'
import NodeShapeUnderline from './NodeShapeUnderline.vue'

const props = defineProps<MindGraphNodeProps>()
const { fitBox } = useThinkingMapImageFit(() => props.id)

const flowNodeRef = ref<HTMLElement | null>(null)
const { reportDimensions } = useNodeDimensions(flowNodeRef, props.id)

const { t } = useLanguage()

// Get theme defaults matching old StyleManager
const { getNodeStyle } = useTheme({
  diagramType: computed(() => props.data.diagramType),
})

const defaultStyle = computed(() => getNodeStyle('step'))

// Flow map and multi-flow map use pill shape (fully rounded ends)
const isFlowMap = computed(() => props.data.diagramType === 'flow_map')
const isPillShape = computed(
  () => props.data.diagramType === 'multi_flow_map' || props.data.diagramType === 'flow_map'
)
const isMultiFlowMap = computed(() => props.data.diagramType === 'multi_flow_map')
// For multi-flow map: causes connect from right, effects connect to left
const isCause = computed(
  () => isMultiFlowMap.value && isMultiFlowCauseNode({ id: props.id, data: props.data })
)
const isEffect = computed(
  () => isMultiFlowMap.value && isMultiFlowEffectNode({ id: props.id, data: props.data })
)

// Per-group color from mindmap palette for flow map steps and multi-flow map causes/effects
const groupColor = computed(() => {
  const idx = props.data.groupIndex as number | undefined
  return idx !== undefined && (isFlowMap.value || isMultiFlowMap.value)
    ? getMindmapBranchColor(idx)
    : null
})

const themeNodePaint = computed(() => {
  const node = props.data.originalNode
  if (!node) return null
  return thinkingMapDisplayedNodeColors(
    props.data.diagramType,
    diagramStore.data?._mindmap_theme,
    node,
    props.data.style,
    diagramStore.data?.connections
  )
})

const nodeStyle = computed(() => {
  const color = groupColor.value
  const borderColor =
    themeNodePaint.value?.borderColor ||
    props.data.style?.borderColor ||
    color?.border ||
    defaultStyle.value.borderColor ||
    MIND_MAP_RAINBOW_TOPIC_COLORS.topicBorderColor
  const borderWidth = thinkingMapBorderWidth(
    themeNodePaint.value?.borderWidth,
    props.data.style?.borderWidth,
    defaultStyle.value.borderWidth ?? MIND_MAP_GEOMETRY.borderWidth
  )
  const borderStyle = props.data.style?.borderStyle || 'solid'
  const backgroundColor =
    themeNodePaint.value?.backgroundColor ||
    props.data.style?.backgroundColor ||
    color?.fill ||
    defaultStyle.value.backgroundColor ||
    '#ffffff'

  const baseStyle = {
    backgroundColor,
    color:
      themeNodePaint.value?.textColor ||
      props.data.style?.textColor ||
      defaultStyle.value.textColor ||
      THINKING_MAP_LEAF_TEXT,
    fontFamily: diagramPaintFontFamily(props.data.style?.fontFamily, DIAGRAM_NODE_FONT_STACK),
    fontSize: `${thinkingMapDisplayedFontSize(props.data.style?.fontSize, themeNodePaint.value?.fontSize ?? defaultStyle.value.fontSize ?? MIND_MAP_GEOMETRY.branchFontSize)}px`,
    padding: thinkingMapBoxPadding(true),
    boxShadow: MIND_MAP_GEOMETRY.branchShadow,
    fontWeight: props.data.style?.fontWeight || defaultStyle.value.fontWeight || 'normal',
    fontStyle: props.data.style?.fontStyle || 'normal',
    textDecoration: props.data.style?.textDecoration || 'none',
    ...getBorderStyleProps(borderColor, borderWidth, borderStyle, {
      backgroundColor,
    }),
  }
  const shapedStyle = paintNodeShape(
    baseStyle,
    props.data.style?.nodeShape,
    borderColor,
    isPillShape.value ? '9999px' : `${props.data.style?.borderRadius || 4.5}px`
  )
  if (props.data.style?.nodeShape === 'underline') {
    shapedStyle.minHeight = 0
    shapedStyle.boxShadow = 'none'
    shapedStyle.padding = '0'
  }

  // Add dynamic width when editing (multi-flow map only)
  if (isMultiFlowMap.value && dynamicWidth.value !== null) {
    return {
      ...shapedStyle,
      width: `${dynamicWidth.value}px`,
      minWidth: `${dynamicWidth.value}px`,
    }
  }

  // Multi-flow map: use layout width so full text displays (not fixed 140px)
  if (isMultiFlowMap.value && layoutWidth.value !== null) {
    return {
      ...shapedStyle,
      width: `${layoutWidth.value}px`,
      minWidth: `${layoutWidth.value}px`,
    }
  }

  // Flow map: stretch to cover a substep row when layout stamped a width.
  if (isFlowMap.value) {
    if (layoutWidth.value !== null) {
      return {
        ...shapedStyle,
        width: `${layoutWidth.value}px`,
        minWidth: `${layoutWidth.value}px`,
        minHeight:
          props.data.style?.nodeShape === 'underline' ? 0 : `${MIND_MAP_GEOMETRY.minHeight}px`,
        maxWidth: `${readFlowMapLayout().stepMaxWidth}px`,
      }
    }
    return {
      ...shapedStyle,
      width: 'max-content',
      minWidth: '120px',
      minHeight:
        props.data.style?.nodeShape === 'underline' ? 0 : `${MIND_MAP_GEOMETRY.minHeight}px`,
      maxWidth: `${readFlowMapLayout().stepMaxWidth}px`,
    }
  }

  return shapedStyle
})

const underlineBottomHandleStyle = computed(() => {
  if (props.data.style?.nodeShape !== 'underline') return undefined
  return {
    top: 'auto',
    bottom: '1px',
    transform: 'translate(-50%, 50%)',
  }
})

const shapeLineColor = computed(() => {
  const color = groupColor.value
  return (
    themeNodePaint.value?.borderColor ||
    props.data.style?.borderColor ||
    color?.border ||
    defaultStyle.value.borderColor ||
    MIND_MAP_RAINBOW_TOPIC_COLORS.topicBorderColor
  )
})

const flowMaxWidth = computed(() => {
  if (!isPillShape.value) return '200px'

  const label = labelWithNodeIcon(
    diagramStore.data,
    props.id,
    ((props.data.label as string) || '').trim(),
    diagramStore.data?.connections
  )
  const fontSize =
    parseFloat(nodeStyle.value.fontSize as string) || MIND_MAP_GEOMETRY.branchFontSize
  const fontWeight = String(nodeStyle.value.fontWeight || 'normal')
  const fontFamily = String(nodeStyle.value.fontFamily || DIAGRAM_NODE_FONT_STACK)
  return `${resolveThinkingMapDisplayMaxWidthPx(
    label,
    fontSize,
    isFlowMap.value ? readFlowMapLayout().stepWrap : readMultiFlowMapLayout().causeEffectWrap,
    {
      fontWeight,
      fontFamily,
      ...(isFlowMap.value
        ? { columnCeiling: flowPillContentMaxPx(readFlowMapLayout().stepMaxWidth) }
        : {}),
    }
  )}px`
})

// Inline editing state
const isEditing = ref(false)

// Hover state for delete button (only for multi-flow map)
const isHovering = ref(false)

// Dynamic width for editing
const dynamicWidth = ref<number | null>(null)

const diagramStore = useDiagramSession()
const blankFrame = useLearningSheetBlankFrame(
  () => props.id,
  () => props.data
)
const isTextReadonly = useDiagramNodeTextReadonly(() => props.data.hidden === true)

// Layout width from recalculateMultiFlowMapLayout / flow-map substep row stretch.
const layoutWidth = computed(() => {
  if ((!isMultiFlowMap.value && !isFlowMap.value) || dynamicWidth.value !== null) return null
  const fromData = props.data.style?.width ?? props.data.style?.minWidth
  if (typeof fromData === 'number' && fromData > 0) return fromData
  const node = diagramStore.vueFlowNodes.find((n) => n.id === props.id)
  const style = node?.style as { width?: number; minWidth?: number } | undefined
  const w = style?.width ?? style?.minWidth
  return typeof w === 'number' && w > 0 ? w : null
})

/**
 * After display mode shows markdown/KaTeX, flush the DOM size into Pinia
 * nodeDimensions. Multi-flow waits one more frame for the column width it gets
 * from the layout pass.
 */
async function remeasureFlowNodeBox(): Promise<void> {
  await nextTick()
  if (typeof document !== 'undefined' && document.fonts?.ready) {
    await document.fonts.ready
  }
  await nextTick()
  if (isMultiFlowMap.value) {
    await new Promise<void>((resolve) => {
      requestAnimationFrame(() => resolve())
    })
  }
  reportDimensions()
}

useThinkingMapTypographyRemeasure({
  enabled: () => (isFlowMap.value || isMultiFlowMap.value) && !isEditing.value,
  style: () => props.data.style,
  remeasure: remeasureFlowNodeBox,
})

onMounted(() => {
  if (isPillShape.value) {
    void remeasureFlowNodeBox()
  }
})

function handleTextSave(newText: string, textSecondary?: string) {
  isEditing.value = false
  dynamicWidth.value = null // Reset width after saving

  eventBus.emit('node:text_updated', {
    nodeId: props.id,
    text: newText,
    ...(textSecondary !== undefined ? { textSecondary } : {}),
  })

  if (isMultiFlowMap.value) {
    void remeasureFlowNodeBox()
  }
}

function handleEditCancel() {
  isEditing.value = false
  dynamicWidth.value = null // Reset width after canceling
}

function handleWidthChange(width: number) {
  // Update node width dynamically as user types
  // Add padding to account for node padding (px-5 = 20px on each side = 40px total)
  dynamicWidth.value = width + 40
}

function handleDeleteClick(event: MouseEvent) {
  event.stopPropagation()
  if (diagramStore.removeNode(props.id)) {
    diagramStore.pushHistory(t('diagram.history.deleteNode'))
  }
}

const branchMove = inject<{
  onBranchMovePointerDown: (
    nodeId: string,
    isEditing: boolean,
    clientX?: number,
    clientY?: number,
    fromTouch?: boolean,
    mouseButton?: number
  ) => boolean
  onBranchMovePointerUp: (mouseButton?: number) => void
}>('branchMove', { onBranchMovePointerDown: () => false, onBranchMovePointerUp: () => {} })

const supportsBranchMove = computed(() => {
  if (isFlowMap.value) {
    return isFlowMapStepNode({ id: props.id, type: props.type, data: props.data })
  }
  if (isMultiFlowMap.value) return isCause.value || isEffect.value
  return false
})

function handleBranchMovePointerDown(event: MouseEvent): void {
  if (supportsBranchMove.value) {
    branchMove.onBranchMovePointerDown(
      props.id,
      isEditing.value,
      event.clientX,
      event.clientY,
      false,
      event.button
    )
  }
}

function handleBranchMoveTouchStart(event: TouchEvent): void {
  if (!supportsBranchMove.value || event.touches.length !== 1) return
  const touch = event.touches[0]
  const consumed = branchMove.onBranchMovePointerDown(
    props.id,
    isEditing.value,
    touch.clientX,
    touch.clientY,
    true
  )
  if (consumed) {
    event.stopPropagation()
  }
}

function handleBranchMovePointerUp(event: MouseEvent): void {
  if (supportsBranchMove.value) {
    branchMove.onBranchMovePointerUp(event.button)
  }
}
</script>

<template>
  <div
    ref="flowNodeRef"
    class="flow-node flex items-center justify-center px-5 py-3 border-solid cursor-grab select-none relative"
    :class="{ 'pill-shape': isPillShape, 'multi-flow-map-node': isMultiFlowMap }"
    :style="[fitBox(nodeStyle), blankFrame]"
    @mouseenter="isHovering = true"
    @mouseleave="isHovering = false"
    @mousedown.capture="handleBranchMovePointerDown"
    @mouseup.capture="handleBranchMovePointerUp"
    @touchstart.passive.capture="handleBranchMoveTouchStart"
  >
    <NodeShapeUnderline
      v-if="data.style?.nodeShape === 'underline'"
      :color="shapeLineColor"
    />
    <!-- Delete button - positioned using Vue Flow handle positioning system (Top + Right) -->
    <!-- Positioned at top-right corner using same absolute positioning as handles -->
    <button
      v-if="isMultiFlowMap && isHovering"
      class="delete-button"
      :class="{ 'pointer-events-none': isEditing }"
      @click="handleDeleteClick"
      @mousedown.stop
    >
      <X class="w-4 h-4" />
    </button>

    <InlineEditableText
      :text="data.label || ''"
      :readonly="isTextReadonly"
      :node-id="id"
      :is-editing="isEditing"
      :max-width="flowMaxWidth"
      :text-align="data.style?.textAlign || 'center'"
      :text-decoration="data.style?.textDecoration || 'none'"
      :truncate="!isPillShape"
      :auto-wrap="isPillShape"
      render-markdown
      @save="handleTextSave"
      @cancel="handleEditCancel"
      @close="handleEditCancel"
      @edit-start="isEditing = true"
      @width-change="handleWidthChange"
    />

    <!-- Connection handles for vertical flow (top-to-bottom between steps) -->
    <!-- Hide for multi-flow map (uses horizontal connections only) -->
    <Handle
      v-if="!isMultiFlowMap"
      id="top"
      type="target"
      :position="Position.Top"
      class="bg-blue-500!"
    />
    <Handle
      v-if="!isMultiFlowMap"
      id="bottom"
      type="source"
      :position="Position.Bottom"
      class="bg-blue-500!"
      :style="underlineBottomHandleStyle"
    />
    <!-- Connection handles for horizontal flow (left-to-right between steps) -->
    <!-- For multi-flow map: causes only have right handle, effects only have left handle -->
    <Handle
      v-if="!isMultiFlowMap || isEffect"
      id="left"
      type="target"
      :position="Position.Left"
      class="bg-blue-500!"
    />
    <!-- Return rows of a wrapped flow leave from the left and enter on the right. -->
    <Handle
      v-if="isFlowMap"
      id="left-source"
      type="source"
      :position="Position.Left"
      class="bg-blue-500!"
    />
    <Handle
      v-if="!isMultiFlowMap || isCause"
      id="right"
      type="source"
      :position="Position.Right"
      class="bg-blue-500!"
    />
    <Handle
      v-if="isFlowMap"
      id="right-target"
      type="target"
      :position="Position.Right"
      class="bg-blue-500!"
    />
    <!-- Secondary source handle on right side for substep connections (vertical mode) -->
    <!-- Hide for multi-flow map -->
    <Handle
      v-if="!isMultiFlowMap"
      id="substep-source"
      type="source"
      :position="Position.Right"
      class="bg-blue-400!"
    />
    <!-- Center source for flow map step-to-substep (connect to substep center) -->
    <Handle
      v-if="!isMultiFlowMap"
      id="center-source"
      type="source"
      :position="Position.Top"
      class="center-handle bg-blue-400!"
    />
  </div>
</template>

<style scoped>
.flow-node {
  /* Intrinsic fallback; layout may override via inline width/minWidth. */
  width: max-content;
  min-width: 120px;
  min-height: 50px;
  overflow: visible; /* Changed from hidden to visible so delete button isn't clipped */
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
  transition:
    box-shadow 0.2s ease,
    transform 0.15s ease,
    width 0.2s ease; /* Smooth width transition */
}

.flow-node:hover {
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15);
  transform: translateY(-1px);
}

.flow-node:active {
  cursor: grabbing;
  transform: translateY(0);
}

/* Hide handle dots visually while keeping them functional */
.flow-node :deep(.vue-flow__handle) {
  opacity: 0;
  border: none;
  background: transparent;
}

/* Center handle: position at node center */
.flow-node :deep(.center-handle) {
  left: 50% !important;
  top: 50% !important;
  right: auto !important;
  bottom: auto !important;
  transform: translate(-50%, -50%);
}

/* Delete button - positioned using Vue Flow handle positioning system */
/* Vue Flow handles use absolute positioning relative to node container */
/* For top-right: position at top: 0, right: 0, then offset by half button size */
.delete-button {
  position: absolute;
  top: -6px;
  right: -6px;
  width: 24px;
  height: 24px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  background-color: #ef4444;
  color: white;
  border: none;
  cursor: pointer;
  opacity: 0.8;
  transition:
    opacity 0.2s ease,
    transform 0.15s ease;
  box-shadow: 0 2px 4px rgba(0, 0, 0, 0.2);
  z-index: 10;
}

.delete-button:hover {
  background-color: #dc2626;
  opacity: 1;
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.3);
}

.delete-button:active {
  transform: scale(0.95);
}
</style>
