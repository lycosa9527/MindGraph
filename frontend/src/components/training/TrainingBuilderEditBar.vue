<script setup lang="ts">
/**
 * Edit tab: font, size, and the usual text styles for the selected box.
 */
import { computed, ref, watch } from 'vue'

import { ElButton } from 'element-plus'

import { AlignCenter, AlignLeft, AlignRight, Bold, Italic, List, ListOrdered } from '@lucide/vue'

import TrainingStoneSelect from '@/components/training/TrainingStoneSelect.vue'
import TrainingTextColorField from '@/components/training/TrainingTextColorField.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { shapeTextSize } from '@/config/trainingShapes'
import {
  clampTextSize,
  setTextBubbleAlign,
  setTextBubbleInk,
  textBubbleFontSize,
  textBubbleInk,
  textBubbleIsBold,
  textBubbleIsItalic,
  toggleTextBubbleBold,
  toggleTextBubbleItalic,
} from '@/config/trainingTextBubbles'
import {
  TRAINING_TEXT_FONTS,
  TRAINING_TEXT_LEADINGS,
  applyTextFormat,
  textFont,
  textLeading,
  textList,
} from '@/config/trainingTextFormat'
import type {
  TrainingCourseStep,
  TrainingStepOverlay,
  TrainingTextAlign,
  TrainingTextList,
} from '@/types/training'

const TEXT_SIZES = [12, 14, 16, 18, 20, 24, 28, 32, 36, 40]
const TABLE_SIZES = [10, 12, 14, 16, 18, 20, 24, 28, 32]

const ALIGNS: readonly { id: TrainingTextAlign; labelKey: string }[] = [
  { id: 'left', labelKey: 'training.builder.textAlignLeft' },
  { id: 'center', labelKey: 'training.builder.textAlignCenter' },
  { id: 'right', labelKey: 'training.builder.textAlignRight' },
]

const props = defineProps<{
  step: TrainingCourseStep
  selectedId?: string | null
}>()

const emit = defineEmits<{
  awake: []
}>()

const { t } = useLanguage()
const inkOpen = ref(false)

const mark = computed(() => {
  const id = props.selectedId
  if (!id) return null
  const row = (props.step.overlays || []).find((item) => item.id === id)
  if (!row) return null
  if (row.kind === 'text' || row.kind === 'table') return row
  if (row.kind === 'shape' && row.form !== 'line') return row
  return null
})

const isText = computed(() => mark.value?.kind === 'text')
const canStyle = computed(() => mark.value?.kind === 'text' || mark.value?.kind === 'shape')

watch(
  () => props.selectedId,
  () => {
    inkOpen.value = false
  }
)

const fontOptions = computed(() =>
  TRAINING_TEXT_FONTS.map((row) => ({
    value: row.id,
    label: String(t(row.labelKey)),
  }))
)

const sizeOptions = computed(() => {
  const current = mark.value ? sizeOf(mark.value) : 18
  const base = mark.value?.kind === 'table' ? TABLE_SIZES : TEXT_SIZES
  const values = base.includes(current) ? base : [current, ...base]
  return values.map((value) => ({ value: String(value), label: String(value) }))
})

function leadingLabel(value: number, current: number, known: boolean): string {
  const text = !known && value === current ? String(value) : value.toFixed(1)
  return `${text}×`
}

const leadingOptions = computed(() => {
  const current = mark.value ? textLeading(mark.value) : 1.2
  const known = TRAINING_TEXT_LEADINGS.some((row) => row === current)
  const values = known ? [...TRAINING_TEXT_LEADINGS] : [current, ...TRAINING_TEXT_LEADINGS]
  return values.map((value) => ({
    value: String(value),
    label: leadingLabel(value, current, known),
  }))
})

const fontValue = computed(() => (mark.value ? textFont(mark.value) : 'sans'))
const sizeValue = computed(() => (mark.value ? String(sizeOf(mark.value)) : '18'))
const leadingValue = computed(() => (mark.value ? String(textLeading(mark.value)) : '1.2'))
const inkValue = computed(() => (mark.value ? textBubbleInk(mark.value) : '#1c1917'))
const boldOn = computed(() => (mark.value ? textBubbleIsBold(mark.value) : false))
const italicOn = computed(() => (mark.value ? textBubbleIsItalic(mark.value) : false))
const listKind = computed(() => (mark.value ? textList(mark.value) : null))

function sizeOf(row: TrainingStepOverlay): number {
  if (row.kind === 'shape') return shapeTextSize(row)
  if (row.kind === 'table') {
    const value = row.size
    return typeof value === 'number' && Number.isFinite(value)
      ? Math.min(32, Math.max(9, Math.round(value)))
      : 13
  }
  return textBubbleFontSize(row)
}

function alignOf(row: TrainingStepOverlay): TrainingTextAlign {
  if (row.align === 'left' || row.align === 'center' || row.align === 'right') return row.align
  return row.kind === 'shape' ? 'center' : 'left'
}

function apply(change: (row: TrainingStepOverlay) => void): void {
  const row = mark.value
  if (!row) return
  change(row)
  emit('awake')
}

function setFont(value: string): void {
  const font = TRAINING_TEXT_FONTS.find((item) => item.id === value)?.id
  if (!font) return
  apply((row) => applyTextFormat(row, { font }))
}

function setSize(value: string): void {
  const size = Number(value)
  if (!Number.isFinite(size)) return
  apply((row) => {
    if (row.kind === 'shape') row.size = Math.min(40, Math.max(10, Math.round(size)))
    else if (row.kind === 'table') row.size = Math.min(32, Math.max(9, Math.round(size)))
    else row.size = clampTextSize(size)
  })
}

