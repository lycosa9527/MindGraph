<script setup lang="ts">
/**
 * Left versus right. Followers pick a side. The teacher sees the counts move.
 */
import { computed, onUnmounted, ref, watch } from 'vue'

import { useNotifications } from '@/composables/core/useNotifications'
import { VOTE_TALLY_BOX, type VoteSideName } from '@/composables/training/trainingVote'
import { voteLive } from '@/composables/training/trainingVoteLive'
import { boxStyle } from '@/config/trainingSlideLayouts'
import { useAuthStore } from '@/stores/auth'
import { useTrainingStore } from '@/stores/training'
import type { TrainingCourseStep } from '@/types/training'
import { castTrainingVote, fetchTrainingVote } from '@/utils/trainingVoteApi'

const props = defineProps<{
  step: TrainingCourseStep
}>()

const notify = useNotifications()
const auth = useAuthStore()
const training = useTrainingStore()
const left = ref(0)
const right = ref(0)
const mine = ref<VoteSideName | null>(null)
const sending = ref(false)
let timer = 0
let seen = 0

const role = computed<'author' | 'student' | 'teacher'>(() => {
  const snap = training.snapshot
  const live = snap.state === 'live' || snap.state === 'paused'
  if (!live || snap.step_index !== props.step.position) return 'author'
  const host = Number(snap.instructor_id)
  const user = Number(auth.user?.id)
  if (user > 0 && host === user) return 'teacher'
  return 'student'
})

const total = computed(() => left.value + right.value)
const leftShare = computed(() => (total.value ? (left.value / total.value) * 100 : 50))
const showCounts = computed(() => role.value === 'teacher')

function stopPoll(): void {
  if (!timer) return
  window.clearInterval(timer)
  timer = 0
}

function applyCounts(nextLeft: number, nextRight: number): void {
  left.value = nextLeft
  right.value = nextRight
}

async function refresh(): Promise<void> {
  const orgId = training.snapshot.org_id
  if (role.value === 'author' || orgId == null) return
  const mark = seen
  try {
    const tally = await fetchTrainingVote(orgId)
    if (mark !== seen || tally.step_index !== props.step.position) return
    if (role.value === 'teacher') applyCounts(tally.left, tally.right)
    mine.value = tally.mine === 'left' || tally.mine === 'right' ? tally.mine : null
  } catch {
    if (mark === seen) mine.value = null
  }
}

watch(
  () => `${role.value}:${props.step.position}:${training.snapshot.org_id ?? ''}`,
  () => {
    stopPoll()
    left.value = 0
    right.value = 0
    mine.value = null
    if (role.value === 'author') return
    void refresh()
    if (role.value !== 'teacher') return
    timer = window.setInterval(() => {
      void refresh()
    }, 2000)
  },
  { immediate: true }
)

watch(voteLive, (live) => {
  if (role.value !== 'teacher' || !live || live.stepIndex !== props.step.position) return
  seen += 1
  applyCounts(live.left, live.right)
})

onUnmounted(stopPoll)

async function choose(choice: VoteSideName): Promise<void> {
  if (role.value !== 'student' || sending.value) return
  const previous = mine.value
  seen += 1
  mine.value = choice
  sending.value = true
  try {
    const tally = await castTrainingVote(choice)
    mine.value = tally.mine === 'left' || tally.mine === 'right' ? tally.mine : choice
  } catch {
    mine.value = previous
    notify.errorKey('training.builder.interactVoteFailed')
  } finally {
    sending.value = false
  }
}
</script>

<template>
  <div
    class="vote-box"
    :style="boxStyle(VOTE_TALLY_BOX)"
    @click.stop
    @pointerdown.stop
  >
    <div class="vote-box__sides">
      <button
        v-if="role === 'student'"
        type="button"
        class="vote-box__side"
        :class="{ 'is-mine': mine === 'left' }"
        :aria-pressed="mine === 'left'"
        :disabled="sending"
        @click="choose('left')"
      >
        <I18nText k="training.builder.interactVoteLeftLabel" />
        <span class="vote-box__letter">A</span>
      </button>
      <div
        v-else
        class="vote-box__side"
      >
        <I18nText k="training.builder.interactVoteLeftLabel" />
        <span
          v-if="showCounts"
          class="vote-box__count"
          >{{ left }}</span
        >
      </div>
      <button
        v-if="role === 'student'"
        type="button"
        class="vote-box__side"
        :class="{ 'is-mine': mine === 'right' }"
        :aria-pressed="mine === 'right'"
        :disabled="sending"
        @click="choose('right')"
      >
        <I18nText k="training.builder.interactVoteRightLabel" />
        <span class="vote-box__letter">B</span>
      </button>
      <div
        v-else
        class="vote-box__side"
      >
        <I18nText k="training.builder.interactVoteRightLabel" />
        <span
          v-if="showCounts"
          class="vote-box__count"
          >{{ right }}</span
        >
      </div>
    </div>
    <div
      v-if="showCounts"
      class="vote-box__bar"
      aria-hidden="true"
    >
      <span
        class="vote-box__fill"
        :style="{ width: `${leftShare}%` }"
      />
    </div>
  </div>
</template>

<style scoped>
.vote-box {
  position: absolute;
  z-index: 6;
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 0.35rem;
  box-sizing: border-box;
  padding: 0.45rem 0.7rem;
  border: 1px solid #1c1917;
  border-radius: 14px;
  background: #fff;
  pointer-events: auto;
  box-shadow: 0 8px 20px rgb(28 25 23 / 0.12);
}
.vote-box__sides {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 0.5rem;
}
.vote-box__side {
  display: flex;
  min-height: 2.4rem;
  align-items: center;
  justify-content: center;
  gap: 0.45rem;
  border: 1px solid #e7e5e4;
  border-radius: 10px;
  background: #fafaf9;
  color: #1c1917;
  font-size: 0.95rem;
  font-weight: 700;
}
button.vote-box__side {
  cursor: pointer;
}
button.vote-box__side.is-mine {
  border-color: #1c1917;
  background: #1c1917;
  color: #fafaf9;
}
.vote-box__letter,
.vote-box__count {
  font-size: 1.15rem;
  font-variant-numeric: tabular-nums;
}
.vote-box__bar {
  overflow: hidden;
  height: 0.45rem;
  border-radius: 999px;
  background: #e7e5e4;
}
.vote-box__fill {
  display: block;
  height: 100%;
  background: #1c1917;
}
</style>
