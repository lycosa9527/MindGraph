<script setup lang="ts">
/**
 * Switches this slide between a diagram box and the live canvas.
 */
import { ElCheckbox } from 'element-plus'

import { flushTrainingBuilderDraft } from '@/composables/training/useTrainingBuilderAutosave'
import { useTrainingBuilderStore } from '@/stores/trainingBuilder'
import type { TrainingCourseStep } from '@/types/training'
import { assignTrainingStepField } from '@/utils/trainingStepPatch'

const props = defineProps<{
  step: TrainingCourseStep
}>()

const builder = useTrainingBuilderStore()

function onChange(value: boolean | string | number): void {
  assignTrainingStepField(props.step, 'full_canvas', Boolean(value))
  builder.wake()
  flushTrainingBuilderDraft()
}
</script>

<template>
  <div
    class="full-canvas"
    @click.stop
    @mousedown.stop
  >
    <ElCheckbox
      :model-value="Boolean(step.full_canvas)"
      @change="onChange"
    >
      <I18nText k="training.builder.fullCanvas" />
    </ElCheckbox>
  </div>
</template>

<style scoped>
.full-canvas {
  display: flex;
  align-items: center;
  gap: 0.4rem;
  margin: 0;
  padding: 0.15rem 0.2rem 0.45rem;
  border-bottom: 1px solid #e7e5e4;
  color: #44403c;
  font-size: 0.75rem;
  cursor: pointer;
}
</style>
