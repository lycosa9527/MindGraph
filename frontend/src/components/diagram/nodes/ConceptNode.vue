<script setup lang="ts">
/**
 * ConceptNode - Concept map node with CmapTools-style link icon on selection
 * Used for both topic and concept nodes in concept_map diagrams
 * Supports inline text editing on double-click
 */
import { computed, onUnmounted, ref } from 'vue'

import { Handle, Position } from '@vue-flow/core'

import { ElIcon } from 'element-plus'

import { Menu } from '@element-plus/icons-vue'

import { eventBus } from '@/composables/core/useEventBus'
import { useTheme } from '@/composables/core/useTheme'
import { useDiagramNodeTextReadonly } from '@/composables/diagram/useDiagramNodeTextReadonly'
import { useDiagramSession } from '@/composables/diagram/useDiagramSession'
import { useNodeDimensions } from '@/composables/editor/useNodeDimensions'
import { useLearningSheetBlankFrame } from '@/composables/mindMap/useLearningSheetBlankFrame'
import { diagramPaintFontFamily } from '@/fonts/diagramCanvasFonts'
import { getConceptMapFocusQuestionEditableSplit } from '@/stores/diagram/diagramDefaultLabels'
import { useUIStore } from '@/stores/ui'
import type { MindGraphNodeProps } from '@/types'
import { getBorderStyleProps } from '@/utils/borderStyleUtils'
import { getTopicRootConceptTargetId } from '@/utils/conceptMapTopicRootEdge'
import { DIAGRAM_NODE_FONT_STACK } from '@/utils/diagramNodeFontStack'
import { applyNodeShapeToStyle, nodeShapeBorderRadius } from '@/utils/nodeShapeStyle'
import { solidThemeNodePaint } from '@/utils/thinkingMapNodePaint'

import InlineEditableText from './InlineEditableText.vue'

const props = defineProps<MindGraphNodeProps>()

const conceptNodeRef = ref<HTMLElement | null>(null)
useNodeDimensions(conceptNodeRef, props.id)

const diagramStore = useDiagramSession()
const blankFrame = useLearningSheetBlankFrame(
  () => props.id,
  () => props.data
)
const uiStore = useUIStore()
const isTextReadonly = useDiagramNodeTextReadonly(() => props.data.hidden === true)

const { getNodeStyle } = useTheme({
  diagramType: computed(() => props.data.diagramType),
})

const novakRole = computed(() => {
  const role = (props.data as { novakRole?: unknown }).novakRole
  return typeof role === 'string' ? role : undefined
})

const isTopic = computed(() => props.data.nodeType === 'topic')
const isConceptMapFocusTopic = computed(
  () =>
    props.data.diagramType === 'concept_map' &&
    (novakRole.value === 'focus_question' || (isTopic.value && novakRole.value !== 'root'))
)
/** Topic→根概念连线目标节点：Tab 触发生成根概念（与焦点问题 Tab 分流） */
const isConceptMapRootConceptNode = computed(() => {
  if (props.data.diagramType !== 'concept_map' || isTopic.value || novakRole.value === 'root') {
    return false
  }
  return getTopicRootConceptTargetId(diagramStore.data?.connections) === props.id
})
const conceptMapSyncBaselineOnTab = computed(
  () => isConceptMapFocusTopic.value || isConceptMapRootConceptNode.value
)
const defaultStyle = computed(() => getNodeStyle(isTopic.value ? 'topic' : 'branch'))

const resolvedBorderRadius = computed(() => {
  const shape = props.data.style?.nodeShape
  if (shape && shape !== 'rounded') {
    return nodeShapeBorderRadius(shape, false)
  }
  if (props.data.style?.borderRadius !== undefined) {
    return `${props.data.style.borderRadius}px`
  }
  return '10px'
})

const isPillShape = computed(() => resolvedBorderRadius.value === '9999px')

const focusQuestionEditableSplit = computed(() => {
  if (!isConceptMapFocusTopic.value) return null
  const label = props.data.label ?? ''
  const data = diagramStore.data as {
    languages?: { primary?: string }
    novak_meta?: { language?: string }
  } | null
  const contentLangHint = data?.novak_meta?.language ?? data?.languages?.primary ?? null
  return getConceptMapFocusQuestionEditableSplit(label, uiStore.language, contentLangHint)
})

