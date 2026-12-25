<script setup lang="ts">
import { ref, watch } from 'vue'
import { RouterLink } from 'vue-router'

import {
  ArrowDown,
  ArrowRight,
  ArrowUpRight,
  Award,
  Check,
  Clock3,
  LockKeyhole,
  RefreshCw,
} from '@lucide/vue'

import AssessmentOverview from '@/components/certification/AssessmentOverview.vue'
import CourseQuizDirectory from '@/components/certification/CourseQuizDirectory.vue'
import '@/components/certification/assessment.css'
import { useAssessment } from '@/components/certification/useAssessment'
import I18nText from '@/components/common/I18nText.vue'
import { certExamLock } from '@/utils/certificationLock'

const {
  home,
  question,
  result,
  selected,
  loading,
  advancing,
  errorKey,
  disconnected,
  remaining,
  seconds,
  load,
  begin,
  choose,
  advance,
  beat,
} = useAssessment()
const space = ref<HTMLElement>()
const heading = ref<HTMLElement>()
const examHeading = ref<HTMLElement>()
const quizOpen = ref(false)

watch(
  [question, result, loading],
  () => {
    if (!space.value || loading.value) return
    if (!question.value && !result.value && space.value.contains(document.activeElement)) return
    space.value.scrollTop = 0
    heading.value?.focus({ preventScroll: true })
  },
  { flush: 'post' }
)
</script>

<template>
  <div class="min-h-0 flex-1">
    <div
      ref="space"
      class="course-space"
      data-theme="Udacity"
      tabindex="0"
    >
      <div
        class="course-shell assessment"
        :class="{ sitting: question || result }"
      >
        <template v-if="question">
          <header class="paper-head">
            <h1>{{ question.title }}</h1>
            <div
              role="timer"
              class="timer"
              :class="{ urgent: seconds !== null && seconds <= 60 }"
            >
              <Clock3 :size="18" />
              <I18nText
                k="certification.timeLeft"
                :params="{ n: remaining }"
              />
            </div>
          </header>
          <div
            class="progress"
            aria-hidden="true"
          >
            <div :style="{ width: `${(100 * question.index) / question.total}%` }" />
          </div>
          <form
            class="course-panel paper"
            @submit.prevent="advance"
          >
            <h2
              ref="heading"
              tabindex="-1"
            >
              <I18nText
                k="certification.progress"
                :params="{ n: question.index, total: question.total }"
              />
            </h2>
            <fieldset
              :key="question.index"
              :disabled="advancing"
            >
              <legend>{{ question.question.stem }}</legend>
              <label
                v-for="choice in question.question.choices"
                :key="choice.id"
                :class="{ chosen: selected === choice.id }"
              >
                <input
                  type="radio"
                  name="cert-choice"
                  :value="choice.id"
                  :checked="selected === choice.id"
                  @change="choose(choice.id)"
                />
                <span>{{ choice.text }}</span>
                <Check
                  v-if="selected === choice.id"
                  :size="19"
                />
              </label>
            </fieldset>
            <div
              v-if="disconnected"
              role="alert"
              class="notice"
            >
              <I18nText k="certification.syncFailed" />
              <button
                type="button"
                class="outline-action"
                @click="beat"
              >
                <RefreshCw :size="16" /><I18nText k="trainingCenter.retry" />
              </button>
            </div>
            <p
              v-else-if="errorKey"
              role="alert"
            >
              <I18nText :k="errorKey" />
            </p>
            <footer>
              <p class="lock">
                <LockKeyhole :size="16" /><I18nText k="certification.lockedNote" />
              </p>
              <button
                type="submit"
                class="course-action"
                :disabled="advancing || !selected || disconnected"
              >
                <I18nText
                  :k="
                    question.index === question.total
                      ? 'certification.submit'
                      : 'certification.next'
                  "
                />
                <ArrowRight :size="18" />
              </button>
            </footer>
          </form>
        </template>
        <template v-else>
          <header class="directory-head">
            <h1
              ref="heading"
              tabindex="-1"
            >
              <I18nText k="certification.title" />
            </h1>
            <button
              v-if="!result && !certExamLock"
              type="button"
              class="outline-action"
              @click="examHeading?.focus()"
            >
              <I18nText k="certification.certificateExam" /><ArrowDown :size="16" />
            </button>
          </header>
          <section
            v-if="result"
            class="course-panel outcome"
            :class="{ passed: result.passed }"
            role="status"
          >
            <div
              class="score"
              :style="{ '--score': `${result.score_percent}%` }"
            >
              <I18nText
                k="certification.score"
                :params="{ n: `${result.score_percent}%` }"
                align="center"
              />
            </div>
            <h2>
              <I18nText
                :k="result.passed ? 'trainingCenter.examPassed' : 'trainingCenter.examNeeded'"
              />
            </h2>
            <p v-if="result.ended === 'abandoned'"><I18nText k="certification.abandoned" /></p>
            <p v-else-if="result.ended === 'expired'"><I18nText k="certification.expired" /></p>
            <p v-else-if="!result.passed"><I18nText k="certification.failed" /></p>
            <p v-if="result.certificate_number">
              <I18nText
                k="certification.certNumber"
                :params="{ n: result.certificate_number }"
              />
            </p>
            <p><I18nText k="certification.noReview" /></p>
            <div class="actions">
              <button
                type="button"
                :class="result.passed ? 'outline-action' : 'course-action'"
                @click="load"
              >
                <I18nText k="certification.back" />
              </button>
              <RouterLink
                v-if="result.passed"
                class="course-action"
                to="/certification/certificate"
              >
                <Award :size="18" /><I18nText k="trainingCenter.programCertificate" /><ArrowUpRight
                  :size="16"
                />
              </RouterLink>
            </div>
          </section>
          <template v-else>
            <CourseQuizDirectory
              v-if="!certExamLock"
              :checking-exam="loading"
              @active="quizOpen = $event"
            />
            <section class="certificate-exam">
              <h2
                ref="examHeading"
                tabindex="-1"
              >
                <Award :size="20" /><I18nText k="certification.certificateExam" />
              </h2>
              <p v-if="quizOpen"><I18nText k="certification.closeQuizFirst" /></p>
              <p
                v-if="loading"
                role="status"
              >
                <I18nText k="certification.loading" />
              </p>
              <div
                v-else-if="errorKey"
                class="course-panel notice"
                role="alert"
              >
                <I18nText :k="errorKey" />
                <button
                  type="button"
                  class="course-action"
                  :disabled="quizOpen"
                  @click="load"
                >
                  <RefreshCw :size="16" /><I18nText k="trainingCenter.retry" />
                </button>
              </div>
              <AssessmentOverview
                v-else-if="home"
                :home="home"
                :quiz-open="quizOpen"
                @begin="begin"
                @retry="load"
              />
            </section>
          </template>
        </template>
      </div>
    </div>
  </div>
