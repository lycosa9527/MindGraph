<script setup lang="ts">
/**
 * LinkingPhraseNode - Borderless draggable linking phrase node for Novak bipartite concept maps.
 * Supports 1:N fan-out, N:1 convergence, M:N shared phrases, inline editing, KaTeX, and link dragging.
 */
import { computed, onUnmounted, ref, watch } from 'vue'

import { Handle, Position } from '@vue-flow/core'

import { ElIcon } from 'element-plus'

import { Menu } from '@element-plus/icons-vue'

import { eventBus } from '@/composables/core/useEventBus'
import { useLanguage } from '@/composables/core/useLanguage'
import { useDiagramNodeTextReadonly } from '@/composables/diagram/useDiagramNodeTextReadonly'
import { useNodeDimensions } from '@/composables/editor/useNodeDimensions'
import { useLearningSheetBlankFrame } from '@/composables/mindMap/useLearningSheetBlankFrame'
import { diagramPaintFontFamily } from '@/fonts/diagramCanvasFonts'
import type { MindGraphNodeProps } from '@/types'
import { DIAGRAM_NODE_FONT_STACK } from '@/utils/diagramNodeFontStack'

import InlineEditableText from './InlineEditableText.vue'

const props = defineProps<MindGraphNodeProps>()

const phraseNodeRef = ref<HTMLElement | null>(null)
useNodeDimensions(phraseNodeRef, props.id)

const blankFrame = useLearningSheetBlankFrame(
  () => props.id,
  () => props.data
)
const isTextReadonly = useDiagramNodeTextReadonly(() => props.data.hidden === true)

