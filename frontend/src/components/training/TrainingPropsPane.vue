<script setup lang="ts">
import { computed, ref, watch } from 'vue'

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
  X,
} from '@lucide/vue'

import TrainingAnimGlyph from '@/components/training/TrainingAnimGlyph.vue'
import TrainingStoneSelect from '@/components/training/TrainingStoneSelect.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { FLOATING_TOOLBAR_MORANDI_COLORS } from '@/config/floatingToolbarColors'
import { overlayAnimCaption } from '@/config/trainingElementAnims'
import {
  SHAPE_DASHES,
  SHAPE_FILL_DEFAULT,
  SHAPE_STROKE_DEFAULT,
  SHAPE_WEIGHTS,
  shapeDash,
  shapeDashLabelKey,
  shapeFill,
  shapeHasFill,
  shapeHasStroke,
  shapeStroke,
  shapeTextSize,
  shapeWeight,
} from '@/config/trainingShapes'
import {
  TRAINING_TEXT_STROKE_DEFAULT,
  TRAINING_TEXT_STROKE_NONE,
  bumpTextBubbleFont,
  setTextBubbleAlign,
  setTextBubbleFill,
  setTextBubbleInk,
  setTextBubbleShadow,
  setTextBubbleStroke,
  textBubbleFill,
  textBubbleFontSize,
  textBubbleHasFill,
  textBubbleHasStroke,
  textBubbleInk,
  textBubbleIsBold,
  textBubbleIsItalic,
  textBubbleShadowOn,
  textBubbleStroke,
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
  TrainingShapeDash,
  TrainingStepOverlay,
  TrainingTextAlign,
} from '@/types/training'

const props = defineProps<{
  step: TrainingCourseStep
  selectedId?: string | null
  embedded?: boolean
}>()

const emit = defineEmits<{
  awake: []
  close: []
}>()

const { t } = useLanguage()
const tab = ref<'shape' | 'text'>('shape')
const textAligns: TrainingTextAlign[] = ['left', 'center', 'right']

const mark = computed(() => {
  const id = props.selectedId
  if (!id) return null
  const row = (props.step.overlays || []).find((item) => item.id === id)
  if (!row) return null
  if (row.kind === 'text' || row.kind === 'shape' || row.kind === 'table' || row.kind === 'image') {
    return row
  }
  return null
})

const kind = computed(() => mark.value?.kind ?? null)
const caption = computed(() => (mark.value ? overlayAnimCaption(mark.value) : null))
const showShape = computed(() => kind.value === 'text' || kind.value === 'shape')
const showText = computed(
  () => kind.value === 'text' || (kind.value === 'shape' && mark.value?.form !== 'line')
)

watch(
  () => props.selectedId,
  () => {
    tab.value = 'shape'
  }
)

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
const weightOptions = SHAPE_WEIGHTS.map((value) => ({ value: String(value), label: `${value} px` }))
const dashOptions = computed(() =>
  SHAPE_DASHES.map((value) => ({
    value,
    label: t(shapeDashLabelKey(value)),
    labelKey: shapeDashLabelKey(value),
  }))
)

function touch(): void {
  emit('awake')
}

function onNativeColor(row: TrainingStepOverlay, event: Event, which: 'fill' | 'line'): void {
  const target = event.target
  if (!(target instanceof HTMLInputElement)) return
  if (which === 'fill') paintFill(row, target.value)
  else paintLine(row, target.value)
}

function alignOf(row: TrainingStepOverlay): TrainingTextAlign {
  if (row.align === 'left' || row.align === 'center' || row.align === 'right') return row.align
  return row.kind === 'shape' ? 'center' : 'left'
}

function alignLabel(align: TrainingTextAlign): string {
  if (align === 'center') return t('training.builder.textAlignCenter')
  if (align === 'right') return t('training.builder.textAlignRight')
  return t('training.builder.textAlignLeft')
}

function setWeight(row: TrainingStepOverlay, value: string): void {
  row.weight = Number(value)
  touch()
}

function setDash(row: TrainingStepOverlay, value: string): void {
  row.dash = value as TrainingShapeDash
  touch()
}

function toggleHeader(row: TrainingStepOverlay): void {
  row.header = !row.header
  touch()
}

