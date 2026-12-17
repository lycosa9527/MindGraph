<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, shallowRef, useId, watch } from 'vue'

import { ArrowRight, Check, CircleCheckBig, LockKeyhole, RefreshCw } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { type CenterLesson, type QuizStep, advanceLessonQuiz } from '@/utils/trainingCenterApi'
import { LESSON_QUIZ_SIZE } from '@/utils/trainingCenterProgress'

const props = defineProps<{ lesson: CenterLesson; active: boolean }>()
const emit = defineEmits<{ completed: [correct: number]; answered: [count: number] }>()
const { t } = useLanguage()
const group = useId()
const step = shallowRef<QuizStep>()
const selected = ref<number>()
const busy = ref(false)
const failure = ref('')
const heading = ref<HTMLElement>()
const unlocked = computed(() => props.lesson.quiz_required && props.lesson.video_complete)
const score = computed(() =>
  step.value && 'correct' in step.value ? step.value.correct : props.lesson.quiz_score
)
const question = computed(() => (step.value && 'stem' in step.value ? step.value : undefined))
let request: AbortController | undefined

async function advance(answer?: { token: string; choice: number }) {
  if (busy.value || !props.active || !unlocked.value || score.value != null) return
  request = new AbortController()
  const { signal } = request
  busy.value = true
  failure.value = ''
  try {
    const result = await advanceLessonQuiz(props.lesson.id, signal, answer)
    if (signal.aborted) return
    step.value = result
    selected.value = undefined
    if ('correct' in result) emit('completed', result.correct)
    else emit('answered', result.index - 1)
    if (answer) {
      await nextTick()
      if (props.active && !signal.aborted) {
        heading.value?.focus({ preventScroll: true })
        heading.value?.scrollIntoView?.({ block: 'nearest' })
      }
    }
  } catch (error) {
    if (signal.aborted) return
    // A lost response may already have committed. Retry always asks for the current step.
    failure.value =
      error instanceof Error && error.message === 'quiz_locked'
        ? 'trainingCenter.quiz.locked'
        : 'trainingCenter.quiz.failed'
  } finally {
    if (!signal.aborted) busy.value = false
  }
}

function submit() {
  if (question.value && selected.value != null && !failure.value)
    void advance({ token: question.value.token, choice: selected.value })
}

watch(
  [() => props.lesson.id, unlocked, () => props.active],
  ([id, allowed, active], [previousId]) => {
    if (id !== previousId || !allowed) {
      request?.abort()
      step.value = undefined
      selected.value = undefined
      failure.value = ''
      busy.value = false
    }
    if (active && allowed && !step.value) void advance()
  },
  { immediate: true }
)
onBeforeUnmount(() => request?.abort())
</script>

<template>
  <div class="lesson-quiz">
    <div
      v-if="!unlocked"
      role="status"
      class="state"
    >
      <LockKeyhole :size="24" />
      <strong><I18nText k="trainingCenter.quiz.locked" /></strong>
      <span><I18nText k="trainingCenter.quiz.requirement" /></span>
    </div>
    <div
      v-else-if="score != null"
      class="state success"
      role="status"
    >
      <CircleCheckBig :size="30" />
      <strong
        ref="heading"
        tabindex="-1"
        ><I18nText k="trainingCenter.quiz.finished"
      /></strong>
      <span
        ><I18nText
          k="trainingCenter.quiz.result"
          :params="{ correct: score, total: step?.total ?? LESSON_QUIZ_SIZE }"
      /></span>
    </div>
    <div
      v-else-if="failure"
      class="state"
      role="alert"
    >
      <I18nText :k="failure" />
      <button
        type="button"
        class="course-action"
        @click="advance()"
      >
        <RefreshCw :size="16" /><I18nText k="trainingCenter.retry" />
      </button>
    </div>
    <form
      v-else-if="question"
      :aria-busy="busy"
      @submit.prevent="submit"
    >
      <div class="counter">
        <I18nText
          k="certification.progress"
          :params="{ n: question.index, total: question.total }"
        />
        <progress
          :value="question.index - 1"
          :max="question.total"
          :aria-label="t('trainingCenter.study.quiz')"
        />
      </div>
      <fieldset
        :key="question.token"
        :disabled="busy"
      >
        <legend
          ref="heading"
          tabindex="-1"
        >
          {{ question.stem }}
        </legend>
        <label
          v-for="(choice, index) in question.choices"
          :key="index"
          :class="{ chosen: selected === index }"
        >
          <input
            v-model="selected"
            type="radio"
            :name="group"
            :value="index"
          />
          <span>{{ choice }}</span>
          <Check
            v-if="selected === index"
            :size="18"
          />
        </label>
      </fieldset>
      <footer>
        <span><I18nText k="trainingCenter.quiz.saved" /></span>
        <button
          class="course-action"
          type="submit"
          :disabled="busy || selected == null"
        >
          <I18nText
            :k="question.index === question.total ? 'certification.submit' : 'certification.next'"
          />
          <ArrowRight :size="17" />
        </button>
      </footer>
    </form>
    <p
      v-else
      role="status"
      class="state"
    >
      <I18nText k="certification.loading" />
    </p>
  </div>
</template>

<style scoped>
.lesson-quiz {
  padding: clamp(16px, 3cqi, 30px);
  max-width: 850px;
  margin: auto;
}
.state {
  padding: 32px 0;
  display: grid;
  justify-items: center;
  gap: 10px;
  text-align: center;
  color: var(--muted);
}
.state strong {
  font-size: 17px;
  color: #152440;
}
.state.success {
  color: #107452;
  font-size: 16px;
}
.counter,
footer,
label {
  display: flex;
  align-items: center;
  gap: 12px;
}
.counter {
  font-weight: 600;
  color: var(--accent);
}
progress {
  flex: 1;
  min-width: 0;
  height: 7px;
  accent-color: var(--accent);
}
fieldset {
  margin: 18px 0;
  padding: 0;
  border: 0;
  min-width: 0;
}
legend {
  font-size: 17px;
  line-height: 1.6;
  font-weight: 600;
  padding: 0 0 6px;
}
label {
  cursor: pointer;
  margin-top: 9px;
  border: 1px solid var(--line);
  padding: 12px 15px;
  border-radius: 12px;
}
input {
  accent-color: var(--accent);
  flex-shrink: 0;
  width: 17px;
  height: 17px;
}
label span {
  flex: 1;
}
label:hover,
label.chosen {
  border-color: var(--accent);
  background: #f2f6ff;
}
label.chosen {
  color: #1642ad;
}
footer {
  color: var(--muted);
  justify-content: space-between;
  flex-wrap: wrap;
}
footer span {
  font-size: 13px;
  flex: 1 1 180px;
}
</style>
