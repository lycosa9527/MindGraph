<script setup lang="ts">
/**
 * Voiceover subtitle style: on/off, position, size, look, and ink.
 * The page preview lives beside these controls in the voiceover dialog.
 */
import { useLanguage } from '@/composables'
import {
  SUBTITLE_LOOKS,
  SUBTITLE_LOOK_COLOR,
  SUBTITLE_POSITIONS,
  SUBTITLE_SIZES,
  subtitleInk,
} from '@/config/trainingSubtitles'
import type { TrainingSubtitle, TrainingSubtitleLook } from '@/types/training'

const props = defineProps<{
  modelValue: TrainingSubtitle
}>()

const emit = defineEmits<{
  'update:modelValue': [value: TrainingSubtitle]
}>()

const { t } = useLanguage()

function patch(next: Partial<TrainingSubtitle>): void {
  emit('update:modelValue', { ...props.modelValue, ...next })
}

function onShow(event: Event): void {
  const target = event.target
  if (target instanceof HTMLInputElement) patch({ show: target.checked })
}

function onLook(look: TrainingSubtitleLook): void {
  const current = subtitleInk(props.modelValue).toLowerCase()
  const previous = SUBTITLE_LOOK_COLOR[props.modelValue.look]
  const color = current === previous ? SUBTITLE_LOOK_COLOR[look] : current
  patch({ look, color })
}

function onColor(event: Event): void {
  const target = event.target
  if (!(target instanceof HTMLInputElement)) return
  patch({ color: target.value })
}
</script>

<template>
  <div class="subtitle-fields">
    <label class="subtitle-fields__toggle">
      <input
        type="checkbox"
        :checked="modelValue.show"
        @change="onShow"
      />
      <I18nText k="training.builder.subtitleShow" />
    </label>
    <template v-if="modelValue.show">
      <div class="subtitle-fields__row">
        <span class="subtitle-fields__label"
          ><I18nText k="training.builder.subtitlePosition"
        /></span>
        <div
          class="subtitle-fields__seg"
          role="radiogroup"
          :aria-label="t('training.builder.subtitlePosition')"
        >
          <button
            v-for="row in SUBTITLE_POSITIONS"
            :key="row.value"
            type="button"
            role="radio"
            :aria-checked="modelValue.position === row.value"
            :class="{ 'is-on': modelValue.position === row.value }"
            @click="patch({ position: row.value })"
          >
            <I18nText :k="row.labelKey" />
          </button>
        </div>
      </div>
      <div class="subtitle-fields__row">
        <span class="subtitle-fields__label"><I18nText k="training.builder.subtitleSize" /></span>
        <div
          class="subtitle-fields__seg"
          role="radiogroup"
          :aria-label="t('training.builder.subtitleSize')"
        >
          <button
            v-for="row in SUBTITLE_SIZES"
            :key="row.value"
            type="button"
            role="radio"
            :aria-checked="modelValue.size === row.value"
            :class="{ 'is-on': modelValue.size === row.value }"
            @click="patch({ size: row.value })"
          >
            <I18nText :k="row.labelKey" />
          </button>
        </div>
      </div>
      <div class="subtitle-fields__row">
        <span class="subtitle-fields__label"><I18nText k="training.builder.subtitleLook" /></span>
        <div
          class="subtitle-fields__seg"
          role="radiogroup"
          :aria-label="t('training.builder.subtitleLook')"
        >
          <button
            v-for="row in SUBTITLE_LOOKS"
            :key="row.value"
            type="button"
            role="radio"
            :aria-checked="modelValue.look === row.value"
            :class="{ 'is-on': modelValue.look === row.value }"
            @click="onLook(row.value)"
          >
            <I18nText :k="row.labelKey" />
          </button>
        </div>
      </div>
      <div class="subtitle-fields__row">
        <span class="subtitle-fields__label"><I18nText k="training.builder.subtitleColor" /></span>
        <input
          class="subtitle-fields__color"
          type="color"
          :value="subtitleInk(modelValue)"
          :aria-label="t('training.builder.subtitleColor')"
          @input="onColor"
        />
      </div>
    </template>
  </div>
</template>

<style scoped>
.subtitle-fields {
  display: flex;
  flex-direction: column;
  gap: 0.55rem;
}
.subtitle-fields__toggle {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  color: #1c1917;
  font-size: 0.8rem;
  font-weight: 600;
  cursor: pointer;
}
.subtitle-fields__toggle input {
  accent-color: #1c1917;
}
.subtitle-fields__row {
  display: flex;
  align-items: center;
  gap: 0.6rem;
}
.subtitle-fields__label {
  min-width: 3.5rem;
  color: #78716c;
  font-size: 0.75rem;
}
.subtitle-fields__seg {
  display: inline-flex;
  overflow: hidden;
  border: 1px solid #d6d3d1;
  border-radius: 0.4rem;
}
.subtitle-fields__seg button {
  padding: 0.2rem 0.65rem;
  border: 0;
  border-left: 1px solid #e7e5e4;
  background: #fff;
  color: #44403c;
  font-size: 0.75rem;
  cursor: pointer;
}
.subtitle-fields__seg button:first-child {
  border-left: 0;
}
.subtitle-fields__seg button.is-on {
  background: #1c1917;
  color: #fff;
}
.subtitle-fields__color {
  width: 1.85rem;
  height: 1.85rem;
  padding: 0.12rem;
  border: 1px solid #d6d3d1;
  border-radius: 6px;
  background: #fff;
  cursor: pointer;
}
</style>
