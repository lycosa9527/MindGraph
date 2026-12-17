<script setup lang="ts">
/**
 * 版式 gallery, as PowerPoint's Home > Layout: each card is a tiny page showing where
 * the title boxes and the diagram sit. The button names the slide's current layout.
 */
import { computed, ref } from 'vue'

import { ElPopover } from 'element-plus'

import { ChevronDown, LayoutTemplate } from '@lucide/vue'

import { useLanguage } from '@/composables'
import { applySlideLayout } from '@/composables/training/trainingSlideLayout'
import { TRAINING_SLIDE_LAYOUTS, slideRegionStyle } from '@/config/trainingSlideLayouts'
import type { TrainingCourseStep, TrainingSlideLayout } from '@/types/training'

const props = defineProps<{
  step: TrainingCourseStep
}>()

const emit = defineEmits<{
  applied: []
}>()

const { t } = useLanguage()
const open = ref(false)
const current = computed<TrainingSlideLayout>(() => props.step.layout || 'diagram')
const currentLabelKey = computed(
  () =>
    TRAINING_SLIDE_LAYOUTS.find((row) => row.id === current.value)?.labelKey ??
    'training.builder.layout'
)

function slotStyle(slot: { x: number; y: number; w: number; h: number }): Record<string, string> {
  return {
    left: `${slot.x - slot.w / 2}%`,
    top: `${slot.y - slot.h / 2}%`,
    width: `${slot.w}%`,
    height: `${slot.h}%`,
  }
}

function pick(id: TrainingSlideLayout): void {
  applySlideLayout(props.step, id)
  open.value = false
  emit('applied')
}
</script>

<template>
  <ElPopover
    v-model:visible="open"
    trigger="click"
    placement="bottom-start"
    :width="372"
    popper-class="training-stone-popper training-stone-popper--roomy"
  >
    <template #reference>
      <button
        type="button"
        class="layout-pick__trigger"
        :class="{ 'is-open': open }"
        :title="t('training.builder.layoutHint')"
        :aria-label="t('training.builder.layout')"
        :aria-expanded="open"
        aria-haspopup="listbox"
      >
        <LayoutTemplate
          :size="15"
          aria-hidden="true"
        />
        <I18nText :k="currentLabelKey" />
        <ChevronDown
          class="layout-pick__chevron"
          :class="{ 'is-open': open }"
          :size="12"
          aria-hidden="true"
        />
      </button>
    </template>
    <p class="layout-pick__title">
      <I18nText k="training.builder.layoutHint" />
    </p>
    <div
      class="layout-pick__grid"
      role="listbox"
      :aria-label="t('training.builder.layout')"
    >
      <button
        v-for="row in TRAINING_SLIDE_LAYOUTS"
        :key="row.id"
        type="button"
        role="option"
        class="layout-pick__card"
        :class="{ 'is-active': row.id === current }"
        :aria-selected="row.id === current"
        @click="pick(row.id)"
      >
        <span class="layout-pick__page">
          <span
            v-if="row.region"
            class="layout-pick__diagram"
            :style="slideRegionStyle(row.region)"
          >
            <span class="layout-pick__node" />
          </span>
          <span
            v-for="slot in row.slots"
            :key="slot.slot"
            class="layout-pick__slot"
            :class="`layout-pick__slot--${slot.slot}`"
            :style="slotStyle(slot)"
          />
        </span>
        <span class="layout-pick__label"><I18nText :k="row.labelKey" /></span>
      </button>
    </div>
  </ElPopover>
</template>

<style scoped>
.layout-pick__trigger {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-height: 28px;
  padding: 3px 8px;
  border: none;
  border-radius: 6px;
  background: transparent;
  color: #4b5563;
  font-size: 12px;
  font-weight: 500;
  line-height: 1;
  white-space: nowrap;
  cursor: pointer;
}
.layout-pick__trigger:hover,
.layout-pick__trigger.is-open {
  background: #e5e7eb;
  color: #1f2937;
}
.layout-pick__chevron {
  flex-shrink: 0;
  transition: transform 0.12s ease;
}
.layout-pick__chevron.is-open {
  transform: rotate(180deg);
}
:global(.dark) .layout-pick__trigger {
  color: #d1d5db;
}
:global(.dark) .layout-pick__trigger:hover,
:global(.dark) .layout-pick__trigger.is-open {
  background: #374151;
  color: #f9fafb;
}
.layout-pick__title {
  margin: 0 0 0.5rem;
  color: #78716c;
  font-size: 0.75rem;
}
.layout-pick__grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 0.55rem;
}
.layout-pick__card {
  display: flex;
  flex-direction: column;
  gap: 0.3rem;
  padding: 0.3rem;
  border: 1px solid transparent;
  border-radius: 6px;
  background: transparent;
  color: #44403c;
  font-size: 0.72rem;
  cursor: pointer;
  transition:
    background 0.12s ease,
    border-color 0.12s ease;
}
.layout-pick__card:hover {
  background: #f5f5f4;
  color: #1c1917;
}
.layout-pick__card.is-active {
  border-color: #1c1917;
  background: #f5f5f4;
  color: #1c1917;
  font-weight: 650;
}
.layout-pick__page {
  position: relative;
  display: block;
  aspect-ratio: 16 / 9;
  overflow: hidden;
  border: 1px solid #d6d3d1;
  background: #fff;
}
.layout-pick__diagram {
  position: absolute;
  display: grid;
  place-items: center;
  border-radius: 2px;
  background: #e0f2fe;
}
.layout-pick__node {
  width: 26%;
  aspect-ratio: 2 / 1;
  border-radius: 999px;
  background: #7dd3fc;
}
.layout-pick__slot {
  position: absolute;
  box-sizing: border-box;
  padding: 0 12%;
}
.layout-pick__slot::before {
  content: '';
  display: block;
  height: 38%;
  margin-top: 6%;
  border-radius: 1px;
  background: #a8a29e;
}
.layout-pick__slot--title::before {
  height: 52%;
  background: #57534e;
}
.layout-pick__slot--body::before {
  height: 6%;
  box-shadow:
    0 220% 0 #a8a29e,
    0 440% 0 #a8a29e,
    0 660% 0 #a8a29e;
}
.layout-pick__label {
  text-align: center;
}
</style>
