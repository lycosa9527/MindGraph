<script setup lang="ts">
import { computed, nextTick, onUnmounted, ref, watch } from 'vue'

import TrainingMarkClose from '@/components/training/TrainingMarkClose.vue'
import TrainingMarkHandles from '@/components/training/TrainingMarkHandles.vue'
import TrainingObjectBar from '@/components/training/TrainingObjectBar.vue'
import TrainingTextColorField from '@/components/training/TrainingTextColorField.vue'
import { eventBus } from '@/composables/core/useEventBus'
import { useLanguage } from '@/composables/core/useLanguage'
import type { MarkOrder } from '@/composables/training/trainingMarkArrange'
import { insertShapeBox, insertShapeForm, shapeCornerRadius } from '@/config/trainingInsert'
import {
  SHAPE_FILL_DEFAULT,
  SHAPE_STROKE_DEFAULT,
  shapeDashArray,
  shapeFill,
  shapeHasFill,
  shapeHasStroke,
  shapePath,
  shapeStroke,
  shapeTextColor,
  shapeTextSize,
  shapeWeight,
} from '@/config/trainingShapes'
import type { TextBoxEdge } from '@/config/trainingTextBubbles'
import { textFontStack } from '@/config/trainingTextFormat'
import type { TrainingStepOverlay } from '@/types/training'

const props = defineProps<{
  overlay: TrainingStepOverlay
  editable?: boolean
  selected?: boolean
  painting?: boolean
}>()

const emit = defineEmits<{
  drag: [event: PointerEvent]
  resize: [event: PointerEvent, edge: TextBoxEdge]
  adjust: [event: PointerEvent]
  rotate: [event: PointerEvent]
  close: []
  change: [patch: Partial<TrainingStepOverlay>]
  arrange: [order: MarkOrder]
  paint: []
}>()

const { t } = useLanguage()
const form = computed(() => insertShapeForm(props.overlay.form))
const radius = computed(() => shapeCornerRadius(props.overlay))
const path = computed(() => shapePath(form.value, radius.value))
const colorPanel = ref<'ink' | 'stroke' | null>(null)
const editing = ref(false)
const textRef = ref<HTMLElement | null>(null)

const barSide = computed(() => ((props.overlay.x ?? 50) > 78 ? 'left' : 'right'))
const textStyle = computed(() => ({
  color: shapeTextColor(props.overlay),
  fontSize: `${shapeTextSize(props.overlay)}px`,
  fontFamily: textFontStack(props.overlay),
  fontWeight: props.overlay.bold ? '700' : undefined,
  fontStyle: props.overlay.italic ? 'italic' : undefined,
  textAlign: props.overlay.align || 'center',
  paddingBottom: form.value === 'callout' ? '26%' : undefined,
}))

watch(
  () => props.selected,
  (on) => {
    if (!on) {
      colorPanel.value = null
      if (editing.value) commitText()
    }
  }
)

function toggleColor(kind: 'ink' | 'stroke'): void {
  colorPanel.value = colorPanel.value === kind ? null : kind
}

function pickColor(kind: 'ink' | 'stroke', color: string): void {
  emit('change', { [kind]: color })
}

/** A line has no text box, so it never starts typing. */
async function startEdit(): Promise<void> {
  if (!props.editable || form.value === 'line') return
  editing.value = true
  await nextTick()
  const el = textRef.value
  if (!el) return
  el.focus()
  const range = document.createRange()
  range.selectNodeContents(el)
  range.collapse(false)
  const selection = window.getSelection()
  selection?.removeAllRanges()
  selection?.addRange(range)
}

const stopEdit = eventBus.on('training:object_edit_requested', (payload) => {
  if (payload.id === props.overlay.id) void startEdit()
})

onUnmounted(stopEdit)

function commitText(): void {
  const el = textRef.value
  editing.value = false
  if (!el) return
  const text = el.innerText.replace(/\n$/, '')
  if (text !== (props.overlay.text || '')) emit('change', { text })
}

function onTextKey(event: KeyboardEvent): void {
  if (event.key === 'Escape') {
    event.preventDefault()
    textRef.value?.blur()
  }
}
</script>

