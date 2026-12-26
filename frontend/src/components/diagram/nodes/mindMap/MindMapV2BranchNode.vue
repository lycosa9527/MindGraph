<script setup lang="ts">
/**
 * MindMapV2BranchNode — v2 mind map branch node (themes, shapes, underline, subgraph ring).
 */
import { type WritableComputedRef, computed, inject, onMounted, ref, watch } from 'vue'
import type { CSSProperties } from 'vue'

import { Handle, Position } from '@vue-flow/core'

import LlmPhaseRing from '@/components/shared/LlmPhaseRing.vue'
import { useLanguage, useNotifications } from '@/composables'
import { aiBrainstormGlowingNodeIds } from '@/composables/aiBrainstorm/useAiBrainstorm'
import {
  applyFormatBrushToNode,
  formatBrushActive,
} from '@/composables/canvasToolbar/useCanvasFormatBrush'
import { eventBus } from '@/composables/core/useEventBus'
import { useTheme } from '@/composables/core/useTheme'
import { diagramSessionRef, useDiagramSession } from '@/composables/diagram/useDiagramSession'
import { useNodeDimensions } from '@/composables/editor/useNodeDimensions'
import {
  cancelScheduledDragPracticePick,
  isDragPracticePicking,
  scheduleDragPracticePickNodeClick,
} from '@/composables/mindMap/useDragPractice'
import {
  cancelScheduledLearningSheetPick,
  isLearningSheetCustomPickActive,
  scheduleLearningSheetPickNodeClick,
} from '@/composables/mindMap/useLearningSheetCustomMode'
import { useMindMapBranchNumbering } from '@/composables/mindMap/useMindMapBranchNumbering'
import {
  useMindMapExportOutlineWireframeActive,
  wrapMindMapNodeStyleForExport,
} from '@/composables/mindMap/useMindMapExportOutlineWireframe'
import { MIND_MAP_GEOMETRY, mindMapUnderlineContentPadding } from '@/config/mindMapGeometry'
import {
  mindMapLayoutHorizontalPadding,
  mindMapUnderlineStrokeWidth,
  readMindMapLayoutForMeasure,
} from '@/config/mindMapLayoutOverrides'
import { getMindMapThemeForDiagram } from '@/config/mindMapThemes'
import { diagramPaintFontFamily } from '@/fonts/diagramCanvasFonts'
import { isDiagramPresentationReadOnly } from '@/stores/diagram/presentationReadOnlyGuard'
import { useMindMapSubgraphPreviewStore } from '@/stores/mindMapSubgraphPreview'
import type { MindGraphNodeProps } from '@/types'
import { getBorderStyleProps } from '@/utils/borderStyleUtils'
import { labelWithNodeIcon } from '@/utils/mindMapAdornments'
import { stripMatchingBranchNumberPrefix } from '@/utils/mindMapBranchNumbering'
import { mindMapBranchPaintBox } from '@/utils/mindMapBranchPaintBox'
import { markMindMapInlineEditStage } from '@/utils/mindMapInlineEditDebug'
import { markMindMapLoadShellMounted } from '@/utils/mindMapLoadDebug'
import {
  MIND_MAP_NUMBER_PREFIX_GAP_PX,
  resolveMindMapBranchBodyMaxWidthPx,
} from '@/utils/mindMapTextWrap'
import { applyNodeShapeToStyle, mindMapUnderlineHandleStyle } from '@/utils/nodeShapeStyle'

import InlineEditableText from '../InlineEditableText.vue'
import MindMapNodeAdornments from './MindMapNodeAdornments.vue'

const props = defineProps<MindGraphNodeProps>()

