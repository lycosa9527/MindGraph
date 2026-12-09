<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'

import TrainingMarkClose from '@/components/training/TrainingMarkClose.vue'
import TrainingMarkHandles from '@/components/training/TrainingMarkHandles.vue'
import TrainingObjectBar from '@/components/training/TrainingObjectBar.vue'
import TrainingTextColorField from '@/components/training/TrainingTextColorField.vue'
import { eventBus } from '@/composables/core/useEventBus'
import { useLanguage } from '@/composables/core/useLanguage'
import type { MarkOrder } from '@/composables/training/trainingMarkArrange'
import { insertFieldLabel } from '@/config/trainingInsert'
import { TRAINING_SLOT_PLACEHOLDER } from '@/config/trainingSlideLayouts'
import {
  TRAINING_TEXT_STROKE_DEFAULT,
  type TextBoxEdge,
  textBoxEdges,
  textBubbleAutoFit,
  textBubbleBox,
  textBubbleDragReady,
  textBubbleFaceStyle,
  textBubbleFill,
  textBubbleHasFill,
  textBubbleHasStroke,
  textBubbleHeight,
  textBubbleShadowOn,
  textBubbleStroke,
} from '@/config/trainingTextBubbles'
import { continueTextList, renumberTextList, textList } from '@/config/trainingTextFormat'
import type { TrainingStepOverlay } from '@/types/training'

const props = defineProps<{
  overlay: TrainingStepOverlay
  editable?: boolean
  selected?: boolean
  slideNumber?: number
  painting?: boolean
}>()

const emit = defineEmits<{
  drag: [event: PointerEvent]
  resize: [event: PointerEvent, edge: TextBoxEdge]
  fit: [height: number]
  select: [additive: boolean]
  edit: [text: string]
  fill: [color: string]
  stroke: [color: string]
  arrange: [order: MarkOrder]
  paint: []
  rotate: [event: PointerEvent]
  close: []
  discard: []
}>()

const { t, currentLanguage } = useLanguage()
const fieldLabel = computed(() => {
  const field = props.overlay.field
  if (!field) return ''
  return insertFieldLabel(field, props.slideNumber ?? 1, new Date(), currentLanguage.value || 'en')
})
const placeholder = computed(() =>
  t(
    props.overlay.slot
      ? TRAINING_SLOT_PLACEHOLDER[props.overlay.slot]
      : 'training.builder.textPlaceholder'
  )
)
const emptySlot = computed(() => Boolean(props.overlay.slot) && !(props.overlay.text || '').trim())
const barSide = computed(() => ((props.overlay.x ?? 50) > 78 ? 'left' : 'right'))
const boxRef = ref<HTMLElement | null>(null)
const editorRef = ref<HTMLTextAreaElement | null>(null)
const autoFit = computed(() => textBubbleAutoFit(props.overlay))
const edges = computed(() => textBoxEdges(props.overlay))
const colorPanel = ref<'fill' | 'stroke' | null>(null)
let pendingDrag: { id: number; x: number; y: number } | null = null

async function focusEditor(): Promise<void> {
  if (!props.editable || !props.selected) return
  await nextTick()
  editorRef.value?.focus()
}

onMounted(() => {
  void focusEditor()
})

const stopEdit = eventBus.on('training:object_edit_requested', (payload) => {
  if (payload.id !== props.overlay.id) return
  void focusEditor()
})

onUnmounted(stopEdit)

watch(
  () => props.selected,
  (selected) => {
    if (!selected) colorPanel.value = null
    if (!selected && props.editable && autoFit.value && !(props.overlay.text || '').trim()) {
      emit('discard')
      return
    }
    if (selected && !(props.overlay.text || '').trim()) void focusEditor()
  }
)

watch(
  () => {
    const row = props.overlay
    return [row.text, row.size, row.font, row.leading, row.list, row.bold, row.w, row.form]
  },
  () => {
    if (props.editable && props.selected) void fitHeight()
  }
)