const phraseStyle = computed(() => {
  const s = props.data.style
  return {
    backgroundColor: s?.backgroundColor || 'transparent',
    color: s?.textColor || '#111827',
    fontFamily: diagramPaintFontFamily(s?.fontFamily, DIAGRAM_NODE_FONT_STACK),
    fontSize: `${s?.fontSize ?? 13}px`,
    fontWeight: s?.fontWeight || 'bold',
    fontStyle: s?.fontStyle || 'normal',
    textDecoration: s?.textDecoration || 'none',
    textAlign: s?.textAlign || 'center',
  }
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

const { currentLanguage } = useLanguage()

const linkHandleTitle = computed(() => {
  if (currentLanguage.value === 'zh') return '拖拽创建分支连接'
  if (currentLanguage.value === 'zh-tw') return '拖曳建立分支連線'
  return 'Drag to create a branch link'
})

function onLinkHandlePointerDown(e: PointerEvent) {
  if (e.button !== 0 || !e.isPrimary) return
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

const showLinkMenuIcon = computed(() => Boolean(props.selected) && !isEditing.value)

watch(
  () => props.selected,
  (selected) => {
    if (!selected) {
      isEditing.value = false
    }
  }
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
  <div class="linking-phrase-wrapper relative">
    <div
      v-show="showLinkMenuIcon"
      class="linking-phrase-link-icon concept-link-handle absolute nodrag"
      data-mg-concept-link-handle
      :title="linkHandleTitle"
      @pointerdown.capture="onLinkHandlePointerDown"
    >
      <ElIcon
        :size="18"
        class="text-blue-500 linking-phrase-link-icon-inner"
        :data-node-id="id"
      >
        <Menu />
      </ElIcon>
    </div>

    <div
      ref="phraseNodeRef"
      class="linking-phrase-node flex items-center justify-center px-1.5 py-0.5 cursor-grab select-none"
      :class="{ 'is-selected': selected }"
      :style="[phraseStyle, blankFrame]"
    >
      <!-- Primary center handles -->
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

      <!-- Offset handles (-2 / -3) for splitMixedArrowHandleGroups compatibility -->
      <Handle
        id="source-left-2"
        type="source"
        :position="Position.Left"
        :style="{ top: 'calc(50% - 6px)' }"
      />
      <Handle
        id="target-left-2"
        type="target"
        :position="Position.Left"
        :style="{ top: 'calc(50% - 6px)' }"
      />
      <Handle
        id="source-right-2"
        type="source"
        :position="Position.Right"
        :style="{ top: 'calc(50% - 6px)' }"
      />
      <Handle
        id="target-right-2"
        type="target"
        :position="Position.Right"
        :style="{ top: 'calc(50% - 6px)' }"
      />
      <Handle
        id="source-top-2"
        type="source"
        :position="Position.Top"
        :style="{ left: 'calc(50% - 6px)' }"
      />
      <Handle
        id="target-top-2"
        type="target"
        :position="Position.Top"
        :style="{ left: 'calc(50% - 6px)' }"
      />
      <Handle
        id="source-bottom-2"
        type="source"
        :position="Position.Bottom"
        :style="{ left: 'calc(50% - 6px)' }"
      />
      <Handle
        id="target-bottom-2"
        type="target"
        :position="Position.Bottom"
        :style="{ left: 'calc(50% - 6px)' }"
      />
      <Handle
        id="source-left-3"
        type="source"
        :position="Position.Left"
        :style="{ top: 'calc(50% + 6px)' }"
      />
      <Handle
        id="target-left-3"
        type="target"
        :position="Position.Left"
        :style="{ top: 'calc(50% + 6px)' }"
      />
      <Handle
        id="source-right-3"
        type="source"
        :position="Position.Right"
        :style="{ top: 'calc(50% + 6px)' }"
      />
      <Handle
        id="target-right-3"
        type="target"
        :position="Position.Right"
        :style="{ top: 'calc(50% + 6px)' }"
      />
      <Handle
        id="source-top-3"
        type="source"
        :position="Position.Top"
        :style="{ left: 'calc(50% + 6px)' }"
      />
      <Handle
        id="target-top-3"
        type="target"
        :position="Position.Top"
        :style="{ left: 'calc(50% + 6px)' }"
      />
      <Handle
        id="source-bottom-3"
        type="source"
        :position="Position.Bottom"
        :style="{ left: 'calc(50% + 6px)' }"
      />
      <Handle
        id="target-bottom-3"
        type="target"
        :position="Position.Bottom"
        :style="{ left: 'calc(50% + 6px)' }"
      />

      <InlineEditableText
        :text="data.label || ''"
        :readonly="isTextReadonly"
        :node-id="id"
        :is-editing="isEditing"
        max-width="200px"
        :text-align="data.style?.textAlign || 'center'"
        :text-decoration="data.style?.textDecoration || 'none'"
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
.linking-phrase-wrapper {
  transform: translate(0, 0);
}

.linking-phrase-link-icon {
  bottom: 100%;
  left: 50%;
  margin-bottom: 1px;
  transform: translateX(-50%);
  z-index: 10;
  pointer-events: none;
}

.linking-phrase-link-icon-inner {
  pointer-events: auto;
  cursor: grab;
}

.linking-phrase-link-icon-inner:active {
  cursor: grabbing;
}

.linking-phrase-node {
  min-width: 28px;
  min-height: 20px;
  border-radius: 4px;
  border: 1px solid transparent;
  line-height: 1.25;
  white-space: pre-line;
  transition:
    border-color 0.15s ease,
    box-shadow 0.15s ease;
}

.linking-phrase-node:hover {
  border-color: rgba(59, 130, 246, 0.45);
}

.linking-phrase-node.is-selected {
  border-color: #3b82f6;
  box-shadow: 0 0 0 2px rgba(59, 130, 246, 0.2);
}

.linking-phrase-node:active {
  cursor: grabbing;
}

.linking-phrase-wrapper :deep(.vue-flow__handle) {
  width: 0;
  height: 0;
  min-width: 0;
  min-height: 0;
  padding: 0;
  opacity: 0;
  border: none;
  background: transparent;
}
</style>