function setLeading(value: string): void {
  const leading = Number(value)
  if (!Number.isFinite(leading)) return
  apply((row) => applyTextFormat(row, { leading }))
}

function toggleBold(): void {
  apply((row) => toggleTextBubbleBold(row))
}

function toggleItalic(): void {
  apply((row) => toggleTextBubbleItalic(row))
}

function setAlign(align: TrainingTextAlign): void {
  apply((row) => setTextBubbleAlign(row, align))
}

function setList(list: TrainingTextList): void {
  apply((row) => applyTextFormat(row, { list }))
}

function pickInk(color: string): void {
  inkOpen.value = false
  apply((row) => setTextBubbleInk(row, color))
}

function alignPressed(align: TrainingTextAlign): boolean {
  const row = mark.value
  return row ? alignOf(row) === align : false
}
</script>

<template>
  <div class="builder-ribbon__pane">
    <p
      v-if="!mark"
      class="edit-bar__hint"
    >
      <I18nText k="training.builder.editPickText" />
    </p>
    <section class="builder-ribbon__group">
      <div class="builder-ribbon__tools">
        <div class="edit-bar__font">
          <TrainingStoneSelect
            :model-value="fontValue"
            :options="fontOptions"
            :disabled="!mark"
            :aria-label="t('training.builder.textFont')"
            @change="setFont"
          />
        </div>
        <div class="edit-bar__size">
          <TrainingStoneSelect
            :model-value="sizeValue"
            :options="sizeOptions"
            :disabled="!mark"
            :aria-label="t('training.builder.textSize')"
            @change="setSize"
          />
        </div>
      </div>
    </section>
    <section class="builder-ribbon__group">
      <div class="builder-ribbon__tools">
        <ElButton
          size="small"
          class="admin-swiss-btn"
          :class="{ 'is-on': boldOn }"
          :disabled="!canStyle"
          :aria-pressed="boldOn"
          :aria-label="t('training.builder.textBold')"
          @click="toggleBold"
        >
          <Bold
            :size="15"
            aria-hidden="true"
          />
        </ElButton>
        <ElButton
          size="small"
          class="admin-swiss-btn"
          :class="{ 'is-on': italicOn }"
          :disabled="!canStyle"
          :aria-pressed="italicOn"
          :aria-label="t('training.builder.textItalic')"
          @click="toggleItalic"
        >
          <Italic
            :size="15"
            aria-hidden="true"
          />
        </ElButton>
        <ElButton
          v-for="align in ALIGNS"
          :key="align.id"
          size="small"
          class="admin-swiss-btn"
          :class="{ 'is-on': alignPressed(align.id) }"
          :disabled="!canStyle"
          :aria-pressed="alignPressed(align.id)"
          :aria-label="t(align.labelKey)"
          @click="setAlign(align.id)"
        >
          <AlignLeft
            v-if="align.id === 'left'"
            :size="15"
            aria-hidden="true"
          />
          <AlignCenter
            v-else-if="align.id === 'center'"
            :size="15"
            aria-hidden="true"
          />
          <AlignRight
            v-else
            :size="15"
            aria-hidden="true"
          />
        </ElButton>
      </div>
    </section>
    <section class="builder-ribbon__group">
      <div class="builder-ribbon__tools">
        <ElButton
          size="small"
          class="admin-swiss-btn"
          :class="{ 'is-on': listKind === 'bullet' }"
          :disabled="!isText"
          :aria-pressed="listKind === 'bullet'"
          :aria-label="t('training.builder.textBullets')"
          @click="setList('bullet')"
        >
          <List
            :size="15"
            aria-hidden="true"
          />
        </ElButton>
        <ElButton
          size="small"
          class="admin-swiss-btn"
          :class="{ 'is-on': listKind === 'number' }"
          :disabled="!isText"
          :aria-pressed="listKind === 'number'"
          :aria-label="t('training.builder.textNumbers')"
          @click="setList('number')"
        >
          <ListOrdered
            :size="15"
            aria-hidden="true"
          />
        </ElButton>
        <div class="edit-bar__leading">
          <TrainingStoneSelect
            :model-value="leadingValue"
            :options="leadingOptions"
            :disabled="!isText"
            :aria-label="t('training.builder.textLeading')"
            @change="setLeading"
          />
        </div>
        <TrainingTextColorField
          v-if="isText"
          :label="t('training.builder.textInk')"
          :value="inkValue"
          :open="inkOpen"
          kind="ink"
          @toggle="inkOpen = !inkOpen"
          @pick="pickInk"
        />
        <button
          v-else
          type="button"
          class="edit-bar__ink"
          disabled
          :aria-label="t('training.builder.textInk')"
        >
          A
        </button>
      </div>
    </section>
  </div>
</template>

<style scoped src="@/styles/admin-swiss-controls.css"></style>
<style scoped src="./trainingBuilderRibbon.css"></style>
<style scoped>
.edit-bar__hint {
  margin: 0;
  color: #78716c;
  font-size: 12px;
}
.edit-bar__font {
  width: 7.5rem;
}
.edit-bar__size {
  width: 4.25rem;
}
.edit-bar__leading {
  width: 5rem;
}
.edit-bar__ink {
  width: 1.35rem;
  height: 1.35rem;
  border: 0;
  border-radius: 0.3rem;
  background: transparent;
  color: #a8a29e;
  font-size: 0.78rem;
  font-weight: 800;
  line-height: 1;
}
</style>