function paintFill(row: TrainingStepOverlay, color: string): void {
  if (row.kind === 'text') setTextBubbleFill(row, color)
  else if (color === TRAINING_TEXT_STROKE_NONE) row.ink = TRAINING_TEXT_STROKE_NONE
  else row.ink = color
  emit('awake')
}

function paintLine(row: TrainingStepOverlay, color: string): void {
  if (row.kind === 'text') setTextBubbleStroke(row, color)
  else if (color === TRAINING_TEXT_STROKE_NONE) row.stroke = TRAINING_TEXT_STROKE_NONE
  else row.stroke = color
  emit('awake')
}

function chooseSolid(row: TrainingStepOverlay, which: 'fill' | 'line'): void {
  if (which === 'fill') {
    const empty = row.kind === 'text' ? !textBubbleHasFill(row) : !shapeHasFill(row)
    if (empty) paintFill(row, row.kind === 'text' ? '#fffef8' : SHAPE_FILL_DEFAULT)
    return
  }
  const empty = row.kind === 'text' ? !textBubbleHasStroke(row) : !shapeHasStroke(row)
  if (empty)
    paintLine(row, row.kind === 'text' ? TRAINING_TEXT_STROKE_DEFAULT : SHAPE_STROKE_DEFAULT)
}

function fillOn(row: TrainingStepOverlay): boolean {
  return row.kind === 'text' ? textBubbleHasFill(row) : shapeHasFill(row)
}

function lineOn(row: TrainingStepOverlay): boolean {
  return row.kind === 'text' ? textBubbleHasStroke(row) : shapeHasStroke(row)
}

function fillValue(row: TrainingStepOverlay): string {
  if (row.kind === 'text') return textBubbleHasFill(row) ? textBubbleFill(row) : '#fffef8'
  return shapeHasFill(row) ? shapeFill(row) : SHAPE_FILL_DEFAULT
}

function lineValue(row: TrainingStepOverlay): string {
  if (row.kind === 'text')
    return textBubbleHasStroke(row) ? textBubbleStroke(row) : TRAINING_TEXT_STROKE_DEFAULT
  return shapeHasStroke(row) ? shapeStroke(row) : SHAPE_STROKE_DEFAULT
}

function setFont(row: TrainingStepOverlay, value: string): void {
  const font = TRAINING_TEXT_FONTS.find((item) => item.id === value)?.id
  if (!font) return
  applyTextFormat(row, { font })
  emit('awake')
}

function setLeading(row: TrainingStepOverlay, value: string): void {
  const leading = Number(value)
  if (!Number.isFinite(leading)) return
  applyTextFormat(row, { leading })
  emit('awake')
}

function setAlign(row: TrainingStepOverlay, align: TrainingTextAlign): void {
  setTextBubbleAlign(row, align)
  emit('awake')
}

function setShadow(row: TrainingStepOverlay, on: boolean): void {
  setTextBubbleShadow(row, on)
  emit('awake')
}

function toggleBold(row: TrainingStepOverlay): void {
  toggleTextBubbleBold(row)
  emit('awake')
}

function toggleItalic(row: TrainingStepOverlay): void {
  toggleTextBubbleItalic(row)
  emit('awake')
}

function setList(row: TrainingStepOverlay, list: 'bullet' | 'number'): void {
  applyTextFormat(row, { list })
  emit('awake')
}

function pickInk(row: TrainingStepOverlay, color: string): void {
  setTextBubbleInk(row, color)
  emit('awake')
}

function bumpSize(row: TrainingStepOverlay, delta: number): void {
  if (row.kind === 'shape') {
    row.size = Math.min(40, Math.max(10, shapeTextSize(row) + delta))
  } else if (row.kind === 'table') {
    const size = typeof row.size === 'number' ? row.size : 14
    row.size = Math.min(32, Math.max(9, size + delta))
  } else {
    bumpTextBubbleFont(row, delta)
  }
  emit('awake')
}

function sizeOf(row: TrainingStepOverlay): number {
  if (row.kind === 'shape') return shapeTextSize(row)
  if (row.kind === 'table') return typeof row.size === 'number' ? row.size : 14
  return textBubbleFontSize(row)
}
</script>

