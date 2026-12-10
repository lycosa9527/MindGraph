<script setup lang="ts">
/**
 * Two diagrams and the vote box, filling the slide.
 */
import { computed } from 'vue'

import TrainingCanvasPreview from '@/components/training/TrainingCanvasPreview.vue'
import TrainingVoteBox from '@/components/training/TrainingVoteBox.vue'
import {
  VOTE_LEFT_BOX,
  VOTE_RIGHT_BOX,
  type VoteSideName,
  readVote,
  voteEditSide,
} from '@/composables/training/trainingVote'
import { boxStyle } from '@/config/trainingSlideLayouts'
import type { TrainingBox, TrainingCourseStep } from '@/types/training'

const props = defineProps<{
  step: TrainingCourseStep
  interactive: boolean
}>()

const vote = computed(() => readVote(props.step))
const sides: { name: VoteSideName; box: TrainingBox }[] = [
  { name: 'left', box: VOTE_LEFT_BOX },
  { name: 'right', box: VOTE_RIGHT_BOX },
]

function pick(side: VoteSideName): void {
  if (!props.interactive) return
  voteEditSide.value = side
}
</script>

<template>
  <div
    v-if="vote"
    class="vote-layout"
  >
    <div
      v-for="side in sides"
      :key="side.name"
      class="vote-side"
      :class="{ 'is-editing': interactive && voteEditSide === side.name }"
      :style="boxStyle(side.box)"
    >
      <TrainingCanvasPreview
        :diagram-type="vote[side.name].diagram_type"
        :step="step"
        :vote-side="side.name"
        :interactive="interactive && voteEditSide === side.name"
        :publish-bridge="interactive && voteEditSide === side.name"
      />
      <button
        v-if="interactive && voteEditSide !== side.name"
        type="button"
        class="vote-side__pick"
        @click="pick(side.name)"
      >
        <span class="vote-side__hint">
          <I18nText k="training.builder.interactDiagramEdit" />
        </span>
      </button>
    </div>
    <TrainingVoteBox :step="step" />
  </div>
</template>

<style scoped>
.vote-layout {
  position: absolute;
  inset: 0;
  pointer-events: none;
}
.vote-side {
  position: absolute;
  overflow: hidden;
  border-radius: 12px;
  background: #fff;
  pointer-events: auto;
}
.vote-side.is-editing {
  outline: 2px solid #1c1917;
  outline-offset: -2px;
}
.vote-side__pick {
  position: absolute;
  inset: 0;
  z-index: 4;
  display: flex;
  align-items: flex-end;
  justify-content: center;
  border: 0;
  background: transparent;
  padding: 0 0 0.6rem;
  cursor: pointer;
}
.vote-side__hint {
  border-radius: 999px;
  background: rgb(28 25 23 / 0.82);
  padding: 0.2rem 0.7rem;
  color: #fafaf9;
  font-size: 12px;
  font-weight: 600;
}
</style>