/** Measures the text and reports the box height (page %) that fits it exactly. */
async function fitHeight(): Promise<void> {
  if (!autoFit.value) return
  await nextTick()
  const box = boxRef.value
  const editor = editorRef.value
  const page = box?.offsetParent
  if (!box || !editor || !(page instanceof HTMLElement) || page.clientHeight < 8) return
  const chrome = box.offsetHeight - editor.offsetHeight
  const height = editor.style.height
  editor.style.height = '0px'
  const content = editor.scrollHeight
  editor.style.height = height
  const next = ((content + chrome) / page.clientHeight) * 100
  if (Math.abs(next - textBubbleHeight(props.overlay)) > 0.3) emit('fit', next)
}

function onEscape(): void {
  editorRef.value?.blur()
}

function toggleColor(kind: 'fill' | 'stroke'): void {
  colorPanel.value = colorPanel.value === kind ? null : kind
}

async function writeText(text: string, caret: number): Promise<void> {
  emit('edit', text)
  await nextTick()
  const editor = editorRef.value
  if (editor && editor.value === text) editor.setSelectionRange(caret, caret)
}

function onInput(event: Event): void {
  const target = event.target
  if (!(target instanceof HTMLTextAreaElement)) return
  const list = textList(props.overlay)
  if (list && !(event instanceof InputEvent && event.isComposing)) {
    const next = renumberTextList(target.value, target.selectionStart, list)
    if (next.text !== target.value) {
      void writeText(next.text, next.caret)
      return
    }
  }
  emit('edit', target.value)
}

function onEnter(event: KeyboardEvent): void {
  const list = textList(props.overlay)
  const target = event.target
  if (!list || event.shiftKey || event.isComposing || !(target instanceof HTMLTextAreaElement)) {
    return
  }
  event.preventDefault()
  const next = continueTextList(target.value, target.selectionStart, list)
  void writeText(next.text, next.caret)
}

function onChromePointer(event: PointerEvent): void {
  if (!props.editable) return
  const host = event.currentTarget
  if (event.target instanceof HTMLTextAreaElement) {
    const additive = event.shiftKey || event.ctrlKey || event.metaKey
    emit('select', additive)
    // The first click selects the box, and a drag on that click moves it.
    // Once the box is selected, the next drag selects text instead.
    if (additive || !props.selected) event.preventDefault()
    if (!additive && !props.selected) {
      pendingDrag = { id: event.pointerId, x: event.clientX, y: event.clientY }
      if (host instanceof Element) host.setPointerCapture(event.pointerId)
    }
    return
  }
  pendingDrag = null
  emit('drag', event)
}

function onChromeMove(event: PointerEvent): void {
  if (!pendingDrag || event.pointerId !== pendingDrag.id) return
  if (!textBubbleDragReady(pendingDrag.x, pendingDrag.y, event.clientX, event.clientY)) return
  pendingDrag = null
  editorRef.value?.blur()
  emit('drag', event)
}

/** A click into the text without a drag starts typing, as in PowerPoint. */
function onChromeRelease(event: PointerEvent): void {
  if (!pendingDrag || event.pointerId !== pendingDrag.id) return
  pendingDrag = null
  if (event.type === 'pointerup') void focusEditor()
}

function onResizePointer(event: PointerEvent, edge: TextBoxEdge): void {
  emit('resize', event, edge)
}
</script>

