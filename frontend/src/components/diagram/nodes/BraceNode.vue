<script setup lang="ts">
/**
 * BraceNode - Part node for brace maps
 * Represents parts in a part-whole relationship
 * Supports inline text editing on double-click
 * Uses mindmap branch color palette for part/subpart groups (like double bubble map)
 */
import { computed, inject, ref } from 'vue'

import { Handle, Position } from '@vue-flow/core'

import { eventBus } from '@/composables/core/useEventBus'
import { useTheme } from '@/composables/core/useTheme'
import { useDiagramNodeTextReadonly } from '@/composables/diagram/useDiagramNodeTextReadonly'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import { useThinkingMapImageFit } from '@/composables/diagram/useThinkingMapImageFit'
import { useThinkingMapNodeBoxTypographyRemeasure } from '@/composables/diagram/useThinkingMapTypographyRemeasure'
import {
  BRACE_NODE_CONTENT_MAX_WIDTH,
  BRACE_NODE_MAX_WIDTH,
} from '@/composables/diagrams/layoutConfig'
import { useLearningSheetBlankFrame } from '@/composables/mindMap/useLearningSheetBlankFrame'
import { MIND_MAP_GEOMETRY } from '@/config/mindMapGeometry'
import { MIND_MAP_RAINBOW_TOPIC_COLORS } from '@/config/mindMapVibrantThemes'
import { getMindmapBranchColor } from '@/config/mindmapColors'
import { diagramPaintFontFamily } from '@/fonts/diagramCanvasFonts'
import type { MindGraphNodeProps } from '@/types'
import { getBorderStyleProps } from '@/utils/borderStyleUtils'
import { DIAGRAM_NODE_FONT_STACK } from '@/utils/diagramNodeFontStack'
import { labelWithNodeIcon } from '@/utils/mindMapAdornments'
import { resolveThinkingMapDisplayMaxWidthPx } from '@/utils/mindMapTextWrap'
import { paintNodeShape } from '@/utils/nodeShapeStyle'
import {
  thinkingMapBorderWidth,
  thinkingMapBoxPadding,
  thinkingMapDisplayedFontSize,
} from '@/utils/thinkingMapChrome'
import { thinkingMapDisplayedNodeColors } from '@/utils/thinkingMapNodePaint'

import InlineEditableText from './InlineEditableText.vue'
import NodeShapeUnderline from './NodeShapeUnderline.vue'

const props = defineProps<MindGraphNodeProps>()
const { fitBox } = useThinkingMapImageFit(() => props.id)
const diagramStore = useDiagramSession()
const blankFrame = useLearningSheetBlankFrame(
  () => props.id,
  () => props.data
)
const isTextReadonly = useDiagramNodeTextReadonly(() => props.data.hidden === true)

const braceNodeRef = ref<HTMLElement | null>(null)
useThinkingMapNodeBoxTypographyRemeasure({
  rootRef: braceNodeRef,
  nodeId: props.id,
  style: () => props.data.style,
})

// Get theme defaults matching old StyleManager
const { getNodeStyle } = useTheme({
  diagramType: computed(() => props.data.diagramType),
})

const isWholeNode = computed(() => props.data.originalNode?.type === 'topic')
const _isPart = computed(() => !isWholeNode.value && !props.data.parentId)
const isSubpart = computed(() => !isWholeNode.value && !!props.data.parentId)

// Per-group color from mindmap palette (same as double bubble map / mindmap)
const groupColor = computed(() => {
  const idx = props.data.groupIndex as number | undefined
  return idx !== undefined ? getMindmapBranchColor(idx) : null
})

const defaultStyle = computed(() => {
  if (isWholeNode.value) return getNodeStyle('topic')
  if (isSubpart.value) return getNodeStyle('subpart')
  return getNodeStyle('part')
})

