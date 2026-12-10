<script setup lang="ts">
/**
 * One question at a time. The server owns the cursor. Leaving the page fails the attempt.
 */
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'

import I18nText from '@/components/common/I18nText.vue'
import { useNotifications } from '@/composables/core/useNotifications'
import {
  type CertHome,
  type CertQuestionState,
  type CertResult,
  type CertStep,
  advanceCertAttempt,
  beatCertAttempt,
  fetchCertHome,
  isCertResult,
  startCertAttempt,
} from '@/utils/certificationApi'
import { certExamLock, setCertExamLock } from '@/utils/certificationLock'

const notify = useNotifications()

const home = ref<CertHome | null>(null)
const question = ref<CertQuestionState | null>(null)
const result = ref<CertResult | null>(null)
const selected = ref<string | null>(null)
const loading = ref(true)
const holding = ref(false)
const busy = ref(false)
const now = ref(Date.now())
let clock: ReturnType<typeof setInterval> | null = null
let beatTimer: ReturnType<typeof setInterval> | null = null
let selectionVersion = 0
let beatVersion = 0

const remainingSeconds = computed(() => {
  if (!question.value) return null
  const ends = Date.parse(question.value.expires_at)
  if (Number.isNaN(ends)) return null
  return Math.max(0, Math.floor((ends - now.value) / 1000))
})

const remaining = computed(() => {
  const left = remainingSeconds.value ?? 0
  const minutes = Math.floor(left / 60)
  const seconds = left % 60
  return `${minutes}:${String(seconds).padStart(2, '0')}`
})

const onLast = computed(
  () => question.value !== null && question.value.index === question.value.total
)

function explain(error: unknown): void {
  const code = error instanceof Error ? error.message : ''
  if (code === 'pool_too_small') {
    notify.errorKey('certification.poolShort')
    return
  }
  if (code === 'bad_choice') {
    notify.errorKey('certification.mustAnswer')
    return
  }
  if (code === 'expired') {
    notify.errorKey('certification.expired')
    return
  }
  notify.errorKey('certification.loadFailed')
}

function showResult(step: CertResult): void {
  question.value = null
  selected.value = null
  result.value = step
  setCertExamLock(false)
}

function showQuestion(step: CertQuestionState, choice: string | null): void {
  question.value = step
  selected.value = choice
  result.value = null
  setCertExamLock(true)
  armHistory()
}

function applyStep(step: CertStep): void {
  if (isCertResult(step)) {
    showResult(step)
    return
  }
  showQuestion(step, step.selected)
}

function choose(choiceId: string): void {
  selected.value = choiceId
  selectionVersion += 1
  void beat()
}

function armHistory(): void {
  const state = history.state as { certExam?: number } | null
  if (state && state.certExam === 1) return
  history.pushState({ certExam: 1 }, '', '/certification')
}

function onPopState(): void {
  if (!certExamLock.value) return
  history.pushState({ certExam: 1 }, '', '/certification')
}

async function beat(): Promise<void> {
  const current = question.value
  if (!current || busy.value) return
  const sentVersion = selectionVersion
  const sentChoice = selected.value
  const ticket = ++beatVersion
  try {
    const step = await beatCertAttempt(current.attempt_id, sentChoice)
    if (ticket !== beatVersion || busy.value) return
    if (isCertResult(step)) {
      showResult(step)
      return
    }
    const sameQuestion = question.value?.question.id === step.question.id
    const choice = sameQuestion && selectionVersion !== sentVersion ? selected.value : step.selected
    showQuestion(step, choice)
  } catch {
    // The server stays the authority. The next heartbeat or a reload settles it.
  }
}

async function begin(examId: string, resuming: boolean): Promise<void> {
  busy.value = true
  holding.value = true
  result.value = null
  setCertExamLock(true)
  try {
    applyStep(await startCertAttempt(examId))
  } catch (error) {
    if (!resuming) setCertExamLock(false)
    explain(error)
  } finally {
    busy.value = false
    holding.value = false
  }
}

async function load(): Promise<void> {
  loading.value = true
  try {
    home.value = await fetchCertHome()
    const closed = home.value.closed ?? []
    if (closed.length > 0) {
      showResult(closed[0])
      return
    }
    const openExam = (home.value.exams ?? []).find((exam) => exam.open_attempt_id)
    if (openExam) {
      await begin(openExam.id, true)
      return
    }
    setCertExamLock(false)
  } catch (error) {
    explain(error)
  } finally {
    loading.value = false
  }
}

async function goNext(): Promise<void> {
  const current = question.value
  const choice = selected.value
  if (!current || !choice) {
    notify.errorKey('certification.mustAnswer')
    return
  }
  busy.value = true
  beatVersion += 1
  try {
    applyStep(await advanceCertAttempt(current.attempt_id, choice))
  } catch (error) {
    explain(error)
  } finally {
    busy.value = false
  }
}

async function backToList(): Promise<void> {
  result.value = null
  question.value = null
  await load()
}

watch(question, (value) => {
  if (beatTimer) clearInterval(beatTimer)
  beatTimer = null
  if (!value) return
  const every = Math.max(1000, Math.floor((value.lease_seconds * 1000) / 4))
  beatTimer = setInterval(() => {
    void beat()
  }, every)
})