<template>
  <div
    class="props-column"
    :class="{ 'is-embedded': embedded }"
  >
    <header
      v-if="!embedded"
      class="props-column__head"
    >
      <h2 class="props-column__title">
        <I18nText k="training.builder.propsPane" />
      </h2>
      <button
        type="button"
        class="props-column__close"
        :aria-label="t('common.close')"
        @click="emit('close')"
      >
        <X
          :size="15"
          aria-hidden="true"
        />
      </button>
    </header>
    <p
      v-if="!mark"
      class="props-column__empty"
    >
      <I18nText k="training.builder.propsEmpty" />
    </p>
    <div
      v-else
      class="props-column__body"
    >
      <div
        v-if="caption"
        class="props-column__object"
      >
        <TrainingAnimGlyph :glyph="caption.glyph" />
        <span class="props-column__object-name">
          <I18nText :k="caption.labelKey" />
        </span>
        <span
          v-if="caption.detail"
          class="props-column__object-detail"
          >{{ caption.detail }}</span
        >
      </div>
      <div
        v-if="showShape && showText"
        class="props-column__switch"
        role="tablist"
      >
        <button
          type="button"
          class="props-column__switch-btn"
          role="tab"
          :class="{ 'is-on': tab === 'shape' }"
          :aria-selected="tab === 'shape'"
          @click="tab = 'shape'"
        >
          <I18nText k="training.builder.propsShapeTab" />
        </button>
        <button
          type="button"
          class="props-column__switch-btn"
          role="tab"
          :class="{ 'is-on': tab === 'text' }"
          :aria-selected="tab === 'text'"
          @click="tab = 'text'"
        >
          <I18nText k="training.builder.propsTextTab" />
        </button>
      </div>
      <template v-if="showShape && tab === 'shape'">
        <section class="props-column__section props-column__card">
          <h3 class="props-column__heading">
            <I18nText k="training.builder.propsFillLine" />
          </h3>
          <template v-if="mark.form !== 'line'">
            <span class="props-column__label">
              <I18nText k="training.builder.propsFill" />
            </span>
            <div
              class="props-column__seg"
              role="radiogroup"
              :aria-label="t('training.builder.propsFill')"
            >
              <button
                type="button"
                class="props-column__seg-btn"
                :class="{ 'is-on': !fillOn(mark) }"
                :aria-pressed="!fillOn(mark)"
                @click="paintFill(mark, TRAINING_TEXT_STROKE_NONE)"
              >
                <I18nText k="training.builder.propsFillNone" />
              </button>
              <button
                type="button"
                class="props-column__seg-btn"
                :class="{ 'is-on': fillOn(mark) }"
                :aria-pressed="fillOn(mark)"
                @click="chooseSolid(mark, 'fill')"
              >
                <I18nText k="training.builder.propsFillSolid" />
              </button>
            </div>
            <div
              v-if="fillOn(mark)"
              class="props-column__swatches"
            >
              <button
                v-for="color in FLOATING_TOOLBAR_MORANDI_COLORS"
                :key="`fill-${color}`"
                type="button"
                class="props-column__swatch"
                :class="{ 'is-current': color === fillValue(mark) }"
                :style="{ backgroundColor: color }"
                :aria-label="color"
                @click="paintFill(mark, color)"
              />
            </div>
            <input
              v-if="fillOn(mark)"
              type="color"
              class="props-column__native"
              :value="fillValue(mark)"
              :aria-label="t('training.builder.propsFill')"
              @input="onNativeColor(mark, $event, 'fill')"
            />
          </template>
          <span class="props-column__label">
            <I18nText k="training.builder.propsLine" />
          </span>
          <div
            class="props-column__seg"
            role="radiogroup"
            :aria-label="t('training.builder.propsLine')"
          >
            <button
              type="button"
              class="props-column__seg-btn"
              :class="{ 'is-on': !lineOn(mark) }"
              :aria-pressed="!lineOn(mark)"
              @click="paintLine(mark, TRAINING_TEXT_STROKE_NONE)"
            >
              <I18nText k="training.builder.propsLineNone" />
            </button>
            <button
              type="button"
              class="props-column__seg-btn"
              :class="{ 'is-on': lineOn(mark) }"
              :aria-pressed="lineOn(mark)"
              @click="chooseSolid(mark, 'line')"
            >
              <I18nText k="training.builder.propsLineSolid" />
            </button>
          </div>
          <div
            v-if="lineOn(mark)"
            class="props-column__swatches"
          >
            <button
              v-for="color in FLOATING_TOOLBAR_MORANDI_COLORS"
              :key="`line-${color}`"
              type="button"
              class="props-column__swatch"
              :class="{ 'is-current': color === lineValue(mark) }"
              :style="{ backgroundColor: color }"
              :aria-label="color"
              @click="paintLine(mark, color)"
            />
          </div>
          <input
            v-if="lineOn(mark)"
            type="color"
            class="props-column__native"
            :value="lineValue(mark)"
            :aria-label="t('training.builder.propsLine')"
            @input="onNativeColor(mark, $event, 'line')"
          />
          <template v-if="kind === 'shape' && lineOn(mark)">
            <label class="props-column__field">
              <span class="props-column__label">
                <I18nText k="training.builder.shapeWeight" />
              </span>
              <TrainingStoneSelect
                :model-value="String(shapeWeight(mark))"
                :options="weightOptions"
                :aria-label="t('training.builder.shapeWeight')"
                @change="setWeight(mark, $event)"
              />
            </label>
            <label class="props-column__field">
              <span class="props-column__label">
                <I18nText k="training.builder.shapeDash" />
              </span>
              <TrainingStoneSelect
                :model-value="shapeDash(mark)"
                :options="dashOptions"
                :aria-label="t('training.builder.shapeDash')"
                @change="setDash(mark, $event)"
              />
            </label>
          </template>
        </section>
        <section
          v-if="kind === 'text'"
          class="props-column__section props-column__card"
        >
          <h3 class="props-column__heading">
            <I18nText k="training.builder.propsEffects" />
          </h3>
          <span class="props-column__label">
            <I18nText k="training.builder.propsShadow" />
          </span>
          <div
            class="props-column__seg"
            role="radiogroup"
            :aria-label="t('training.builder.propsShadow')"
          >
            <button
              type="button"
              class="props-column__seg-btn"
              :class="{ 'is-on': !textBubbleShadowOn(mark) }"
              :aria-pressed="!textBubbleShadowOn(mark)"
              @click="setShadow(mark, false)"
            >
              <I18nText k="training.builder.propsShadowNone" />
            </button>
            <button
              type="button"
              class="props-column__seg-btn"
              :class="{ 'is-on': textBubbleShadowOn(mark) }"
              :aria-pressed="textBubbleShadowOn(mark)"
              @click="setShadow(mark, true)"
            >
              <I18nText k="training.builder.propsShadowDrop" />
            </button>
          </div>
        </section>
      </template>

      <section
        v-else-if="showText"
        class="props-column__section props-column__card"
      >
        <h3 class="props-column__heading">
          <I18nText k="training.builder.propsTextTab" />
        </h3>
        <label class="props-column__field">
          <span class="props-column__label">
            <I18nText k="training.builder.textFont" />
          </span>
          <TrainingStoneSelect
            :model-value="textFont(mark)"
            :options="fontOptions"
            :aria-label="t('training.builder.textFont')"
            @change="setFont(mark, $event)"
          />
        </label>
        <div class="props-column__field">
          <span class="props-column__label">
            <I18nText k="training.builder.textLarger" />
          </span>
          <span class="props-column__row">
            <button
              type="button"
              class="props-column__btn"
              :aria-label="t('training.builder.textSmaller')"
              @click="bumpSize(mark, kind === 'text' ? -2 : -1)"
            >
              <Minus
                :size="14"
                aria-hidden="true"
              />
            </button>
            <span class="props-column__size">{{ sizeOf(mark) }}</span>
            <button
              type="button"
              class="props-column__btn"
              :aria-label="t('training.builder.textLarger')"
              @click="bumpSize(mark, kind === 'text' ? 2 : 1)"
            >
              <Plus
                :size="14"
                aria-hidden="true"
              />
            </button>
          </span>
        </div>
        <div class="props-column__row">
          <button
            type="button"
            class="props-column__btn"
            :class="{ 'is-on': textBubbleIsBold(mark) }"
            :aria-pressed="textBubbleIsBold(mark)"
            :aria-label="t('training.builder.textBold')"
            @click="toggleBold(mark)"
          >
            <Bold
              :size="14"
              aria-hidden="true"
            />
          </button>
          <button
            type="button"
            class="props-column__btn"
            :class="{ 'is-on': textBubbleIsItalic(mark) }"
            :aria-pressed="textBubbleIsItalic(mark)"
            :aria-label="t('training.builder.textItalic')"
            @click="toggleItalic(mark)"
          >
            <Italic
              :size="14"
              aria-hidden="true"
            />
          </button>
          <button
            v-for="align in textAligns"
            :key="align"
            type="button"
            class="props-column__btn"
            :class="{ 'is-on': alignOf(mark) === align }"
            :aria-label="alignLabel(align)"
            @click="setAlign(mark, align)"
          >
            <AlignLeft
              v-if="align === 'left'"
              :size="14"
              aria-hidden="true"
            />
            <AlignCenter
              v-else-if="align === 'center'"
              :size="14"
              aria-hidden="true"
            />
            <AlignRight
              v-else
              :size="14"
              aria-hidden="true"
            />
          </button>
          <template v-if="kind === 'text'">
            <button
              type="button"
              class="props-column__btn"
              :class="{ 'is-on': textList(mark) === 'bullet' }"
              :aria-label="t('training.builder.textBullets')"
              @click="setList(mark, 'bullet')"
            >
              <List
                :size="14"
                aria-hidden="true"
              />
            </button>
            <button
              type="button"
              class="props-column__btn"
              :class="{ 'is-on': textList(mark) === 'number' }"
              :aria-label="t('training.builder.textNumbers')"
              @click="setList(mark, 'number')"
            >
              <ListOrdered
                :size="14"
                aria-hidden="true"
              />
            </button>
          </template>
        </div>
        <label
          v-if="kind === 'text'"
          class="props-column__field"
        >
          <span class="props-column__label">
            <I18nText k="training.builder.textLeading" />
          </span>
          <TrainingStoneSelect
            :model-value="String(textLeading(mark))"
            :options="leadingOptions"
            :aria-label="t('training.builder.textLeading')"
            @change="setLeading(mark, $event)"
          />
        </label>
        <span class="props-column__label">
          <I18nText k="training.builder.textInk" />
        </span>
        <div class="props-column__swatches">
          <button
            v-for="color in FLOATING_TOOLBAR_MORANDI_COLORS"
            :key="`ink-${color}`"
            type="button"
            class="props-column__swatch"
            :class="{ 'is-current': color === textBubbleInk(mark) }"
            :style="{ backgroundColor: color }"
            :aria-label="color"
            @click="pickInk(mark, color)"
          />
        </div>
      </section>

      <section
        v-else-if="kind === 'table'"
        class="props-column__section props-column__card"
      >
        <h3 class="props-column__heading">
          <I18nText k="training.builder.tableHeader" />
        </h3>
        <label class="props-column__choice">
          <input
            type="checkbox"
            :checked="mark.header === true"
            @change="toggleHeader(mark)"
          />
          <I18nText k="training.builder.tableHeader" />
        </label>
        <div class="props-column__field">
          <span class="props-column__label">
            <I18nText k="training.builder.textLarger" />
          </span>
          <span class="props-column__row">
            <button
              type="button"
              class="props-column__btn"
              :aria-label="t('training.builder.textSmaller')"
              @click="bumpSize(mark, -1)"
            >
              <Minus
                :size="14"
                aria-hidden="true"
              />
            </button>
            <span class="props-column__size">{{ sizeOf(mark) }}</span>
            <button
              type="button"
              class="props-column__btn"
              :aria-label="t('training.builder.textLarger')"
              @click="bumpSize(mark, 1)"
            >
              <Plus
                :size="14"
                aria-hidden="true"
              />
            </button>
          </span>
        </div>
      </section>

      <p
        v-else-if="kind === 'image'"
        class="props-column__hint"
      >
        <I18nText k="training.builder.propsImageHint" />
      </p>
    </div>
  </div>
</template>

<style scoped src="./trainingPropsPane.css"></style>