const diagramStore = useDiagramSession()
const mindMapPendingEditNodeId = diagramSessionRef(diagramStore, 'mindMapPendingEditNodeId')
const mindMapEditingNodeId = diagramSessionRef(diagramStore, 'mindMapEditingNodeId')
const isTextReadonly = computed(() => {
  if (isDiagramPresentationReadOnly(diagramStore)) return true
  return props.data.hidden === true && !diagramStore.isLearningSheet
})
const branchNodeRef = ref<HTMLDivElement | null>(null)
const exportOutlineActive = useMindMapExportOutlineWireframeActive()

const resolvedStyle = computed(() => ({
  ...(diagramStore.data?._node_styles?.[props.id] || {}),
  ...(props.data.style || {}),
}))

const paintBox = computed(() =>
  mindMapBranchPaintBox(
    { id: props.id, type: 'branch', style: resolvedStyle.value, data: props.data },
    diagramStore.data?.connections,
    diagramStore.data?._mindmap_diagram_style as string | undefined
  )
)
const nodeShape = computed(() => paintBox.value.shape)
const isUnderlineShape = computed(() => nodeShape.value === 'underline')

function finalizeMindMapExportNodeStyle(style: CSSProperties): CSSProperties {
  return wrapMindMapNodeStyleForExport(style, exportOutlineActive.value, {
    isMindMapV2: true,
    isUnderlineShape: isUnderlineShape.value,
  })
}

const { getNodeStyle } = useTheme({
  diagramType: computed(() => props.data.diagramType),
})

const isChild = computed(() => paintBox.value.depth >= 2)
const themeNodeType = computed(() => (isChild.value ? 'child' : 'branch'))
const defaultStyle = computed(() => getNodeStyle(themeNodeType.value))
const defaultMindMapTheme = computed(() => getMindMapThemeForDiagram(diagramStore.data))

const mindMapThemeColors = computed(() => {
  const theme = defaultMindMapTheme.value
  return {
    fill: theme.backgroundColor,
    border: theme.borderColor,
    text: theme.textColor,
  }
})

const contentJustifyClass = computed(() =>
  isUnderlineShape.value ? 'justify-start' : 'justify-center'
)

const isBlankedForSheet = computed(
  () => diagramStore.isLearningSheet && diagramStore.isNodeBlankedForLearningSheet(props.id)
)

const underlineTextStyle = computed((): CSSProperties => {
  const padX = mindMapLayoutHorizontalPadding('underline')
  return {
    paddingLeft: `${padX}px`,
    paddingRight: `${padX}px`,
  }
})

const underlineLineStyle = computed((): CSSProperties => {
  const { textGap } = mindMapUnderlineContentPadding()
  return {
    backgroundColor: 'transparent',
    marginTop: `${textGap}px`,
    height: `${mindMapUnderlineStrokeWidth()}px`,
  }
})

