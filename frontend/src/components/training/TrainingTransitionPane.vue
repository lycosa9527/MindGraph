<script setup lang="ts">
import { computed, onMounted, onUnmounted, shallowRef } from 'vue'

import { ElButton } from 'element-plus'

import { ChevronDown } from '@lucide/vue'

import { useLanguage } from '@/composables/core/useLanguage'
import {
  TRAINING_TRANSITION_DIRECTIONS,
  TRAINING_TRANSITION_DURATION_DEFAULT,
  TRAINING_TRANSITION_EFFECTS,
  transitionDirectionLabelKey,
  transitionLabelKey,
  transitionUsesDirection,
} from '@/config/trainingTransitions'
import type {
  TrainingCourseStep,
  TrainingSlideTransition,
  TrainingTransitionDirection,
  TrainingTransitionEffect,
} from '@/types/training'

const props = defineProps<{
  step: TrainingCourseStep
}>()

const emit = defineEmits<{
  change: [value: TrainingSlideTransition | null]
  preview: []
  applyAll: []
}>()

const { t } = useLanguage()
const open = shallowRef(false)
const effect = computed(() => props.step.transition?.effect || 'none')
const direction = computed(() => props.step.transition?.direction || 'left')
const duration = computed(
  () => props.step.transition?.duration ?? TRAINING_TRANSITION_DURATION_DEFAULT
)
const seconds = computed(() => (duration.value / 1000).toFixed(2))
const directed = computed(() => transitionUsesDirection(effect.value))

function draft(
  nextEffect: TrainingTransitionEffect,
  nextDirection: TrainingTransitionDirection,
  nextDuration: number
): void {
  if (nextEffect === 'none') {
    emit('change', null)
    return
  }
  emit('change', {
    effect: nextEffect,
    direction: nextDirection,
    duration: nextDuration,
  })
}

function pick(next: TrainingTransitionEffect): void {
  open.value = false
  draft(next, direction.value, duration.value)
}

function pickDirection(next: TrainingTransitionDirection): void {
  if (effect.value === 'none') return
  draft(effect.value, next, duration.value)
}

function onDuration(event: Event): void {
  const target = event.target
  if (!(target instanceof HTMLInputElement) || effect.value === 'none') return
  draft(effect.value, direction.value, Number(target.value))
}

function onDoc(event: PointerEvent): void {
  const target = event.target
  if (!(target instanceof Element) || target.closest('.transition-pane__menu')) return
  open.value = false
}

onMounted(() => {
  document.addEventListener('pointerdown', onDoc)
})

onUnmounted(() => {
  document.removeEventListener('pointerdown', onDoc)
})
</script>

<template>
  <div class="builder-ribbon__pane">
    <section class="builder-ribbon__group">
      <div class="builder-ribbon__tools">
        <div
          class="builder-toolbar__menu transition-pane__menu"
          @click.stop
        >
          <ElButton
            size="small"
            class="admin-swiss-btn"
            :class="{ 'is-on': open }"
            :aria-expanded="open"
            :aria-label="t('training.builder.ribbonTransition')"
            @click="open = !open"
          >
            <span
              class="transition-pane__mark"
              :class="`is-${effect}`"
              aria-hidden="true"
            />
            <I18nText
              primary-only
              :k="transitionLabelKey(effect)"
            />
            <ChevronDown
              class="builder-ribbon__icon"
              aria-hidden="true"
            />
          </ElButton>
          <div
            v-if="open"
            class="builder-toolbar__sheet transition-pane__sheet"
            role="listbox"
            :aria-label="t('training.builder.ribbonTransition')"
          >
            <button
              v-for="item in TRAINING_TRANSITION_EFFECTS"
              :key="item"
              type="button"
              class="transition-pane__effect"
              :class="{ 'is-on': effect === item }"
              :aria-selected="effect === item"
              @click="pick(item)"
            >
              <span
                class="transition-pane__swatch"
                :class="`is-${item}`"
                aria-hidden="true"
              />
              <I18nText
                class="transition-pane__name"
                primary-only
                align="center"
                :k="transitionLabelKey(item)"
              />
            </button>
          </div>
        </div>
      </div>
    </section>
    <section
      v-if="directed"
      class="builder-ribbon__group"
    >
      <div
        class="builder-ribbon__tools"
        role="group"
        :aria-label="t('training.builder.transitionFrom')"
      >
        <ElButton
          v-for="item in TRAINING_TRANSITION_DIRECTIONS"
          :key="item"
          size="small"
          class="admin-swiss-btn"
          :class="{ 'is-on': direction === item }"
          @click="pickDirection(item)"
        >
          <I18nText
            primary-only
            :k="transitionDirectionLabelKey(item)"
          />
        </ElButton>
      </div>
    </section>
    <section class="builder-ribbon__group">
      <div class="builder-ribbon__tools">
        <label class="builder-ribbon__field transition-pane__speed">
          <span>
            <I18nText
              primary-only
              k="training.builder.transitionSpeed"
            />
            {{ seconds }}s
          </span>
          <input
            type="range"
            min="200"
            max="2000"
            step="50"
            :value="duration"
            :disabled="effect === 'none'"
            :aria-label="t('training.builder.transitionSpeed')"
            @input="onDuration"
          />
        </label>
        <ElButton
          size="small"
          class="admin-swiss-btn"
          :disabled="effect === 'none'"
          @click="emit('preview')"
        >
          <I18nText
            primary-only
            k="training.builder.transitionPreview"
          />
        </ElButton>
        <ElButton
          size="small"
          class="admin-swiss-btn"
          @click="emit('applyAll')"
        >
          <I18nText
            primary-only
            k="training.builder.transitionApplyAll"
          />
        </ElButton>
      </div>
    </section>
  </div>
