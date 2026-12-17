<script setup lang="ts">
/**
 * The 16:9 slide from the course builder, used when previewing or playing.
 * Edit handles stay off. The page, diagram, and objects are the same ones.
 */
import { computed, ref } from 'vue'

import TrainingInteractNameBox from '@/components/training/TrainingInteractNameBox.vue'
import TrainingSlidePreview from '@/components/training/TrainingSlidePreview.vue'
import TrainingStepMarks from '@/components/training/TrainingStepMarks.vue'
import type { TrainingElementMotion } from '@/config/trainingElementAnims'
import type { TrainingCourseStep } from '@/types/training'

const props = withDefaults(
  defineProps<{
    step: TrainingCourseStep
    index: number
    motions: Record<string, TrainingElementMotion>
    canNext?: boolean
    entranceClass?: Record<string, boolean>
    entranceStyle?: Record<string, string>
  }>(),
  { canNext: true }
)

const emit = defineEmits<{
  stageClick: [event: MouseEvent]
  resize: [size: { width: number; height: number }]
  next: []
}>()

const root = ref<HTMLElement | null>(null)
defineExpose({ root })

const marks = computed(() => props.step.overlays || [])
</script>

<template>
  <div class="play-desk">
    <div
      ref="root"
      class="play-slide"
      :class="entranceClass"
      :style="entranceStyle"
      @click="emit('stageClick', $event)"
    >
      <TrainingSlidePreview
        :step="step"
        :index="index"
        interactive
        :play-audio="false"
        :can-next="canNext"
        @resize="emit('resize', $event)"
        @next="emit('next')"
      />
      <TrainingStepMarks
        :overlays="marks"
        :step="step"
        :motions="motions"
      />
      <TrainingInteractNameBox
        v-if="step.interact_diagram"
        :step="step"
        role="author"
      />
      <slot />
    </div>
  </div>
</template>

<style scoped>
.play-desk {
  display: grid;
  min-width: 0;
  min-height: 0;
  flex: 1;
  place-items: center;
  container-type: size;
  background: #e7e5e4;
}
.play-slide {
  position: relative;
  width: min(calc(100cqw - 2.5rem), calc((100cqh - 2.5rem) * 16 / 9));
  aspect-ratio: 16 / 9;
  overflow: hidden;
  border: 1px solid #d6d3d1;
  background: #fff;
  box-shadow: 0 6px 24px rgb(28 25 23 / 0.14);
}
.play-slide :deep(.slide-preview) {
  height: 100%;
  overflow: hidden;
  border: 0;
  aspect-ratio: auto;
}
.play-slide :deep(.live-frame) {
  min-height: 100%;
}
.play-slide :deep(.step-marks) {
  pointer-events: none;
}
.play-slide :deep(.diagram-box) {
  display: none;
}
.play-slide :deep(.is-selected),
.play-slide :deep(.is-picked),
.play-slide :deep(.mark-picked) {
  outline: none;
}
.play-slide :deep(.canvas-preview__zoom),
.play-slide :deep(.live-shell__side),
.play-slide :deep(.live-shell__expand),
.play-slide :deep(.slide-preview__index),
.play-slide :deep(.object-bar),
.play-slide :deep(.mark-bar),
.play-slide :deep(.mark-handle),
.play-slide :deep(.mark-close),
.play-slide :deep(.insert-shape__radius),
.play-slide :deep(.step-marks__knob),
.play-slide :deep(.step-marks__emoji-handle),
.play-slide :deep(.step-marks__role-handle) {
  display: none;
}
</style>