const nodeStyle = computed((): CSSProperties => {
  const style = resolvedStyle.value
  const bgColor =
    style.backgroundColor ||
    mindMapThemeColors.value.fill ||
    defaultStyle.value.backgroundColor ||
    '#FFFFFF'
  const borderColor =
    style.borderColor ||
    mindMapThemeColors.value.border ||
    defaultStyle.value.borderColor ||
    MIND_MAP_GEOMETRY.defaultBorderColor
  const borderWidth =
    style.borderWidth ?? MIND_MAP_GEOMETRY.borderWidth ?? defaultStyle.value.borderWidth ?? 2
  const borderStyle = style.borderStyle || 'solid'

  const base: CSSProperties = {
    backgroundColor: bgColor,
    ...getBorderStyleProps(borderColor, borderWidth, borderStyle, {
      backgroundColor: bgColor,
    }),
    color:
      style.textColor || mindMapThemeColors.value.text || defaultStyle.value.textColor || '#333333',
    fontFamily: diagramPaintFontFamily(style.fontFamily, MIND_MAP_GEOMETRY.fontFamily),
    fontSize: `${paintBox.value.fontSize}px`,
    fontWeight: style.fontWeight || defaultStyle.value.fontWeight || 'normal',
    fontStyle: style.fontStyle || 'normal',
    textDecoration: style.textDecoration || 'none',
    boxShadow: MIND_MAP_GEOMETRY.branchShadow,
  }

  const shape = nodeShape.value
  const result: CSSProperties = { ...applyNodeShapeToStyle(base, shape, borderColor, true) }

  const layout = readMindMapLayoutForMeasure()
  const padX = mindMapLayoutHorizontalPadding(shape, layout)
  const accentBarWidth = style.accentBarWidth ?? 0
  const accentBarColor = style.accentBarColor
  const layoutWidth = props.data?.estimatedWidth as number | undefined
  const layoutHeight = props.data?.estimatedHeight as number | undefined

  if (isUnderlineShape.value) {
    const { top } = mindMapUnderlineContentPadding()
    result.padding = `${top}px 0 0`
    result.minWidth = `${layout.minWidth}px`
    result.minHeight = 'auto'
    result.boxShadow = 'none'
  } else {
    result.padding = `${layout.paddingY}px ${padX}px`
    result.minWidth = `${layout.minWidth}px`
    result.minHeight = `${layout.minHeight}px`
  }

  if (!isUnderlineShape.value && accentBarWidth > 0 && accentBarColor) {
    result.boxShadow = `inset ${accentBarWidth}px 0 0 0 ${accentBarColor}, 0 1px 3px rgba(15, 23, 42, 0.06)`
    result.paddingLeft = `${padX + accentBarWidth + 4}px`
  }

  if (isBlankedForSheet.value && layoutWidth && layoutWidth > 0) {
    result.boxSizing = 'border-box'
    result.width = `${layoutWidth}px`
    result.minWidth = `${layoutWidth}px`
  }
  if (isBlankedForSheet.value && layoutHeight && layoutHeight > 0) {
    result.height = `${layoutHeight}px`
    result.minHeight = `${layoutHeight}px`
  }

  return finalizeMindMapExportNodeStyle(result)
})

// Store-owned session survives Vue Flow remount after Enter sibling write-back.
const isEditing: WritableComputedRef<boolean> = computed({
  get: () => mindMapEditingNodeId.value === props.id,
  set: (value: boolean) => {
    if (value) {
      diagramStore.setMindMapEditingNodeId(props.id)
      return
    }
    diagramStore.clearMindMapEditingNodeId(props.id)
  },
})

const { prefixFor } = useMindMapBranchNumbering()
const numberPrefix = computed(() => prefixFor(props.id))
const showNumberPrefix = computed(() => Boolean(numberPrefix.value) && !isEditing.value)
const numberPrefixGapStyle = {
  gap: `${MIND_MAP_NUMBER_PREFIX_GAP_PX}px`,
}
const accessibleBranchLabel = computed(() => {
  const label = String(props.data.label || '').trim()
  const prefix = numberPrefix.value
  if (!prefix) return label || undefined
  return label ? `${prefix} ${label}` : prefix
})

const textMaxWidth = computed(() => {
  const label = labelWithNodeIcon(
    diagramStore.data,
    props.id,
    ((props.data.label as string) || '').trim(),
    diagramStore.data?.connections
  )
  if (!label && !numberPrefix.value) return `${readMindMapLayoutForMeasure().branchWrap}px`
  const fontSize = paintBox.value.fontSize
  const fontWeight = String(nodeStyle.value.fontWeight || 'normal')
  return `${resolveMindMapBranchBodyMaxWidthPx(label, numberPrefix.value, fontSize, {
    fontWeight,
    fontFamily: String(nodeStyle.value.fontFamily || MIND_MAP_GEOMETRY.fontFamily),
  })}px`
})

