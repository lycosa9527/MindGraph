<script setup lang="ts">
import { computed, ref, watch } from 'vue'

import { Check, ChevronLeft, ChevronRight, Save } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import StudioVideoPreview from '@/components/trainingCenter/StudioVideoPreview.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { videoTime } from '@/utils/trainingCenterProgress'
import {
  QUIZ_SIZE,
  type StudioJob,
  type StudioQuestion,
  type StudioReview,
  parseStudioCues,
  validateStudioQuiz,
} from '@/utils/trainingCenterStudio'

const props = defineProps<{
  job: StudioJob
  review: StudioReview
  stale: boolean
  published: boolean
}>()
const emit = defineEmits<{
  dirty: [value: boolean]
  close: []
  save: [body: StudioReview & Pick<StudioJob, 'title' | 'sort_order'>]
  release: []
}>()
const { t } = useLanguage()
const title = ref(props.job.title)
const order = ref(props.job.sort_order)
const original = props.review.cues.map((cue) => `${videoTime(cue.start_ms)} ${cue.text}`).join('\n')
const lines = ref(original)
const cues = computed(() => parseStudioCues(lines.value, props.job.duration_ms))
// Indexes are only stable within one transcript. Keep the timestamp while editing
// so removed cues become unlinked and undo restores the original association.
const questions = ref(
  props.review.questions.map(({ cue, choices, ...question }) => ({
    ...question,
    choices: [...choices],
    startMs: props.review.cues[cue]?.start_ms ?? -1,
  }))
)
const originalQuestions = JSON.stringify(questions.value)
const linkedQuestions = computed<StudioQuestion[]>(() => {
  const positions = new Map(cues.value?.map((row, i) => [row.start_ms, i]))
  return questions.value.map(({ startMs, ...question }) => ({
    ...question,
    cue: positions.get(startMs) ?? -1,
  }))
})
const index = ref(0)
const current = computed(() => questions.value[index.value])
const generate = ref(!questions.value.length)
const dirty = computed(
  () =>
    title.value !== props.job.title ||
    order.value !== props.job.sort_order ||
    lines.value !== original ||
    generate.value !== !props.review.questions.length ||
    JSON.stringify(questions.value) !== originalQuestions
)
watch(dirty, (value) => emit('dirty', value))
const validation = computed(() => {
  if (!cues.value || cues.value.length < QUIZ_SIZE) return 'trainingCenter.studio.bad_captions'
  if (!generate.value) return validateStudioQuiz(linkedQuestions.value, cues.value)
  return ''
})
const valid = computed(
  () =>
    !props.stale &&
    !!title.value.trim() &&
    Number.isInteger(order.value) &&
    order.value >= 0 &&
    order.value <= 1000 &&
    !validation.value
)
const canRelease = computed(
  () => props.job.state === 'ready' && !dirty.value && valid.value && !generate.value
)

function editQuestions(): void {
  generate.value = false
  while (questions.value.length < QUIZ_SIZE) {
    questions.value.push({
      startMs: cues.value?.[questions.value.length]?.start_ms ?? -1,
      stem: '',
      choices: ['', '', '', ''],
      correct: 0,
    })
  }
}

function save(): void {
  if (!valid.value || !cues.value || (!dirty.value && !generate.value)) return
  if (
    generate.value &&
    questions.value.length &&
    !window.confirm(t('trainingCenter.studio.replaceQuiz'))
  )
    return
  emit('save', {
    version: props.review.version,
    title: title.value.trim(),
    sort_order: order.value,
    cues: cues.value,
    questions: generate.value
      ? []
      : linkedQuestions.value.map((q) => ({
          ...q,
          stem: q.stem.trim(),
          choices: q.choices.map((choice) => choice.trim()),
        })),
  })
}

function close(): void {
  if (!dirty.value || window.confirm(t('trainingCenter.leaveCourse'))) emit('close')
}
</script>

