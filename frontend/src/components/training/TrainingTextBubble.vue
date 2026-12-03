<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'

import {
  AlignCenter,
  AlignLeft,
  AlignRight,
  Bold,
  Italic,
  List,
  ListOrdered,
  Minus,
  Plus,
} from '@lucide/vue'

import TrainingMarkClose from '@/components/training/TrainingMarkClose.vue'
import TrainingMarkHandles from '@/components/training/TrainingMarkHandles.vue'
import TrainingStoneSelect from '@/components/training/TrainingStoneSelect.vue'
import TrainingTextColorField from '@/components/training/TrainingTextColorField.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { insertFieldLabel } from '@/config/trainingInsert'
import { TRAINING_SLOT_PLACEHOLDER } from '@/config/trainingSlideLayouts'
import {
  TRAINING_TEXT_SIZE_STEP,
  type TextBoxEdge,
  textBoxEdges,
  textBubbleAlign,
  textBubbleAutoFit,
  textBubbleBox,
  textBubbleDragReady,
  textBubbleFaceStyle,
  textBubbleFontSize,
  textBubbleHasStroke,
  textBubbleHeight,
  textBubbleInk,
  textBubbleIsBold,
  textBubbleIsItalic,
  textBubbleStroke,
} from '@/config/trainingTextBubbles'
import {
  TRAINING_TEXT_FONTS,
  TRAINING_TEXT_LEADINGS,
  type TextFormatPatch,
  continueTextList,
  renumberTextList,
  textFont,
  textLeading,
  textList,
} from '@/config/trainingTextFormat'
import type { TrainingStepOverlay, TrainingTextAlign } from '@/types/training'

const props = defineProps<{
  overlay: TrainingStepOverlay
  editable?: boolean
  selected?: boolean
  slideNumber?: number
}>()

const emit = defineEmits<{
  drag: [event: PointerEvent]
  resize: [event: PointerEvent, edge: TextBoxEdge]
  fit: [height: number]
  select: []
  edit: [text: string]
  bumpFont: [delta: number]
  toggleBold: []
  toggleItalic: []
  align: [align: TrainingTextAlign]
  ink: [color: string]
  stroke: [color: string]
  format: [patch: TextFormatPatch]
  rotate: [event: PointerEvent]
  close: []
  discard: []
}>()

const fontOptions = computed(() =>
  TRAINING_TEXT_FONTS.map((row) => ({
    value: row.id,
    label: t(row.labelKey),
    labelKey: row.labelKey,
  }))
)
const leadingOptions = TRAINING_TEXT_LEADINGS.map((value) => ({
  value: String(value),
  label: `${value.toFixed(1)}×`,
}))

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
const barBelow = computed(() => (props.overlay.y ?? 42) - (props.overlay.h ?? 16) / 2 < 12)
const boxRef = ref<HTMLElement | null>(null)
const editorRef = ref<HTMLTextAreaElement | null>(null)
const autoFit = computed(() => textBubbleAutoFit(props.overlay))
const edges = computed(() => textBoxEdges(props.overlay))
const colorPanel = ref<'ink' | 'stroke' | null>(null)
let pendingDrag: { id: number; x: number; y: number } | null = null

async function focusEditor(): Promise<void> {
  if (!props.editable || !props.selected) return
  await nextTick()
  editorRef.value?.focus()
}

onMounted(() => {
  void focusEditor()
})