/** Wide caps so Markdown/KaTeX can size the pill to real content (still bounded for canvas) */
const conceptMapInlineMaxWidth = computed(() =>
  isTopic.value ? 'min(590px, 94vw)' : 'min(480px, 92vw)'
)

const themeFallback = computed(() =>
  solidThemeNodePaint(diagramStore.data?._mindmap_theme, isTopic.value)
)

const nodeStyle = computed(() => {
  const painted = themeFallback.value
  const s = props.data.style
  const borderColor =
    s?.borderColor ||
    painted?.borderColor ||
    defaultStyle.value.borderColor ||
    (isTopic.value ? '#3B5BDB' : '#4A72D4')
  const borderWidth = s?.borderWidth ?? defaultStyle.value.borderWidth ?? (isTopic.value ? 1.5 : 2)
  const borderStyle = s?.borderStyle || 'solid'
  const backgroundColor =
    s?.backgroundColor ||
    painted?.backgroundColor ||
    defaultStyle.value.backgroundColor ||
    (isTopic.value ? '#3B5BDB' : '#e9eefa')
  const borderProps =
    borderWidth > 0
      ? getBorderStyleProps(borderColor, borderWidth, borderStyle, {
          backgroundColor,
        })
      : { borderWidth: '0px', borderStyle: 'none', borderColor: 'transparent' }

  const baseStyle = {
    backgroundColor,
    color:
      s?.textColor ||
      painted?.textColor ||
      defaultStyle.value.textColor ||
      (isTopic.value ? '#ffffff' : '#2a3d66'),
    fontFamily: diagramPaintFontFamily(s?.fontFamily, DIAGRAM_NODE_FONT_STACK),
    fontSize: `${s?.fontSize ?? defaultStyle.value.fontSize ?? (isTopic.value ? 18 : 16)}px`,
    fontWeight:
      s?.fontWeight || defaultStyle.value.fontWeight || (isTopic.value ? 'bold' : 'normal'),
    fontStyle: s?.fontStyle || 'normal',
    textDecoration: s?.textDecoration || 'none',
    ...(s?.width != null ? { width: `${s.width}px` } : {}),
    ...(s?.minWidth != null ? { minWidth: `${s.minWidth}px` } : {}),
    ...borderProps,
    borderRadius: resolvedBorderRadius.value,
    boxShadow: borderWidth > 0 ? '0 2px 6px rgba(0, 0, 0, 0.08)' : 'none',
  }

  if (s?.nodeShape === 'underline') {
    return applyNodeShapeToStyle(baseStyle, 'underline', borderColor, false)
  }
  return baseStyle
})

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

/**
 * Link handle: pointer-driven only (one path for mouse/touch/pen). Capture + stop so Vue Flow
 * drags the node from the body, not from the hamburger. See `concept_map:link_handle_pointer_start`.
 */
function onConceptLinkHandlePointerDown(e: PointerEvent) {
  if (e.button !== 0) {
    return
  }
  if (!e.isPrimary) {
    return
  }
  e.preventDefault()
  e.stopPropagation()
  eventBus.emit('concept_map:link_handle_pointer_start', {
    pointerId: e.pointerId,
    clientX: e.clientX,
    clientY: e.clientY,
    ctrlKey: e.ctrlKey,
    sourceId: props.id,
  })
}

/** Menu/link handle only for ordinary concepts — topic/root use Tab for other flows. */
const showConceptLinkMenuIcon = computed(
  () =>
    Boolean(props.selected) &&
    !isEditing.value &&
    !isConceptMapFocusTopic.value &&
    !isConceptMapRootConceptNode.value
)

const unsubEditorClosed = eventBus.on('node_editor:closed', (payload: { nodeId?: string }) => {
  if (payload.nodeId !== props.id) return
  isEditing.value = false
})

const unsubInlineRecommendationApplied = eventBus.on(
  'inline_recommendation:applied',
  (payload: { nodeId?: string }) => {
    if (payload.nodeId !== props.id) return
    isEditing.value = false
  }
)

onUnmounted(() => {
  unsubEditorClosed()
  unsubInlineRecommendationApplied()
})
</script>