<template>
  <form
    class="review"
    @submit.prevent="save"
  >
    <div class="metadata">
      <label>
        <I18nText k="trainingCenter.lessonTitle" />
        <input
          v-model="title"
          maxlength="200"
          required
        />
      </label>
      <label>
        <I18nText k="trainingCenter.studio.order" />
        <input
          v-model.number="order"
          type="number"
          min="0"
          max="1000"
          step="1"
          required
        />
      </label>
    </div>
    <div class="workbench">
      <div class="transcript">
        <StudioVideoPreview
          source="jobs"
          :video="job"
          :poster="job.thumbnail_url"
          :cues="cues"
        />
        <label>
          <strong
            ><I18nText k="trainingCenter.study.transcript" /> ·
            {{ videoTime(job.duration_ms) }}</strong
          >
          <span class="form-hint"><I18nText k="trainingCenter.studio.timing" /></span>
          <textarea
            v-model="lines"
            rows="15"
            :aria-invalid="!cues"
          />
        </label>
        <span class="form-hint"
          ><I18nText
            k="trainingCenter.studio.cueCount"
            :params="{ n: cues?.length ?? 0 }"
        /></span>
      </div>
      <div class="quiz">
        <strong><I18nText k="trainingCenter.study.quiz" /></strong>
        <div class="modes">
          <button
            type="button"
            :aria-pressed="!generate"
            @click="editQuestions"
          >
            <I18nText k="trainingCenter.studio.editQuiz" />
          </button>
          <button
            type="button"
            :aria-pressed="generate"
            @click="generate = true"
          >
            <I18nText k="trainingCenter.studio.generate" />
          </button>
        </div>
        <p
          v-if="generate"
          class="form-hint"
        >
          <I18nText k="trainingCenter.studio.generateHint" />
        </p>
        <template v-else-if="current">
          <div class="pager">
            <button
              type="button"
              class="secondary"
              :disabled="!index"
              :aria-label="t('trainingCenter.prevPage')"
              @click="index--"
            >
              <ChevronLeft :size="16" />
            </button>
            <select
              v-model="index"
              :aria-label="t('trainingCenter.studio.question')"
            >
              <option
                v-for="(q, i) in questions"
                :key="i"
                :value="i"
              >
                {{ `${i + 1} / ${QUIZ_SIZE} · ${q.stem || t('trainingCenter.studio.question')}` }}
              </option>
            </select>
            <button
              type="button"
              class="secondary"
              :disabled="index >= questions.length - 1"
              :aria-label="t('trainingCenter.nextPage')"
              @click="index++"
            >
              <ChevronRight :size="16" />
            </button>
          </div>
          <label>
            <I18nText k="trainingCenter.studio.cue" />
            <select
              v-model="current.startMs"
              :aria-invalid="linkedQuestions[index].cue < 0"
              required
            >
              <option
                v-for="cue in cues ?? []"
                :key="cue.start_ms"
                :value="cue.start_ms"
              >
                {{ videoTime(cue.start_ms) }} · {{ cue.text }}
              </option>
            </select>
          </label>
          <label>
            <I18nText k="trainingCenter.studio.question" />
            <input
              v-model="current.stem"
              minlength="5"
              maxlength="300"
              required
            />
          </label>
          <div class="choices">
            <label
              v-for="(_, i) in current.choices"
              :key="i"
            >
              <I18nText
                k="trainingCenter.studio.choice"
                :params="{ n: i + 1 }"
              />
              <input
                v-model="current.choices[i]"
                maxlength="200"
                required
              />
            </label>
          </div>
          <label>
            <I18nText k="trainingCenter.studio.correct" />
            <select v-model="current.correct">
              <option
                v-for="(choice, i) in current.choices"
                :key="i"
                :value="i"
              >
                {{ i + 1 }} · {{ choice }}
              </option>
            </select>
          </label>
        </template>
      </div>
    </div>
    <p
      v-if="stale || validation"
      class="problem"
      role="alert"
    >
      <I18nText :k="stale ? 'trainingCenter.studio.conflict' : validation" />
    </p>
    <p
      v-else
      class="form-hint"
    >
      <I18nText
        :k="published ? 'trainingCenter.desk.liveRelease' : 'trainingCenter.desk.toDraft'"
      />
    </p>
    <div class="form-actions">
      <button
        type="button"
        class="secondary"
        @click="close"
      >
        <I18nText k="trainingCenter.studio.close" />
      </button>
      <button
        type="submit"
        class="secondary save-review"
        :disabled="!valid || (!dirty && !generate)"
      >
        <Save :size="16" /><I18nText
          :k="generate ? 'trainingCenter.studio.saveGenerate' : 'trainingCenter.save'"
        />
      </button>
      <button
        type="button"
        class="course-action release"
        :disabled="!canRelease"
        @click="canRelease && emit('release')"
      >
        <Check :size="16" /><I18nText
          :k="published ? 'trainingCenter.studio.release' : 'trainingCenter.desk.addToDraft'"
        />
      </button>
    </div>
  </form>
</template>

<style scoped>
.review,
.workbench,
.quiz,
.transcript,
.choices,
.metadata {
  display: grid;
  min-width: 0;
  grid-template-columns: minmax(0, 1fr);
  gap: 16px;
}
.metadata {
  grid-template-columns: minmax(0, 1fr) minmax(80px, 20%);
}
.workbench {
  gap: 24px;
}
.transcript {
  grid-template-rows: 1fr auto;
}
.transcript label {
  grid-template-rows: auto auto 1fr;
}
.transcript textarea {
  font-variant-numeric: tabular-nums;
  line-height: 1.8;
}
.quiz {
  align-content: start;
  gap: 12px;
}
.modes,
.pager {
  display: flex;
  gap: 8px;
  min-width: 0;
}
.modes {
  border-radius: 10px;
  padding: 4px;
  background: #eef3fa;
}
.modes button {
  border-radius: 8px;
  padding: 8px;
  color: var(--muted);
  flex: 1;
}
.modes button:is(:hover, [aria-pressed='true']) {
  background: white;
  color: var(--accent);
}
.release {
  margin-inline-start: auto;
}
.problem {
  margin: 0;
  color: #b43722;
}
@container (min-width: 560px) {
  .choices {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
@container (min-width: 860px) {
  .workbench {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