<template>
  <div
    class="insert-shape"
    :class="{ 'is-selected': selected, 'is-editing': editing }"
    :style="insertShapeBox(overlay)"
    @pointerdown="editing ? undefined : emit('drag', $event)"
    @dblclick="startEdit"
  >
    <TrainingObjectBar
      v-if="editable && selected && !editing"
      :painting="painting"
      :side="barSide"
      @dblclick.stop
      @arrange="emit('arrange', $event)"
      @paint="emit('paint')"
    >
      <TrainingTextColorField
        v-if="form !== 'line'"
        kind="stroke"
        panel="side"
        :label="t('training.builder.propsFill')"
        :value="shapeHasFill(overlay) ? shapeFill(overlay) : SHAPE_FILL_DEFAULT"
        :open="colorPanel === 'ink'"
        allow-none
        :none="!shapeHasFill(overlay)"
        none-label-key="training.builder.propsFillNone"
        @toggle="toggleColor('ink')"
        @pick="pickColor('ink', $event)"
      />
      <TrainingTextColorField
        kind="stroke"
        panel="side"
        :label="t('training.builder.propsLine')"
        :value="shapeHasStroke(overlay) ? shapeStroke(overlay) : SHAPE_STROKE_DEFAULT"
        :open="colorPanel === 'stroke'"
        allow-none
        :none="!shapeHasStroke(overlay)"
        none-label-key="training.builder.propsLineNone"
        @toggle="toggleColor('stroke')"
        @pick="pickColor('stroke', $event)"
      />
    </TrainingObjectBar>
    <svg
      class="insert-shape__svg"
      viewBox="0 0 100 100"
      preserveAspectRatio="none"
      aria-hidden="true"
    >
      <path
        :d="path"
        :fill="shapeFill(overlay)"
        :stroke="shapeStroke(overlay)"
        :stroke-width="shapeWeight(overlay)"
        :stroke-dasharray="shapeDashArray(overlay)"
        stroke-linejoin="round"
      />
    </svg>
    <div
      v-if="editing || overlay.text"
      ref="textRef"
      class="insert-shape__text"
      :style="textStyle"
      :contenteditable="editing ? 'plaintext-only' : 'false'"
      @pointerdown="editing ? $event.stopPropagation() : undefined"
      @blur="commitText"
      @keydown="onTextKey"
    >
      {{ overlay.text }}
    </div>
    <span
      v-if="editable && selected && form === 'round'"
      class="insert-shape__radius"
      :style="{ left: `${radius}%` }"
      :title="t('training.builder.shapeCorner')"
      @pointerdown.stop="emit('adjust', $event)"
    />
    <TrainingMarkHandles
      v-if="editable && selected"
      rotatable
      @pick="(event, edge) => emit('resize', event, edge)"
      @turn="emit('rotate', $event)"
    />
    <TrainingMarkClose
      v-if="editable && selected && !editing"
      @close="emit('close')"
    />
  </div>
</template>

<style scoped>
.insert-shape {
  position: absolute;
  z-index: 2;
  box-sizing: border-box;
  transform: translate(-50%, -50%) rotate(var(--mark-rot, 0deg));
}
.insert-shape.is-selected {
  z-index: 4;
  outline: 1px solid #78716c;
  outline-offset: 0;
}
.insert-shape.is-editing {
  outline-style: dashed;
}
.insert-shape__svg {
  display: block;
  width: 100%;
  height: 100%;
  overflow: visible;
}
.insert-shape__svg path {
  vector-effect: non-scaling-stroke;
}
.insert-shape__text {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  box-sizing: border-box;
  padding: 8% 12%;
  overflow: hidden;
  line-height: 1.3;
  white-space: pre-wrap;
  word-break: break-word;
  outline: none;
  pointer-events: none;
}
.insert-shape.is-editing .insert-shape__text {
  pointer-events: auto;
  cursor: text;
}
.insert-shape__radius {
  position: absolute;
  top: 0;
  z-index: 3;
  width: 9px;
  height: 9px;
  border: 1px solid #1c1917;
  border-radius: 999px;
  background: #fbbf24;
  transform: translate(-50%, -50%);
}
</style>