watch(remainingSeconds, (left) => {
  if (left === 0) void beat()
})

onMounted(() => {
  window.addEventListener('popstate', onPopState)
  void load()
  clock = setInterval(() => {
    now.value = Date.now()
  }, 1000)
})

onBeforeUnmount(() => {
  window.removeEventListener('popstate', onPopState)
  if (clock) clearInterval(clock)
  if (beatTimer) clearInterval(beatTimer)
})
</script>

<template>
  <div class="cert-page">
    <header v-if="!question">
      <div>
        <h1><I18nText k="certification.title" /></h1>
        <p><I18nText k="certification.intro" /></p>
      </div>
    </header>

    <section
      v-if="result"
      class="cert-card"
    >
      <p>
        <I18nText
          k="certification.score"
          :params="{ n: result.score_percent }"
        />
      </p>
      <p v-if="result.ended === 'abandoned'">
        <I18nText k="certification.abandoned" />
      </p>
      <p v-else-if="result.ended === 'expired'">
        <I18nText k="certification.expired" />
      </p>
      <p v-if="result.ended !== 'abandoned'">
        <I18nText :k="result.passed ? 'certification.passed' : 'certification.failed'" />
      </p>
      <p v-if="result.certificate_number">
        <I18nText
          k="certification.certNumber"
          :params="{ n: result.certificate_number }"
        />
      </p>
      <p class="cert-note"><I18nText k="certification.noReview" /></p>
      <button
        type="button"
        @click="backToList"
      >
        <I18nText k="certification.back" />
      </button>
    </section>

    <section
      v-else-if="question"
      class="cert-card"
    >
      <div class="cert-paper-head">
        <strong>{{ question.title }}</strong>
        <span
          ><I18nText
            k="certification.timeLeft"
            :params="{ n: remaining }"
        /></span>
      </div>
      <p class="cert-note">
        <I18nText
          k="certification.progress"
          :params="{ n: question.index, total: question.total }"
        />
      </p>
      <p class="cert-note"><I18nText k="certification.lockedNote" /></p>
      <article class="cert-question">
        <p>{{ question.question.stem }}</p>
        <label
          v-for="choice in question.question.choices"
          :key="choice.id"
        >
          <input
            type="radio"
            name="cert-choice"
            :value="choice.id"
            :checked="selected === choice.id"
            @change="choose(choice.id)"
          />
          {{ choice.text }}
        </label>
      </article>
      <button
        type="button"
        :disabled="busy || !selected"
        @click="goNext"
      >
        <I18nText :k="onLast ? 'certification.submit' : 'certification.next'" />
      </button>
    </section>

    <template v-else>
      <p v-if="loading || holding"><I18nText k="certification.loading" /></p>
      <p v-else-if="!home?.exams.length"><I18nText k="certification.empty" /></p>
      <ul v-else>
        <li
          v-for="exam in home?.exams ?? []"
          :key="exam.id"
        >
          <div>
            <strong>{{ exam.title }}</strong>
            <span>
              <I18nText
                k="certification.examMeta"
                :params="{ n: exam.question_count, pass: exam.pass_percent }"
              />
            </span>
          </div>
          <button
            type="button"
            :disabled="busy || !exam.ready"
            @click="begin(exam.id, Boolean(exam.open_attempt_id))"
          >
            <I18nText :k="exam.open_attempt_id ? 'certification.resume' : 'certification.start'" />
          </button>
        </li>
      </ul>
      <section v-if="!loading && !holding && home?.certificates.length">
        <h2><I18nText k="certification.myCerts" /></h2>
        <ul>
          <li
            v-for="cert in home?.certificates ?? []"
            :key="cert.number"
          >
            <div>
              <strong>{{ cert.number }}</strong>
              <span>{{ cert.title }} · {{ cert.status }}</span>
            </div>
          </li>
        </ul>
      </section>
    </template>
  </div>
</template>

<style scoped>
.cert-page {
  height: 100%;
  overflow: auto;
  padding: 24px;
  background: #fafaf9;
}

.cert-page h1,
.cert-page h2 {
  margin: 0 0 8px;
  font-size: 22px;
}

.cert-page h2 {
  font-size: 16px;
  margin-top: 24px;
}

.cert-page p {
  margin: 0 0 12px;
  max-width: 40rem;
}

.cert-page ul {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-width: 40rem;
}

.cert-page li,
.cert-card {
  background: #fff;
  border: 1px solid #e7e5e4;
  border-radius: 10px;
  padding: 12px;
}

.cert-page li {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  align-items: center;
}

.cert-page li div,
.cert-question {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.cert-question {
  margin: 16px 0;
}

.cert-question label {
  display: flex;
  gap: 8px;
  align-items: flex-start;
}

.cert-paper-head {
  display: flex;
  justify-content: space-between;
  gap: 12px;
}

.cert-note {
  color: #57534e;
}

.cert-page button {
  border: 1px solid #e7e5e4;
  background: #fff;
  border-radius: 8px;
  padding: 8px 12px;
  cursor: pointer;
}

.cert-page button:disabled {
  cursor: default;
  opacity: 0.5;
}
</style>