const previewStore = useMindMapSubgraphPreviewStore()
const isSubgraphGenerating = computed(
  () => previewStore.isGeneratingFor(props.id) || aiBrainstormGlowingNodeIds.value.has(props.id)
)
const subgraphRingBorderRadius = computed(() => {
  const radius = nodeStyle.value.borderRadius
  if (typeof radius === 'string' && radius.length > 0) {
    return radius
  }
  if (typeof radius === 'number') {
    return `${radius}px`
  }
  return '4.5px'
})

const collabCanvas = inject<{ isNodeLockedByOther?: (nodeId: string) => boolean } | undefined>(
  'collabCanvas',
  undefined
)
const notifyCollab = useNotifications()
const { t } = useLanguage()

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

const isSheetPickActive = computed(
  () => isLearningSheetCustomPickActive() || isDragPracticePicking()
)

/**
 * Post-add open path (Enter sibling / Tab child): pending is armed on the store
 * before this host mounts. Do NOT open edit on the first paint — ResizeObserver
 * must measure display chrome first. One rAF later, flip store session so
 * InlineEditableText's isEditing watch starts the input.
 */
watch(
  mindMapPendingEditNodeId,
  (pendingId) => {
    if (pendingId !== props.id) return
    markMindMapInlineEditStage('branch:pending-seen', {
      nodeId: props.id,
      pendingId,
      editingId: mindMapEditingNodeId.value,
      readonly: isTextReadonly.value,
    })
    if (isTextReadonly.value) {
      markMindMapInlineEditStage('branch:session-skip', {
        nodeId: props.id,
        reason: 'readonly',
      })
      return
    }
    if (collabCanvas?.isNodeLockedByOther?.(props.id)) {
      markMindMapInlineEditStage('branch:session-skip', {
        nodeId: props.id,
        reason: 'collab-locked',
      })
      return
    }
    requestAnimationFrame(() => {
      if (mindMapPendingEditNodeId.value !== props.id) {
        markMindMapInlineEditStage('branch:session-skip', {
          nodeId: props.id,
          reason: 'pending-cleared-before-raf',
          pendingId: mindMapPendingEditNodeId.value,
        })
        return
      }
      if (mindMapEditingNodeId.value === props.id) {
        markMindMapInlineEditStage('branch:session-skip', {
          nodeId: props.id,
          reason: 'session-already-open',
        })
        return
      }
      markMindMapInlineEditStage('branch:session-open', {
        nodeId: props.id,
        pendingId: mindMapPendingEditNodeId.value,
        source: 'pending-watch-raf',
      })
      isEditing.value = true
    })
  },
  { immediate: true }
)

function handleBranchMovePointerDown(event: MouseEvent): void {
  if (isSheetPickActive.value) return
  branchMove.onBranchMovePointerDown(
    props.id,
    isEditing.value,
    event.clientX,
    event.clientY,
    false,
    event.button
  )
}

function handleBranchMoveTouchStart(event: TouchEvent): void {
  if (isSheetPickActive.value) return
  if (event.touches.length !== 1) return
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
  branchMove.onBranchMovePointerUp(event.button)
}

useNodeDimensions(branchNodeRef, props.id, {
  onResize(w, h) {
    // Height while editing: Enter opens inline edit immediately; height SoT must
    // update for the next sibling insert. Width while editing comes from the
    // tighter <input> box and must not run the X pass (canvas-click slide).
    if (diagramStore.isLearningSheet && diagramStore.isNodeBlankedForLearningSheet(props.id)) {
      return
    }
    if (isEditing.value) {
      diagramStore.setMindMapNodeDimensions(props.id, undefined, h)
      return
    }
    diagramStore.setMindMapNodeDimensions(props.id, w, h)
  },
})

onMounted(() => {
  markMindMapLoadShellMounted('branch')
})

function handleTextSave(newText: string, textSecondary?: string) {
  isEditing.value = false
  eventBus.emit('node:text_updated', {
    nodeId: props.id,
    text: stripMatchingBranchNumberPrefix(newText, numberPrefix.value),
    ...(textSecondary !== undefined ? { textSecondary } : {}),
  })
}