<template>
  <div
    v-if="editable || !emptySlot"
    ref="boxRef"
    class="text-bubble"
    :class="{
      'is-selected': selected,
      'is-editable': editable,
      'text-bubble--box': overlay.form === 'box',
      'text-bubble--slot': overlay.slot && !overlay.stroke,
      'text-bubble--bare': !textBubbleHasStroke(overlay),
      'is-flat': !textBubbleShadowOn(overlay),
      'is-shadow': textBubbleShadowOn(overlay) && overlay.form === 'box',
    }"
    :style="textBubbleBox(overlay)"
    @pointerdown="onChromePointer"
    @pointermove="onChromeMove"
    @pointerup="onChromeRelease"
    @pointercancel="onChromeRelease"
  >
    <TrainingObjectBar
      v-if="editable && selected"
      :painting="painting"
      :side="barSide"
      @arrange="emit('arrange', $event)"
      @paint="emit('paint')"
    >
      <TrainingTextColorField
        kind="stroke"
        panel="side"
        :label="t('training.builder.propsFill')"
        :value="textBubbleHasFill(overlay) ? textBubbleFill(overlay) : '#fffef8'"
        allow-none
        :none="!textBubbleHasFill(overlay)"
        none-label-key="training.builder.propsFillNone"
        :open="colorPanel === 'fill'"
        @toggle="toggleColor('fill')"
        @pick="emit('fill', $event)"
      />
      <TrainingTextColorField
        kind="stroke"
        panel="side"
        :label="t('training.builder.propsLine')"
        :value="
          textBubbleHasStroke(overlay) ? textBubbleStroke(overlay) : TRAINING_TEXT_STROKE_DEFAULT
        "
        allow-none
        :none="!textBubbleHasStroke(overlay)"
        none-label-key="training.builder.propsLineNone"
        :open="colorPanel === 'stroke'"
        @toggle="toggleColor('stroke')"
        @pick="emit('stroke', $event)"
      />
    </TrainingObjectBar>
    <TrainingMarkClose
      v-if="editable && selected"
      @close="emit('close')"
    />
    <textarea
      v-if="editable && !fieldLabel"
      ref="editorRef"
      class="text-bubble__face text-bubble__edit"
      :style="textBubbleFaceStyle(overlay)"
      :value="overlay.text || ''"
      :placeholder="placeholder"
      @input="onInput"
      @keydown.enter="onEnter"
      @keydown.esc="onEscape"
    />
    <p
      v-else
      class="text-bubble__face"
      :style="textBubbleFaceStyle(overlay)"
    >
      {{ fieldLabel || overlay.text }}
    </p>
    <TrainingMarkHandles
      v-if="editable && selected"
      :edges="edges"
      rotatable
      @pick="onResizePointer"
      @turn="emit('rotate', $event)"
    />
  </div>
</template>

<style scoped>
.text-bubble {
  position: absolute;
  z-index: 2;
  display: flex;
  max-width: none;
  box-sizing: border-box;
  padding: 0.7rem 0.7rem 0.82rem;
  transform: translate(-50%, -50%) rotate(var(--mark-rot, 0deg));
  border: 1.5px solid var(--bubble-stroke, #d6d3d1);
  border-radius: 1.05rem;
  background: var(--bubble-fill, #fffef8);
  box-shadow:
    0 8px 22px rgb(28 25 23 / 0.12),
    0 1px 0 rgb(255 255 255 / 0.8) inset;
}
.text-bubble::after {
  content: '';
  position: absolute;
  left: 1.1rem;
  bottom: -0.42rem;
  width: 0.72rem;
  height: 0.72rem;
  border-right: 1.5px solid var(--bubble-stroke, #d6d3d1);
  border-bottom: 1.5px solid var(--bubble-stroke, #d6d3d1);
  background: var(--bubble-fill, #fffef8);
  transform: rotate(45deg);
}
.text-bubble.is-flat {
  box-shadow: none;
}
.text-bubble--box {
  border-radius: 2px;
  background: var(--bubble-fill, transparent);
  box-shadow: none;
  padding: 0.25rem 0.35rem;
}
.text-bubble--box.is-shadow {
  box-shadow: 0 8px 22px rgb(28 25 23 / 0.12);
}
.text-bubble--box::after {
  display: none;
}
.text-bubble--slot {
  border-color: transparent;
}
.text-bubble--slot.is-editable {
  border-style: dashed;
  border-color: #a8a29e;
}
.text-bubble--bare {
  border-color: transparent;
}
.text-bubble.is-editable {
  cursor: move;
}
.text-bubble.is-editable:hover:not(.is-selected) {
  outline: 1px solid #d6d3d1;
}
.text-bubble.is-selected {
  z-index: 4;
  outline: 1px solid #78716c;
  outline-offset: 0;
}
.text-bubble.is-selected:focus-within {
  outline-style: dashed;
}
.text-bubble__face {
  box-sizing: border-box;
  flex: 1;
  width: 100%;
  min-height: 0;
  margin: 0;
  padding: 0.15rem 0.2rem 0.25rem;
  color: #1c1917;
  white-space: pre-wrap;
  overflow: hidden;
}
.text-bubble__edit {
  resize: none;
  border: 0;
  background: transparent;
  outline: none;
  overflow: auto;
  cursor: text;
  user-select: text;
}
.text-bubble__edit::placeholder {
  color: #a8a29e;
}
</style>
