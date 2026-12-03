<script setup lang="ts">
import { computed, ref, watch } from 'vue'

import { Check, Lightbulb } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import SwissGlassDialog from '@/components/common/SwissGlassDialog.vue'
import { useLanguage } from '@/composables'
import { closeTrainingDragHint, trainingDragHint } from '@/composables/training/trainingDragKnock'

const emit = defineEmits<{
  save: [payload: { nodeId: string; text: string }]
}>()

const { t } = useLanguage()
const draft = ref('')

const visible = computed({
  get: () => Boolean(trainingDragHint.value),
  set: (value: boolean) => {
    if (!value) closeTrainingDragHint()
  },
})

watch(
  trainingDragHint,
  (row) => {
    draft.value = row?.text ?? ''
  },
  { immediate: true }
)

function confirm(): void {
  const row = trainingDragHint.value
  if (row?.editable) emit('save', { nodeId: row.nodeId, text: draft.value })
  closeTrainingDragHint()
}
</script>

<template>
  <SwissGlassDialog
    v-model="visible"
    :ribbon="t('training.builder.groupInteract')"
    ribbon-key="training.builder.groupInteract"
    :title="t('canvas.floatingToolbar.explain')"
    title-key="canvas.floatingToolbar.explain"
    :line1="trainingDragHint?.editable ? t('training.builder.interactHintBody') : ''"
    :line1-key="trainingDragHint?.editable ? 'training.builder.interactHintBody' : undefined"
    :icon="Lightbulb"
    width="min(420px, 92vw)"
    above-canvas-chrome
  >
    <textarea
      v-if="trainingDragHint?.editable"
      v-model="draft"
      class="drag-hint__field"
      rows="5"
      :placeholder="t('training.builder.interactHintBody')"
    />
    <p
      v-else
      class="drag-hint__text"
    >
      <template v-if="trainingDragHint?.text">{{ trainingDragHint.text }}</template
      ><I18nText
        v-else
        k="training.builder.interactHintRetry"
      />
    </p>
    <template #footer>
      <div class="swiss-glass-footer">
        <button
          type="button"
          class="mind-map-side-rail-btn mind-map-side-rail-btn--primary min-w-22"
          @click="confirm"
        >
          <Check
            :size="15"
            aria-hidden="true"
          />
          <I18nText :k="trainingDragHint?.editable ? 'common.ok' : 'common.close'" />
        </button>
      </div>
    </template>
  </SwissGlassDialog>
</template>

<style scoped>
.drag-hint__field,
.drag-hint__text {
  margin: 0;
  color: #44403c;
  font-size: 13px;
  line-height: 1.5;
}
.drag-hint__field {
  box-sizing: border-box;
  width: 100%;
  resize: vertical;
  border: 1px solid #e7e5e4;
  border-radius: 8px;
  background: #fafaf9;
  padding: 0.5rem 0.6rem;
  font: inherit;
  outline: none;
}
.drag-hint__field:focus {
  border-color: #78716c;
  background: #fff;
}
</style>