// Pill shape for part/subpart nodes to match topic (brace map uses pill for topic)
const usePillShape = computed(() => !isWholeNode.value)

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
    (isWholeNode.value ? MIND_MAP_RAINBOW_TOPIC_COLORS.topicBackgroundColor : '#FFFFFF')

  const base = {
    backgroundColor,
    color:
      themeNodePaint.value?.textColor ||
      props.data.style?.textColor ||
      defaultStyle.value.textColor ||
      (isWholeNode.value ? '#ffffff' : '#333333'),
    fontFamily: diagramPaintFontFamily(props.data.style?.fontFamily, DIAGRAM_NODE_FONT_STACK),
    fontSize: `${thinkingMapDisplayedFontSize(props.data.style?.fontSize, themeNodePaint.value?.fontSize ?? defaultStyle.value.fontSize ?? (isWholeNode.value ? MIND_MAP_GEOMETRY.topicFontSize : isSubpart.value ? MIND_MAP_GEOMETRY.fontSize : MIND_MAP_GEOMETRY.branchFontSize))}px`,
    padding: thinkingMapBoxPadding(true),
    boxShadow: isWholeNode.value ? MIND_MAP_GEOMETRY.topicShadow : MIND_MAP_GEOMETRY.branchShadow,
    fontWeight: isWholeNode.value
      ? 'bold'
      : props.data.style?.fontWeight || defaultStyle.value.fontWeight || 'normal',
    fontStyle: props.data.style?.fontStyle || 'normal',
    textDecoration: props.data.style?.textDecoration || 'none',
    ...getBorderStyleProps(borderColor, borderWidth, borderStyle, {
      backgroundColor,
    }),
    maxWidth: `${BRACE_NODE_MAX_WIDTH}px`,
  }
  const painted = paintNodeShape(
    base,
    props.data.style?.nodeShape,
    borderColor,
    usePillShape.value ? '9999px' : `${props.data.style?.borderRadius || 4.5}px`
  )
  if (props.data.style?.nodeShape === 'underline') {
    return { ...painted, minHeight: 0, boxShadow: 'none', padding: '0' }
  }
  return painted
})

const BRACE_NODE_MAX_TEXT_WIDTH = 350

const braceNodeMaxWidth = computed(() => {
  const label = labelWithNodeIcon(
    diagramStore.data,
    props.id,
    ((props.data.label as string) || '').trim(),
    diagramStore.data?.connections
  )
  const fontSize = parseFloat(nodeStyle.value.fontSize as string) || 14
  const fontWeight = String(nodeStyle.value.fontWeight || 'normal')
  const fontFamily = String(nodeStyle.value.fontFamily || DIAGRAM_NODE_FONT_STACK)
  return `${resolveThinkingMapDisplayMaxWidthPx(label, fontSize, BRACE_NODE_MAX_TEXT_WIDTH, {
    fontWeight,
    fontFamily,
    columnCeiling: BRACE_NODE_CONTENT_MAX_WIDTH,
  })}px`
})

// Inline editing state
const isEditing = ref(false)

function handleTextSave(newText: string, textSecondary?: string) {
  isEditing.value = false
  eventBus.emit('node:text_updated', {
    nodeId: props.id,
    text: newText,
    ...(textSecondary !== undefined ? { textSecondary } : {}),
  })
}

function handleEditCancel() {
  isEditing.value = false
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

const supportsBranchMove = computed(() => !isWholeNode.value)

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
    ref="braceNodeRef"
    class="brace-node relative flex items-center justify-center px-4 py-2 border-solid cursor-grab select-none"
    :class="{ 'pill-shape': usePillShape }"
    :style="[fitBox(nodeStyle), blankFrame]"
    @mousedown.capture="handleBranchMovePointerDown"
    @mouseup.capture="handleBranchMovePointerUp"
    @touchstart.passive.capture="handleBranchMoveTouchStart"
  >
    <NodeShapeUnderline
      v-if="data.style?.nodeShape === 'underline'"
      :color="
        themeNodePaint?.borderColor ||
        data.style?.borderColor ||
        groupColor?.border ||
        defaultStyle.borderColor ||
        MIND_MAP_RAINBOW_TOPIC_COLORS.topicBorderColor
      "
    />
    <InlineEditableText
      :text="data.label || ''"
      :readonly="isTextReadonly"
      :node-id="id"
      :is-editing="isEditing"
      :max-width="braceNodeMaxWidth"
      :text-align="data.style?.textAlign || 'center'"
      :text-decoration="data.style?.textDecoration || 'none'"
      render-markdown
      auto-wrap
      @save="handleTextSave"
      @cancel="handleEditCancel"
      @close="handleEditCancel"
      @edit-start="isEditing = true"
    />

    <!-- Connection handles -->
    <Handle
      v-if="!isWholeNode"
      type="target"
      :position="Position.Left"
      class="bg-slate-400!"
    />
    <Handle
      type="source"
      :position="Position.Right"
      class="bg-slate-400!"
    />
  </div>
</template>

<style scoped>
.brace-node {
  min-width: 100px;
  min-height: 40px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
  transition:
    box-shadow 0.2s ease,
    transform 0.2s ease;
}

.brace-node.pill-shape:hover {
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15);
  transform: scale(1.02);
}

/* Pill shape for part/subpart nodes (matches double bubble map appearance) */
.brace-node.pill-shape {
  min-height: 40px;
  padding-left: 20px;
  padding-right: 20px;
}

.brace-node.pill-shape:active {
  cursor: grabbing;
}

/* Hide handle dots visually while keeping them functional */
.brace-node :deep(.vue-flow__handle) {
  opacity: 0;
  border: none;
  background: transparent;
}
</style>