<template>
  <div
    class="concept-node-wrapper relative"
    :style="{ borderRadius: resolvedBorderRadius }"
  >
    <!-- Link handle: pointer only, nodrag; node body below stays draggable. -->
    <div
      v-show="showConceptLinkMenuIcon"
      class="concept-link-icon concept-link-handle absolute nodrag"
      data-mg-concept-link-handle
      @pointerdown.capture="onConceptLinkHandlePointerDown"
    >
      <ElIcon
        :size="20"
        class="text-blue-500 concept-link-icon-inner"
        :data-node-id="id"
      >
        <Menu />
      </ElIcon>
    </div>

    <div
      ref="conceptNodeRef"
      class="concept-node flex items-center justify-center px-4 py-2 cursor-grab select-none border-solid"
      :class="{
        'concept-topic': isTopic && isConceptMapFocusTopic,
        'concept-node-pill': isPillShape,
      }"
      :style="[nodeStyle, blankFrame]"
    >
      <!-- Primary handles: centered on each side -->
      <Handle
        id="source-left"
        type="source"
        :position="Position.Left"
      />
      <Handle
        id="target-left"
        type="target"
        :position="Position.Left"
      />
      <Handle
        id="source-right"
        type="source"
        :position="Position.Right"
      />
      <Handle
        id="target-right"
        type="target"
        :position="Position.Right"
      />
      <Handle
        id="source-top"
        type="source"
        :position="Position.Top"
      />
      <Handle
        id="target-top"
        type="target"
        :position="Position.Top"
      />
      <Handle
        id="source-bottom"
        type="source"
        :position="Position.Bottom"
      />
      <Handle
        id="target-bottom"
        type="target"
        :position="Position.Bottom"
      />
      <!-- Split handles: offset from center so converging arrows separate cleanly -->
      <!-- -2 handles: offset toward start (up for L/R, left for T/B) -->
      <Handle
        id="source-left-2"
        type="source"
        :position="Position.Left"
        :style="{ top: 'calc(50% - 9px)' }"
      />
      <Handle
        id="target-left-2"
        type="target"
        :position="Position.Left"
        :style="{ top: 'calc(50% - 9px)' }"
      />
      <Handle
        id="source-right-2"
        type="source"
        :position="Position.Right"
        :style="{ top: 'calc(50% - 9px)' }"
      />
      <Handle
        id="target-right-2"
        type="target"
        :position="Position.Right"
        :style="{ top: 'calc(50% - 9px)' }"
      />
      <Handle
        id="source-top-2"
        type="source"
        :position="Position.Top"
        :style="{ left: 'calc(50% - 14px)' }"
      />
      <Handle
        id="target-top-2"
        type="target"
        :position="Position.Top"
        :style="{ left: 'calc(50% - 14px)' }"
      />
      <Handle
        id="source-bottom-2"
        type="source"
        :position="Position.Bottom"
        :style="{ left: 'calc(50% - 14px)' }"
      />
      <Handle
        id="target-bottom-2"
        type="target"
        :position="Position.Bottom"
        :style="{ left: 'calc(50% - 14px)' }"
      />
      <!-- -3 handles: offset toward end (down for L/R, right for T/B) -->
      <Handle
        id="source-left-3"
        type="source"
        :position="Position.Left"
        :style="{ top: 'calc(50% + 9px)' }"
      />
      <Handle
        id="target-left-3"
        type="target"
        :position="Position.Left"
        :style="{ top: 'calc(50% + 9px)' }"
      />
      <Handle
        id="source-right-3"
        type="source"
        :position="Position.Right"
        :style="{ top: 'calc(50% + 9px)' }"
      />
      <Handle
        id="target-right-3"
        type="target"
        :position="Position.Right"
        :style="{ top: 'calc(50% + 9px)' }"
      />
      <Handle
        id="source-top-3"
        type="source"
        :position="Position.Top"
        :style="{ left: 'calc(50% + 14px)' }"
      />
      <Handle
        id="target-top-3"
        type="target"
        :position="Position.Top"
        :style="{ left: 'calc(50% + 14px)' }"
      />
      <Handle
        id="source-bottom-3"
        type="source"
        :position="Position.Bottom"
        :style="{ left: 'calc(50% + 14px)' }"
      />
      <Handle
        id="target-bottom-3"
        type="target"
        :position="Position.Bottom"
        :style="{ left: 'calc(50% + 14px)' }"
      />
      <!-- -4 / -5 outer split handles for 4+ converging edges -->
      <Handle
        id="source-left-4"
        type="source"
        :position="Position.Left"
        :style="{ top: 'calc(50% - 15px)' }"
      />
      <Handle
        id="target-left-4"
        type="target"
        :position="Position.Left"
        :style="{ top: 'calc(50% - 15px)' }"
      />
      <Handle
        id="source-right-4"
        type="source"
        :position="Position.Right"
        :style="{ top: 'calc(50% - 15px)' }"
      />
      <Handle
        id="target-right-4"
        type="target"
        :position="Position.Right"
        :style="{ top: 'calc(50% - 15px)' }"
      />
      <Handle
        id="source-top-4"
        type="source"
        :position="Position.Top"
        :style="{ left: 'calc(50% - 26px)' }"
      />
      <Handle
        id="target-top-4"
        type="target"
        :position="Position.Top"
        :style="{ left: 'calc(50% - 26px)' }"
      />
      <Handle
        id="source-bottom-4"
        type="source"
        :position="Position.Bottom"
        :style="{ left: 'calc(50% - 26px)' }"
      />
      <Handle
        id="target-bottom-4"
        type="target"
        :position="Position.Bottom"
        :style="{ left: 'calc(50% - 26px)' }"
      />
      <Handle
        id="source-left-5"
        type="source"
        :position="Position.Left"
        :style="{ top: 'calc(50% + 15px)' }"
      />
      <Handle
        id="target-left-5"
        type="target"
        :position="Position.Left"
        :style="{ top: 'calc(50% + 15px)' }"
      />
      <Handle
        id="source-right-5"
        type="source"
        :position="Position.Right"
        :style="{ top: 'calc(50% + 15px)' }"
      />
      <Handle
        id="target-right-5"
        type="target"
        :position="Position.Right"
        :style="{ top: 'calc(50% + 15px)' }"
      />
      <Handle
        id="source-top-5"
        type="source"
        :position="Position.Top"
        :style="{ left: 'calc(50% + 26px)' }"
      />
      <Handle
        id="target-top-5"
        type="target"
        :position="Position.Top"
        :style="{ left: 'calc(50% + 26px)' }"
      />
      <Handle
        id="source-bottom-5"
        type="source"
        :position="Position.Bottom"
        :style="{ left: 'calc(50% + 26px)' }"
      />
      <Handle
        id="target-bottom-5"
        type="target"
        :position="Position.Bottom"
        :style="{ left: 'calc(50% + 26px)' }"
      />
      <InlineEditableText
        :text="data.label || ''"
        :readonly="isTextReadonly"
        :node-id="id"
        :is-editing="isEditing"
        :max-width="conceptMapInlineMaxWidth"
        :text-align="data.style?.textAlign || 'center'"
        :text-decoration="data.style?.textDecoration || 'none'"
        :focus-question-editable-split="focusQuestionEditableSplit"
        :sync-baseline-on-tab="conceptMapSyncBaselineOnTab"
        render-markdown
        @save="handleTextSave"
        @cancel="handleEditCancel"
        @close="handleEditCancel"
        @edit-start="isEditing = true"
      />
    </div>
  </div>
