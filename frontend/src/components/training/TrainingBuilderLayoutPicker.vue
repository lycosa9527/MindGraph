<script setup lang="ts">
/**
 * 版式 gallery: each card is a tiny page showing where the title boxes and the diagram sit.
 */
import { computed, ref } from 'vue'

import { ElButton, ElPopover } from 'element-plus'

import { LayoutTemplate } from '@lucide/vue'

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
      <ElButton
        size="small"
        class="admin-swiss-btn"
        :aria-label="t('training.builder.layout')"
        :aria-expanded="open"
      >
        <LayoutTemplate
          :size="15"
          aria-hidden="true"
        />
        <I18nText k="training.builder.layout" />
      </ElButton>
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

<style scoped src="@/styles/admin-swiss-controls.css"></style>
<style scoped>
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
