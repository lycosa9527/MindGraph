<script setup lang="ts">
/**
 * Voiceover subtitle style: on/off, position, size, look, with a small page preview.
 */
import { computed } from 'vue'

import TrainingSubtitleCaption from '@/components/training/TrainingSubtitleCaption.vue'
import { useLanguage } from '@/composables'
import {
  SUBTITLE_LOOKS,
  SUBTITLE_POSITIONS,
  SUBTITLE_SIZES,
  subtitlePhraseAt,
  subtitlePhrases,
} from '@/config/trainingSubtitles'
import type { TrainingSubtitle } from '@/types/training'

const props = defineProps<{
  modelValue: TrainingSubtitle
  line: string
  /** Seconds into the preview recording, or null when it is not playing. */
  elapsed: number | null
  duration: number | null
}>()

const emit = defineEmits<{
  'update:modelValue': [value: TrainingSubtitle]
}>()

const { t } = useLanguage()

const phrases = computed(() => subtitlePhrases(props.line))
const sample = computed(() => {
  if (props.elapsed !== null && props.duration) {
    return subtitlePhraseAt(phrases.value, props.elapsed, props.duration)
  }
  return phrases.value[0] || t('training.builder.subtitleSample')
})

function patch(next: Partial<TrainingSubtitle>): void {
  emit('update:modelValue', { ...props.modelValue, ...next })
}

function onShow(event: Event): void {
  const target = event.target
  if (target instanceof HTMLInputElement) patch({ show: target.checked })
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
            @click="patch({ look: row.value })"
          >
            <I18nText :k="row.labelKey" />
          </button>
        </div>
      </div>
      <div class="subtitle-fields__preview">
        <TrainingSubtitleCaption
          :text="sample"
          :subtitle="modelValue"
        />
      </div>
    </template>
  </div>
</template>

<style scoped>
.subtitle-fields {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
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
.subtitle-fields__preview {
  position: relative;
  aspect-ratio: 16 / 9;
  overflow: hidden;
  border: 1px solid #d6d3d1;
  border-radius: 0.35rem;
  background: linear-gradient(135deg, #e0f2fe, #f5f5f4);
}
</style>
