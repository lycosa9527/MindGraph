<script setup lang="ts">
import { computed, ref, watch } from 'vue'

import { ElButton } from 'element-plus'

import { ListChecks } from '@lucide/vue'

import { useLanguage } from '@/composables'
import { syncTopicsCard } from '@/composables/training/trainingBuilderSteps'
import {
  TRAINING_TOPICS_DRAG,
  TRAINING_TOPIC_OPTION_MAX,
  diagramTopicSlots,
  draftsFromStep,
  normalizeTopicOptions,
  setTrainingTopicsDragLive,
  topicOptionDraft,
} from '@/composables/training/trainingTopicOptions'
import { useTrainingBuilderStore } from '@/stores/trainingBuilder'
import type { TrainingCourseStep, TrainingTopicOption } from '@/types/training'
import { assignTrainingStepField } from '@/utils/trainingStepPatch'

const props = defineProps<{
  step: TrainingCourseStep
}>()

const { t } = useLanguage()
const builder = useTrainingBuilderStore()
const open = ref(false)
const drafts = ref<TrainingTopicOption[]>([])
let dragged = false

const slots = computed(() => diagramTopicSlots(props.step.diagram_type))
const paired = computed(() => slots.value.length > 1)
const count = computed(() => (props.step.topic_options || []).length)
const hint = computed(() => {
  const type = (props.step.diagram_type || '').replace('mind_map', 'mindmap')
  const key = `diagramTemplates.${type}`
  const body = String(t(key))
  if (!body || body === key) {
    return String(
      paired.value ? t('training.builder.topicDualHint') : t('training.builder.topicSingleHint')
    )
  }
  return body.replace(/【([^】]+)】/g, (_match, slot: string) => {
    const labelKey = `landing.template.slot.${slot}`
    const label = String(t(labelKey))
    return label === labelKey ? slot : label
  })
})

function fieldOf(index: number): 'prompt' | 'item_a' | 'item_b' {
  if (!paired.value) return 'prompt'
  return index === 0 ? 'item_a' : 'item_b'
}

function beginEdit(): void {
  if (dragged) {
    dragged = false
    return
  }
  drafts.value = draftsFromStep(props.step)
  open.value = true
}

function onDragStart(event: DragEvent): void {
  dragged = true
  open.value = false
  setTrainingTopicsDragLive(true)
  const transfer = event.dataTransfer
  if (!transfer) return
  transfer.effectAllowed = 'copy'
  transfer.setData(TRAINING_TOPICS_DRAG, '1')
  transfer.setData('text/plain', 'topics')
}

function onDragEnd(): void {
  setTrainingTopicsDragLive(false)
  window.setTimeout(() => {
    dragged = false
  }, 50)
}

function addRow(): void {
  if (drafts.value.length >= TRAINING_TOPIC_OPTION_MAX) return
  drafts.value = [...drafts.value, topicOptionDraft(drafts.value.length, paired.value)]
}

function removeRow(index: number): void {
  drafts.value = drafts.value.filter((_, row) => row !== index)
  if (!drafts.value.length) {
    drafts.value = [topicOptionDraft(0, paired.value)]
  }
}

function apply(): void {
  assignTrainingStepField(
    props.step,
    'topic_options',
    normalizeTopicOptions(drafts.value, slots.value)
  )
  syncTopicsCard(props.step)
  builder.wake()
  open.value = false
}

watch(
  () => `${props.step.diagram_type || ''}|${slots.value.join(',')}`,
  () => {
    if (open.value) drafts.value = draftsFromStep(props.step)
  }
)
</script>

<template>
  <div
    class="topic-panel"
    @click.stop
  >
    <ElButton
      size="small"
      class="admin-swiss-btn topic-panel__btn"
      draggable="true"
      @dragstart="onDragStart"
      @dragend="onDragEnd"
      @click="beginEdit"
    >
      <ListChecks
        :size="15"
        aria-hidden="true"
      />
      <I18nText k="training.builder.topicChoices" />
      <span
        v-if="count"
        class="topic-panel__count"
        >{{ count }}</span
      >
    </ElButton>
    <div
      v-if="open"
      class="topic-panel__sheet"
    >
      <p class="topic-panel__hint">{{ hint }}</p>
      <div
        v-for="(row, index) in drafts"
        :key="row.id || index"
        class="topic-panel__row"
      >
        <input
          v-for="(slot, slotIndex) in slots"
          :key="slot"
          v-model="row[fieldOf(slotIndex)]"
          class="topic-panel__field"
          :placeholder="t(`landing.template.slot.${slot}`)"
        />
        <button
          type="button"
          class="topic-panel__remove"
          @click="removeRow(index)"
        >
          <I18nText k="training.builder.topicRemove" />
        </button>
      </div>
      <div class="topic-panel__actions">
        <ElButton
          size="small"
          class="admin-swiss-btn"
          :disabled="drafts.length >= TRAINING_TOPIC_OPTION_MAX"
          @click="addRow"
        >
          <I18nText k="training.addOption" />
        </ElButton>
        <ElButton
          size="small"
          class="admin-swiss-btn admin-swiss-btn--primary"
          @click="apply"
        >
          <I18nText k="training.builder.save" />
        </ElButton>
      </div>
    </div>
  </div>
</template>

<style scoped src="@/styles/admin-swiss-controls.css"></style>
<style scoped>
.topic-panel {
  position: relative;
  display: inline-flex;
}
.topic-panel__btn {
  cursor: grab;
  user-select: none;
}
.topic-panel__count {
  min-width: 1.1rem;
  border-radius: 999px;
  background: #1c1917;
  color: #fff;
  padding: 0 0.35rem;
  font-size: 0.68rem;
  line-height: 1.2rem;
  text-align: center;
}
.topic-panel__sheet {
  position: absolute;
  top: calc(100% + 0.35rem);
  left: 0;
  z-index: 20;
  width: min(28rem, calc(100vw - 8rem));
  border: 1px solid #e7e5e4;
  border-radius: 10px;
  background: #fff;
  padding: 0.75rem;
  box-shadow:
    0 4px 6px -1px rgb(0 0 0 / 0.07),
    0 2px 4px -2px rgb(0 0 0 / 0.05);
}
.topic-panel__hint {
  margin: 0 0 0.6rem;
  color: #78716c;
  font-size: 0.75rem;
  line-height: 1.4;
}
.topic-panel__row {
  display: flex;
  flex-wrap: wrap;
  gap: 0.4rem;
  margin-bottom: 0.45rem;
}
.topic-panel__field {
  min-width: 7rem;
  flex: 1;
  border: 1px solid #e7e5e4;
  background: #fafaf9;
  color: #1c1917;
  padding: 0.4rem 0.55rem;
  font-size: 0.8rem;
}
.topic-panel__field:focus {
  border-color: #1c1917;
  background: #fff;
  outline: none;
}
.topic-panel__remove {
  border: 0;
  background: transparent;
  color: #78716c;
  font-size: 0.72rem;
  cursor: pointer;
}
.topic-panel__actions {
  display: flex;
  justify-content: flex-end;
  gap: 0.4rem;
  margin-top: 0.35rem;
}
</style>