watch(
  () => props.selected,
  (selected) => {
    if (!selected) colorPanel.value = null
    if (!selected && props.editable && autoFit.value && !(props.overlay.text || '').trim()) {
      emit('discard')
      return
    }
    void focusEditor()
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

function toggleColor(kind: 'ink' | 'stroke'): void {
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

function onFont(value: string): void {
  const font = TRAINING_TEXT_FONTS.find((row) => row.id === value)?.id
  if (font) emit('format', { font })
}

function onChromePointer(event: PointerEvent): void {
  if (!props.editable) return
  emit('select')
  const host = event.currentTarget
  if (event.target instanceof HTMLTextAreaElement) {
    pendingDrag = { id: event.pointerId, x: event.clientX, y: event.clientY }
    if (host instanceof Element) host.setPointerCapture(event.pointerId)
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

function onChromeRelease(event: PointerEvent): void {
  if (pendingDrag && event.pointerId === pendingDrag.id) pendingDrag = null
}

function onResizePointer(event: PointerEvent, edge: TextBoxEdge): void {
  emit('select')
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
      'text-bubble--bar-below': barBelow,
      'text-bubble--bare': !textBubbleHasStroke(overlay),
    }"
    :style="textBubbleBox(overlay)"
    @pointerdown="onChromePointer"
    @pointermove="onChromeMove"
    @pointerup="onChromeRelease"
    @pointercancel="onChromeRelease"
  >
    <div
      v-if="editable && selected"
      class="text-bubble__bar"
      role="toolbar"
      :aria-label="t('training.builder.toolText')"
      @pointerdown.stop
    >
      <button
        type="button"
        class="text-bubble__btn"
        :title="t('training.builder.textSmaller')"
        :aria-label="t('training.builder.textSmaller')"
        @click="emit('bumpFont', -TRAINING_TEXT_SIZE_STEP)"
      >
        <Minus :size="13" />
      </button>
      <span class="text-bubble__size">{{ textBubbleFontSize(overlay) }}</span>
      <button
        type="button"
        class="text-bubble__btn"
        :title="t('training.builder.textLarger')"
        :aria-label="t('training.builder.textLarger')"
        @click="emit('bumpFont', TRAINING_TEXT_SIZE_STEP)"
      >
        <Plus :size="13" />
      </button>
      <button
        type="button"
        class="text-bubble__btn"
        :class="{ 'is-on': textBubbleIsBold(overlay) }"
        :title="t('training.builder.textBold')"
        :aria-label="t('training.builder.textBold')"
        @click="emit('toggleBold')"
      >
        <Bold :size="13" />
      </button>
      <button
        type="button"
        class="text-bubble__btn"
        :class="{ 'is-on': textBubbleIsItalic(overlay) }"
        :title="t('training.builder.textItalic')"
        :aria-label="t('training.builder.textItalic')"
        @click="emit('toggleItalic')"
      >
        <Italic :size="13" />
      </button>
      <button
        type="button"
        class="text-bubble__btn"
        :class="{ 'is-on': textBubbleAlign(overlay) === 'left' }"
        :title="t('training.builder.textAlignLeft')"
        :aria-label="t('training.builder.textAlignLeft')"
        @click="emit('align', 'left')"
      >
        <AlignLeft :size="13" />
      </button>
      <button
        type="button"
        class="text-bubble__btn"
        :class="{ 'is-on': textBubbleAlign(overlay) === 'center' }"
        :title="t('training.builder.textAlignCenter')"
        :aria-label="t('training.builder.textAlignCenter')"
        @click="emit('align', 'center')"
      >
        <AlignCenter :size="13" />
      </button>
      <button
        type="button"
        class="text-bubble__btn"
        :class="{ 'is-on': textBubbleAlign(overlay) === 'right' }"
        :title="t('training.builder.textAlignRight')"
        :aria-label="t('training.builder.textAlignRight')"
        @click="emit('align', 'right')"
      >
        <AlignRight :size="13" />
      </button>
      <button
        type="button"
        class="text-bubble__btn"
        :class="{ 'is-on': textList(overlay) === 'bullet' }"
        :title="t('training.builder.textBullets')"
        :aria-label="t('training.builder.textBullets')"
        @click="emit('format', { list: 'bullet' })"
      >
        <List :size="13" />
      </button>
      <button
        type="button"
        class="text-bubble__btn"
        :class="{ 'is-on': textList(overlay) === 'number' }"
        :title="t('training.builder.textNumbers')"
        :aria-label="t('training.builder.textNumbers')"
        @click="emit('format', { list: 'number' })"
      >
        <ListOrdered :size="13" />
      </button>
      <TrainingStoneSelect
        class="text-bubble__select text-bubble__select--font"
        :model-value="textFont(overlay)"
        :options="fontOptions"
        :aria-label="t('training.builder.textFont')"
        @change="onFont"
      />
      <TrainingStoneSelect
        class="text-bubble__select"
        :model-value="String(textLeading(overlay))"
        :options="leadingOptions"
        :aria-label="t('training.builder.textLeading')"
        @change="emit('format', { leading: Number($event) })"
      />
      <TrainingTextColorField
        kind="ink"
        :label="t('training.builder.textInk')"
        :value="textBubbleInk(overlay)"
        :open="colorPanel === 'ink'"
        @toggle="toggleColor('ink')"
        @pick="emit('ink', $event)"
      />
      <TrainingTextColorField
        kind="stroke"
        :label="t('training.builder.textStroke')"
        :value="textBubbleStroke(overlay)"
        allow-none
        :none="!textBubbleHasStroke(overlay)"
        :open="colorPanel === 'stroke'"
        @toggle="toggleColor('stroke')"
        @pick="emit('stroke', $event)"
      />
      <TrainingMarkClose
        anchor="inline"
        @close="emit('close')"
      />
    </div>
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
  background: #fffef8;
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
  background: #fffef8;
  transform: rotate(45deg);
}
.text-bubble--box {
  border-radius: 2px;
  background: transparent;
  box-shadow: none;
  padding: 0.25rem 0.35rem;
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
.text-bubble__bar {
  rotate: calc(-1 * var(--mark-rot, 0deg));
  position: absolute;
  right: 0;
  bottom: calc(100% + 0.4rem);
  z-index: 5;
  display: flex;
  width: max-content;
  max-width: 30rem;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.12rem;
  border: 1px solid #e7e5e4;
  border-radius: 10px;
  background: #fff;
  padding: 0.2rem 0.28rem;
  box-shadow:
    0 4px 6px -1px rgb(0 0 0 / 0.07),
    0 2px 4px -2px rgb(0 0 0 / 0.05);
}
.text-bubble__select {
  width: 3.6rem;
}
.text-bubble__select--font {
  width: 4.6rem;
}
.text-bubble__select :deep(.el-select__wrapper) {
  min-height: 1.35rem;
  padding: 0 0.3rem;
  font-size: 11px;
}
.text-bubble--bar-below .text-bubble__bar {
  top: calc(100% + 0.4rem);
  bottom: auto;
}
.text-bubble__size {
  min-width: 1.3rem;
  color: #57534e;
  font-size: 0.68rem;
  font-weight: 650;
  text-align: center;
}
.text-bubble__btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 1.35rem;
  height: 1.35rem;
  border: 0;
  border-radius: 0.3rem;
  background: transparent;
  color: #44403c;
  cursor: pointer;
}
.text-bubble__btn:hover {
  background: #f5f5f4;
  color: #1c1917;
}
.text-bubble__btn.is-on {
  background: #e7e5e4;
  color: #1c1917;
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
}
.text-bubble__edit::placeholder {
  color: #a8a29e;
}
</style>