</template>

<style scoped src="./trainingBuilderRibbon.css"></style>

<style scoped>
.transition-pane__sheet {
  display: grid;
  grid-template-columns: repeat(7, 4.5rem);
  gap: 2px;
  width: max-content;
  padding: 6px;
}
.transition-pane__effect {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  padding: 6px 2px 5px;
  color: #4b5563;
  font-size: 12px;
  font-weight: 500;
  line-height: 1;
  cursor: pointer;
}
.transition-pane__effect:hover {
  background: #e5e7eb;
  color: #1f2937;
}
.transition-pane__effect.is-on {
  background: #eff6ff;
  color: #2563eb;
}
.transition-pane__mark,
.transition-pane__swatch {
  display: block;
  box-sizing: border-box;
  border: 1px solid #bfdbfe;
  border-radius: 2px;
  background: #eff6ff;
}
.transition-pane__mark {
  width: 15px;
  height: 11px;
  flex-shrink: 0;
}
.transition-pane__swatch {
  width: 2rem;
  height: 1.35rem;
}
.transition-pane__swatch.is-none,
.transition-pane__mark.is-none {
  border-color: #d1d5db;
  background: #f3f4f6;
}
.transition-pane__swatch.is-smooth,
.transition-pane__mark.is-smooth,
.transition-pane__swatch.is-fade,
.transition-pane__mark.is-fade,
.transition-pane__swatch.is-dissolve,
.transition-pane__mark.is-dissolve {
  background: linear-gradient(90deg, #bfdbfe, #fff);
}
.transition-pane__swatch.is-cut,
.transition-pane__mark.is-cut {
  background: #fff;
  box-shadow: inset 0 0 0 2px #93c5fd;
}
.transition-pane__swatch.is-wipe,
.transition-pane__mark.is-wipe,
.transition-pane__swatch.is-uncover,
.transition-pane__mark.is-uncover {
  background: linear-gradient(90deg, #60a5fa 0 55%, #fff 55%);
}
.transition-pane__swatch.is-shape,
.transition-pane__mark.is-shape,
.transition-pane__swatch.is-wheel,
.transition-pane__mark.is-wheel {
  background: radial-gradient(circle at 50% 50%, #60a5fa 0 46%, #fff 47%);
}
.transition-pane__swatch.is-news,
.transition-pane__mark.is-news {
  background: linear-gradient(135deg, #60a5fa, #fff 72%);
}
.transition-pane__swatch.is-blinds,
.transition-pane__mark.is-blinds {
  background: repeating-linear-gradient(#93c5fd 0 3px, #fff 3px 6px);
}
.transition-pane__swatch.is-comb,
.transition-pane__mark.is-comb {
  background: repeating-linear-gradient(90deg, #93c5fd 0 3px, #fff 3px 6px);
}
.transition-pane__swatch.is-split,
.transition-pane__mark.is-split {
  background: linear-gradient(90deg, #fff 0 22%, #60a5fa 22% 78%, #fff 78%);
}
.transition-pane__name {
  max-width: 100%;
  overflow: hidden;
  font-size: 12px;
  font-weight: 500;
  line-height: 1;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.transition-pane__speed {
  font-size: 12px;
  font-weight: 500;
  line-height: 1;
}
.transition-pane__speed input {
  width: 7rem;
  accent-color: #2563eb;
}
.transition-pane__speed input:disabled {
  opacity: 0.45;
}
</style>