function handleEditCancel() {
  isEditing.value = false
}

function handleBranchNodeDoubleClick(): void {
  cancelScheduledLearningSheetPick()
  cancelScheduledDragPracticePick()
  if (isDiagramPresentationReadOnly(diagramStore)) return
  if ((props.data.hidden === true && !diagramStore.isLearningSheet) || isEditing.value) return
  if (collabCanvas?.isNodeLockedByOther?.(props.id)) {
    notifyCollab.warning(t('collab.nodeLocked'))
    return
  }
  diagramStore.selectNodes(props.id)
  isEditing.value = true
}

function handleBranchNodeClick(event: MouseEvent): void {
  if (isEditing.value) return
  if (formatBrushActive.value) {
    event.stopPropagation()
    event.preventDefault()
    applyFormatBrushToNode(props.id)
    return
  }
  if (isLearningSheetCustomPickActive()) {
    event.stopPropagation()
    event.preventDefault()
    scheduleLearningSheetPickNodeClick(props.id)
    return
  }
  if (isDragPracticePicking()) {
    event.stopPropagation()
    event.preventDefault()
    scheduleDragPracticePickNodeClick(props.id)
  }
}
</script>

<template>
  <LlmPhaseRing
    :phase="isSubgraphGenerating ? 'waiting' : 'idle'"
    :active="isSubgraphGenerating"
    :border-radius="subgraphRingBorderRadius"
    streaming-variant="primary"
    ring-padding="3px"
    class="branch-node-ring"
  >
    <div
      ref="branchNodeRef"
      class="branch-node flex select-none border-solid relative mind-map-node"
      :class="[
        isUnderlineShape ? 'flex-col items-stretch mind-map-underline-node' : 'items-center',
        contentJustifyClass,
        {
          'cursor-grab': !isSheetPickActive,
          'branch-node--sheet-pick': isSheetPickActive,
        },
      ]"
      :style="nodeStyle"
      :aria-label="accessibleBranchLabel"
      @mousedown.capture="handleBranchMovePointerDown"
      @mouseup.capture="handleBranchMovePointerUp"
      @touchstart.passive.capture="handleBranchMoveTouchStart"
      @click.capture="handleBranchNodeClick"
      @dblclick="handleBranchNodeDoubleClick"
    >
      <template v-if="isUnderlineShape">
        <div
          class="mind-map-underline-text"
          :style="underlineTextStyle"
        >
          <MindMapNodeAdornments
            :node-id="id"
            part="image"
          />
          <div class="mm-branch-inline">
            <MindMapNodeAdornments
              :node-id="id"
              part="inline"
              omit-icon
            />
            <div
              class="mm-branch-text-row"
              :style="numberPrefixGapStyle"
            >
              <span
                v-if="showNumberPrefix"
                class="mm-branch-number"
                aria-hidden="true"
                >{{ numberPrefix }}</span
              >
              <InlineEditableText
                :text="data.label || ''"
                :node-id="id"
                :is-editing="isEditing"
                :readonly="isTextReadonly"
                :max-width="textMaxWidth"
                :text-align="resolvedStyle.textAlign || 'center'"
                :text-decoration="resolvedStyle.textDecoration || 'none'"
                auto-wrap
                render-markdown
                @save="handleTextSave"
                @cancel="handleEditCancel"
                @close="handleEditCancel"
                @edit-start="isEditing = true"
              />
            </div>
          </div>
        </div>
        <div
          class="mind-map-underline-line"
          :style="underlineLineStyle"
        />
      </template>
      <div
        v-else
        class="mm-branch-body"
      >
        <MindMapNodeAdornments
          :node-id="id"
          part="image"
        />
        <div class="mm-branch-inline">
          <MindMapNodeAdornments
            :node-id="id"
            part="inline"
            omit-icon
          />
          <div
            class="mm-branch-text-row"
            :style="numberPrefixGapStyle"
          >
            <span
              v-if="showNumberPrefix"
              class="mm-branch-number"
              aria-hidden="true"
              >{{ numberPrefix }}</span
            >
            <InlineEditableText
              :text="data.label || ''"
              :node-id="id"
              :is-editing="isEditing"
              :readonly="isTextReadonly"
              :max-width="textMaxWidth"
              :text-align="resolvedStyle.textAlign || 'center'"
              :text-decoration="resolvedStyle.textDecoration || 'none'"
              auto-wrap
              render-markdown
              @save="handleTextSave"
              @cancel="handleEditCancel"
              @close="handleEditCancel"
              @edit-start="isEditing = true"
            />
          </div>
        </div>
      </div>

      <Handle
        id="left"
        type="target"
        :position="Position.Left"
        :style="isUnderlineShape ? mindMapUnderlineHandleStyle('left') : undefined"
        class="bg-blue-400!"
      />
      <Handle
        id="right"
        type="source"
        :position="Position.Right"
        :style="isUnderlineShape ? mindMapUnderlineHandleStyle('right') : undefined"
        class="bg-blue-400!"
      />
      <Handle
        id="right-target"
        type="target"
        :position="Position.Right"
        :style="isUnderlineShape ? mindMapUnderlineHandleStyle('right') : undefined"
        class="bg-blue-400!"
      />
      <Handle
        id="left-source"
        type="source"
        :position="Position.Left"
        :style="isUnderlineShape ? mindMapUnderlineHandleStyle('left') : undefined"
        class="bg-blue-400!"
      />
    </div>
  </LlmPhaseRing>
