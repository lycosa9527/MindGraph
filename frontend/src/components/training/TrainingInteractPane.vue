<script setup lang="ts">
/**
 * Interaction column. Authoring holds the drag-exercise setup and chips.
 * Preview and course playback hold the word list and the hint for a miss.
 */
import { computed } from 'vue'

import DragPracticePanel from '@/components/canvas/DragPracticePanel.vue'
import DragPracticeSetupChoices from '@/components/canvas/DragPracticeSetupChoices.vue'
import TrainingDragChipTray from '@/components/training/TrainingDragChipTray.vue'
import {
  dragPracticeSetupOpen,
  isDragPracticeSplitOpen,
} from '@/composables/mindMap/useDragPractice'
import { closeTrainingDragHint, trainingDragHint } from '@/composables/training/trainingDragKnock'
import type { TrainingCourseStep } from '@/types/training'

const props = defineProps<{
  mode: 'author' | 'play'
  step?: TrainingCourseStep | null
}>()

const hint = computed(() => (props.mode === 'play' ? trainingDragHint.value : null))
</script>

<template>
  <div class="interact-pane">
    <template v-if="mode === 'author'">
      <DragPracticeSetupChoices v-if="dragPracticeSetupOpen" />
      <DragPracticePanel v-else-if="isDragPracticeSplitOpen()" />
      <p
        v-else
        class="interact-pane__empty"
      >
        <I18nText k="training.builder.interactDragHint" />
      </p>
    </template>
    <template v-else>
      <TrainingDragChipTray
        v-if="step"
        :step="step"
      />
      <section
        v-if="hint"
        class="interact-pane__hint"
      >
        <p class="interact-pane__hint-title">
          <I18nText k="canvas.floatingToolbar.explain" />
        </p>
        <p
          v-if="hint.text"
          class="interact-pane__hint-body"
        >
          {{ hint.text }}
        </p>
        <p
          v-else
          class="interact-pane__hint-body"
        >
          <I18nText k="training.builder.interactHintRetry" />
        </p>
        <button
          type="button"
          class="interact-pane__hint-close"
          @click="closeTrainingDragHint()"
        >
          <I18nText k="common.close" />
        </button>
      </section>
    </template>
  </div>
</template>

<style scoped>
.interact-pane {
  display: flex;
  min-height: 0;
  flex: 1;
  flex-direction: column;
  overflow: auto;
}
.interact-pane :deep(.drag-practice-pane) {
  flex: 1;
  border-left: 0;
}
.interact-pane :deep(.drag-play) {
  width: 100%;
  flex: 1;
  border: 0;
  border-radius: 0;
  background: transparent;
}
.interact-pane__empty {
  margin: 0;
  padding: 1rem 0.9rem;
  color: #78716c;
  font-size: 13px;
  line-height: 1.5;
}
.interact-pane__hint {
  display: flex;
  flex-direction: column;
  gap: 0.4rem;
  margin-top: auto;
  border-top: 1px solid #e7e5e4;
  padding: 0.75rem 0.9rem 0.9rem;
}
.interact-pane__hint-title {
  margin: 0;
  color: #1c1917;
  font-size: 12px;
  font-weight: 700;
}
.interact-pane__hint-body {
  margin: 0;
  color: #44403c;
  font-size: 13px;
  line-height: 1.5;
}
.interact-pane__hint-close {
  align-self: flex-start;
  border: 1px solid #e7e5e4;
  border-radius: 999px;
  background: #fff;
  padding: 0.2rem 0.7rem;
  color: #1c1917;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
}
</style>