</template>

<style src="@/components/trainingCenter/courseSpace.css"></style>
<style scoped>
.course-space .sitting {
  max-width: 870px;
}
.certificate-exam {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 16px;
}
.certificate-exam h2 {
  scroll-margin-top: 18px;
}
.directory-head,
.certificate-exam h2,
.paper-head,
.timer,
.lock,
footer,
.actions,
.paper label {
  display: flex;
  gap: 10px;
  align-items: center;
}
.directory-head,
.paper-head,
footer {
  flex-wrap: wrap;
  justify-content: space-between;
}
.timer {
  padding: 10px 14px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  color: var(--accent);
  background: #e5edff;
  border-radius: 12px;
}
.timer.urgent {
  color: #a33713;
  background: #ffeadb;
}
.progress {
  height: 6px;
  border-radius: 6px;
  background: #dce5f3;
  overflow: hidden;
}
.progress div {
  height: 100%;
  background: var(--accent);
}
.paper h2 {
  font-size: 14px;
  color: var(--accent);
  margin-bottom: 12px;
}
fieldset {
  border: 0;
  padding: 0;
  margin: 0;
  min-width: 0;
}
legend,
label span {
  white-space: pre-wrap;
}
legend {
  max-width: 100%;
  padding: 0;
  font-size: clamp(18px, 2.4cqi, 23px);
  font-weight: 600;
  margin-bottom: 10px;
}
.paper label {
  cursor: pointer;
  margin-top: 12px;
  border: 1px solid var(--line);
  border-radius: 12px;
  padding: 15px;
  font-size: 16px;
  gap: 14px;
}
.paper label:hover,
.paper label.chosen {
  border-color: var(--accent);
  background: #f0f5ff;
}
.paper label.chosen {
  box-shadow: inset 0 0 0 1px var(--accent);
  color: #1640a5;
}
.paper label svg {
  margin-inline-start: auto;
}
.paper [role='alert'] {
  margin-top: 16px;
}
footer {
  border-top: 1px solid var(--line);
  margin-top: 24px;
  padding-top: 22px;
  gap: 18px;
}
.lock {
  flex: 1 1 280px;
  font-size: 13px;
}
.outcome {
  text-align: center;
  --ink: #475a7c;
}
.outcome.passed {
  --ink: var(--accent);
}
.score {
  margin: 8px auto 22px;
  border-radius: 50%;
  width: 168px;
  height: 168px;
  padding: 9px;
  background: conic-gradient(var(--ink) var(--score), #e5ecf7 0);
  color: var(--ink);
  font-size: 22px;
  font-weight: 700;
}
.score > span {
  display: flex;
  background: #fff;
  justify-content: center;
  align-items: center;
  border-radius: 50%;
  height: 100%;
  padding: 10px;
}
.outcome h2 {
  font-size: 24px;
  margin-bottom: 12px;
}
.outcome p + p {
  margin-top: 6px;
}
.actions {
  flex-wrap: wrap;
  justify-content: center;
  margin-top: 26px;
}
@container (max-width: 520px) {
  footer button,
  .actions > * {
    width: 100%;
  }
}
</style>