</template>

<style scoped>
.branch-node.mind-map-node.mind-map-underline-node {
  min-width: unset;
  min-height: unset;
  height: fit-content;
  width: fit-content;
  box-shadow: none !important;
}

.branch-node.mind-map-underline-node {
  width: fit-content;
  height: fit-content;
  box-shadow: none !important;
}

.branch-node.mind-map-underline-node .mind-map-underline-text {
  width: 100%;
}

.branch-node.mind-map-underline-node :deep(.inline-editable-text) {
  min-height: 0;
  line-height: 1.35;
}

.branch-node.mind-map-underline-node :deep(.inline-edit-display) {
  line-height: 1.35;
}

.branch-node.mind-map-underline-node .mind-map-underline-line {
  width: 100%;
  flex-shrink: 0;
}

.branch-node.mind-map-underline-node:hover {
  box-shadow: none !important;
}

.mm-branch-body {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
}

.mm-branch-inline {
  display: flex;
  flex-direction: row;
  align-items: center;
  gap: 6px;
  min-width: 0;
  max-width: 100%;
}

.branch-node.mind-map-node {
  min-width: 90px;
  min-height: 34px;
  width: fit-content;
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.06);
}

.branch-node.mind-map-node:hover {
  box-shadow: 0 2px 8px rgba(15, 23, 42, 0.1);
  border-color: #94a3b8;
}

.branch-node {
  min-width: 80px;
  min-height: 36px;
  transition:
    box-shadow 0.2s ease,
    border-color 0.2s ease;
}

.branch-node:active:not(.branch-node--sheet-pick) {
  cursor: grabbing;
}

.branch-node-ring {
  width: fit-content;
  height: fit-content;
}

.branch-node :deep(.vue-flow__handle) {
  opacity: 0;
  border: none;
  background: transparent;
}

.mm-branch-text-row {
  display: flex;
  align-items: center;
  width: fit-content;
  min-width: 0;
  max-width: 100%;
}

.mind-map-underline-node .mm-branch-text-row {
  align-items: flex-start;
  width: 100%;
}

.mm-branch-number {
  flex-shrink: 0;
  white-space: nowrap;
  color: inherit;
  user-select: none;
  pointer-events: none;
}
</style>