</template>

<style scoped>
.concept-node-wrapper {
  transform: translate(0, 0);
  /* Match inner rounded rectangle so workshop collab ants (::before on vue-flow > *) inherit the same shape */
  border-radius: 10px;
}

.concept-link-icon {
  bottom: 100%;
  left: 50%;
  margin-bottom: 1px;
  transform: translateX(-50%);
  z-index: 10;
  /* Let clicks pass through transparent area so overlapping nodes can be selected */
  pointer-events: none;
}

.concept-link-handle {
  touch-action: none;
}

.concept-link-icon-inner {
  pointer-events: auto;
  cursor: grab;
}

.concept-link-icon-inner:active {
  cursor: grabbing;
}

.concept-node {
  min-width: 80px;
  min-height: 36px;
  transition:
    box-shadow 0.2s ease,
    border-color 0.2s ease;
}

.concept-node.concept-topic {
  min-width: 120px;
  min-height: 48px;
  padding-left: 24px;
  padding-right: 24px;
  text-wrap: balance;
}

.concept-node.concept-node-pill {
  padding-left: 20px;
  padding-right: 20px;
}

.concept-node:active {
  cursor: grabbing;
}

/* Zero-size handles sit flush on the node border so edges meet the border with 0px gap */
.concept-node-wrapper :deep(.vue-flow__handle) {
  opacity: 0;
  border: none;
  background: transparent;
  width: 0;
  height: 0;
  min-width: 0;
  min-height: 0;
  padding: 0;
}
</style>
