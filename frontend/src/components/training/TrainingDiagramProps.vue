<script setup lang="ts">
/**
 * Size and position of the selected diagram frame.
 */
import { computed } from 'vue'

import { eventBus } from '@/composables/core/useEventBus'
import { useLanguage } from '@/composables/core/useLanguage'
import { clampDiagramBox, diagramBox } from '@/config/trainingSlideLayouts'
import type { TrainingBox, TrainingCourseStep } from '@/types/training'
import { assignTrainingStepField } from '@/utils/trainingStepPatch'

const props = defineProps<{
  step: TrainingCourseStep
}>()

const emit = defineEmits<{
  awake: []
}>()

const { t } = useLanguage()
const box = computed(() => diagramBox(props.step))

const fields = [
  { key: 'x', group: 'place' },
  { key: 'y', group: 'place' },
  { key: 'w', group: 'size' },
  { key: 'h', group: 'size' },
] as const

function onField(key: keyof TrainingBox, event: Event): void {
  const target = event.target
  if (!(target instanceof HTMLInputElement)) return
  commit(key, target.value)
}

function commit(key: keyof TrainingBox, raw: string): void {
  const value = Number(raw)
  if (!Number.isFinite(value)) return
  const next = clampDiagramBox({ ...diagramBox(props.step), [key]: value })
  assignTrainingStepField(props.step, 'diagram_box', next)
  emit('awake')
}

function fit(): void {
  eventBus.emit('training:diagram_frame_command', { command: 'fit' })
}
</script>

<template>
  <div class="diagram-props">
    <p class="diagram-props__name">
      <I18nText k="training.builder.diagramBox" />
    </p>
    <section class="diagram-props__card">
      <h3 class="diagram-props__heading">
        <I18nText k="training.builder.diagramPropsPlace" />
      </h3>
      <div class="diagram-props__grid">
        <label
          v-for="field in fields.filter((row) => row.group === 'place')"
          :key="field.key"
          class="diagram-props__field"
        >
          <span>{{ field.key.toUpperCase() }}</span>
          <input
            type="number"
            :value="box[field.key]"
            :aria-label="`${t('training.builder.diagramPropsPlace')} ${field.key.toUpperCase()}`"
            @change="onField(field.key, $event)"
          />
        </label>
      </div>
    </section>
    <section class="diagram-props__card">
      <h3 class="diagram-props__heading">
        <I18nText k="training.builder.diagramPropsSize" />
      </h3>
      <div class="diagram-props__grid">
        <label
          v-for="field in fields.filter((row) => row.group === 'size')"
          :key="field.key"
          class="diagram-props__field"
        >
          <span>{{ field.key.toUpperCase() }}</span>
          <input
            type="number"
            :value="box[field.key]"
            :aria-label="`${t('training.builder.diagramPropsSize')} ${field.key.toUpperCase()}`"
            @change="onField(field.key, $event)"
          />
        </label>
      </div>
      <button
        type="button"
        class="diagram-props__fit"
        @click="fit"
      >
        <I18nText k="training.builder.fitSlide" />
      </button>
    </section>
  </div>
</template>

<style scoped>
.diagram-props {
  display: flex;
  flex-direction: column;
  gap: 0.85rem;
  padding: 0.75rem 0.85rem 1rem;
}
.diagram-props__name {
  margin: 0;
  font-size: 13px;
  font-weight: 600;
}
.diagram-props__card {
  display: flex;
  flex-direction: column;
  gap: 0.45rem;
  border: 1px solid #f5f5f4;
  border-radius: 10px;
  background: #fafaf9;
  padding: 0.65rem 0.7rem;
}
.diagram-props__heading {
  margin: 0;
  font-size: 12px;
  font-weight: 600;
}
.diagram-props__grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 0.4rem;
}
.diagram-props__field {
  display: flex;
  align-items: center;
  gap: 0.35rem;
  color: #57534e;
  font-size: 12px;
  font-weight: 600;
}
.diagram-props__field input {
  width: 100%;
  min-width: 0;
  border: 1px solid #e7e5e4;
  border-radius: 6px;
  background: #fff;
  padding: 0.28rem 0.4rem;
  color: #1c1917;
  font: inherit;
}
.diagram-props__fit {
  border: 0;
  border-radius: 6px;
  background: #fff;
  padding: 0.35rem 0.5rem;
  color: #1c1917;
  font-size: 12px;
  font-weight: 600;
  text-align: left;
  cursor: pointer;
}
.diagram-props__fit:hover {
  background: #f5f5f4;
}
</style>
