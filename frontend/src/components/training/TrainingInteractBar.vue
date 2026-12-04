<script setup lang="ts">
import { computed } from 'vue'

import { ElButton } from 'element-plus'

import { GripHorizontal, Waypoints } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import TrainingBuilderPickButton from '@/components/training/TrainingBuilderPickButton.vue'
import { VALID_DIAGRAM_TYPES } from '@/composables/canvasPage/diagramTypeMaps'
import { useLanguage } from '@/composables/core/useLanguage'
import {
  dragPracticeSetupOpen,
  isDragPracticeSplitOpen,
  openDragPractice,
} from '@/composables/mindMap/useDragPractice'
import { builderDiagramNodes } from '@/composables/training/builderDiagramBridge'
import type { TrainingCourseStep } from '@/types/training'
import { assignTrainingStepField } from '@/utils/trainingStepPatch'

const props = defineProps<{
  step: TrainingCourseStep
}>()

const emit = defineEmits<{
  awake: []
}>()

const { t } = useLanguage()
const diagramChoices = VALID_DIAGRAM_TYPES.filter((type) => type !== 'mind_map')
const diagramOptions = computed(() => [
  { value: 'off', label: String(t('training.builder.interactDiagramNone')) },
  ...diagramChoices.map((type) => ({
    value: type,
    label: String(t(`sidebar.diagramType.${type}`)),
  })),
])
const diagramValue = computed(() => props.step.interact_diagram || '')

const isCanvas = computed(() => props.step.page_key === 'canvas' || props.step.type === 'canvas')
const hasNodes = computed(() => builderDiagramNodes.value.length > 0)
const active = computed(() => dragPracticeSetupOpen.value || isDragPracticeSplitOpen())

function open(): void {
  if (!isCanvas.value || !hasNodes.value) return
  openDragPractice()
}

function onDiagram(value: string): void {
  assignTrainingStepField(props.step, 'interact_diagram', value && value !== 'off' ? value : null)
  emit('awake')
}
</script>

<template>
  <ElButton
    size="small"
    class="admin-swiss-btn"
    :class="{ 'is-on': active }"
    :disabled="!isCanvas || !hasNodes"
    @click="open"
  >
    <GripHorizontal
      class="builder-ribbon__icon"
      aria-hidden="true"
    />
    <I18nText k="canvas.dragPractice.toolbar" />
  </ElButton>
  <span
    v-if="!isCanvas"
    class="interact-bar__caption"
  >
    <I18nText k="training.builder.interactCanvasOnly" />
  </span>
  <TrainingBuilderPickButton
    :model-value="diagramValue"
    :options="diagramOptions"
    :caption="String(t('training.builder.interactDiagram'))"
    @change="onDiagram"
  >
    <template #icon>
      <Waypoints
        class="builder-ribbon__icon"
        aria-hidden="true"
      />
    </template>
  </TrainingBuilderPickButton>
</template>

<style scoped src="./trainingBuilderRibbon.css"></style>
<style scoped>
.interact-bar__caption {
  max-width: 16rem;
  overflow: hidden;
  color: #4b5563;
  font-size: 12px;
  font-weight: 500;
}
</style>
