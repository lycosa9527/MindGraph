<script setup lang="ts">
import { computed, nextTick, onMounted, ref, useId, watch } from 'vue'
import { RouterLink } from 'vue-router'

import { CheckCircle2, ChevronDown, ListChecks, LockKeyhole, Play, RefreshCw, X } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import LessonQuiz from '@/components/trainingCenter/LessonQuiz.vue'
import ProgressRing from '@/components/trainingCenter/ProgressRing.vue'
import {
  type CenterCourse,
  type CenterLesson,
  fetchTrainingProgram,
} from '@/utils/trainingCenterApi'
import { lessonLocation } from '@/utils/trainingCenterNavigation'
import { LESSON_QUIZ_SIZE } from '@/utils/trainingCenterProgress'

defineProps<{ checkingExam: boolean }>()
const emit = defineEmits<{ active: [open: boolean] }>()
const id = useId()
const courses = ref<CenterCourse[]>([])
const loading = ref(true)
const failed = ref(false)
const expanded = ref<string>()
const active = ref<CenterLesson>()

const groups = computed(() =>
  courses.value.map((course) => ({
    ...course,
    done: course.lessons.filter((lesson) => lesson.quiz_score != null).length,
  }))
)

async function load() {
  loading.value = true
  failed.value = false
  try {
    const program = await fetchTrainingProgram()
    courses.value = program.courses
      .filter((course) => course.status === 'published')
      .map((course) => ({
        ...course,
        lessons: course.lessons.filter(
          (lesson) => lesson.status === 'published' && lesson.quiz_required
        ),
      }))
      .filter((course) => course.lessons.length)
  } catch {
    failed.value = true
  } finally {
    loading.value = false
  }
}

function toggleCourse(courseId: string) {
  active.value = undefined
  expanded.value = expanded.value === courseId ? undefined : courseId
}

function complete(lesson: CenterLesson, correct: number) {
  lesson.quiz_score = correct
  lesson.quiz_answered = LESSON_QUIZ_SIZE
  lesson.complete = true
  active.value = undefined
  void nextTick(() => document.getElementById(`${id}-score-${lesson.id}`)?.focus())
}

watch(active, (lesson) => emit('active', !!lesson))
onMounted(load)
</script>

<template>
  <section class="quiz-directory">
    <h2><ListChecks :size="20" /><I18nText k="certification.lessonQuizzes" /></h2>
    <p
      v-if="loading"
      role="status"
    >
      <I18nText k="certification.loading" />
    </p>
    <div
      v-else-if="failed"
      class="course-panel notice"
      role="alert"
    >
      <I18nText k="certification.quizzesFailed" />
      <button
        class="outline-action"
        type="button"
        @click="load"
      >
        <RefreshCw :size="16" /><I18nText k="trainingCenter.retry" />
      </button>
    </div>
    <p
      v-else-if="!groups.length"
      class="course-panel"
    >
      <I18nText k="certification.quizzesEmpty" />
    </p>
    <template v-else>
      <article
        v-for="course in groups"
        :key="course.id"
        class="course-panel quiz-course"
      >
        <h3>
          <button
            type="button"
            class="course-toggle"
            :aria-expanded="expanded === course.id"
            :aria-controls="`${id}-lessons-${course.id}`"
            @click="toggleCourse(course.id)"
          >
            <ProgressRing :percent="Math.floor((course.done * 100) / course.lessons.length)" />
            <span class="title">
              <strong>{{ course.title }}</strong>
              <I18nText
                class="count"
                k="trainingCenter.progress"
                :params="{ done: course.done, total: course.lessons.length }"
              />
            </span>
            <ChevronDown :size="20" />
          </button>
        </h3>
        <div :id="`${id}-lessons-${course.id}`">
          <ol v-if="expanded === course.id">
            <li
              v-for="lesson in course.lessons"
              :key="lesson.id"
              :class="{ open: active === lesson }"
            >
              <div class="quiz-row">
                <div
                  :id="`${id}-title-${lesson.id}`"
                  class="title"
                >
                  <span v-if="lesson.lecture_title">{{ lesson.lecture_title }}</span>
                  <strong>{{ lesson.title }}</strong>
                </div>
                <span
                  v-if="lesson.quiz_score != null"
                  :id="`${id}-score-${lesson.id}`"
                  class="quiz-score"
                  role="status"
                  :aria-describedby="`${id}-title-${lesson.id}`"
                  tabindex="-1"
                >
                  <CheckCircle2 :size="18" />
                  <I18nText
                    k="certification.score"
                    :params="{ n: `${lesson.quiz_score} / ${LESSON_QUIZ_SIZE}` }"
                  />
                </span>
                <div
                  v-if="!lesson.video_complete"
                  class="row-actions locked"
                >
                  <span
                    v-if="lesson.quiz_score == null"
                    class="state"
                  >
                    <LockKeyhole :size="15" />
                    <I18nText k="trainingCenter.quiz.locked" />
                  </span>
                  <RouterLink
                    v-if="!checkingExam && lesson.has_video"
                    class="outline-action"
                    :aria-describedby="`${id}-title-${lesson.id}`"
                    :to="lessonLocation(lesson.id)"
                  >
                    <Play :size="16" />
                    <I18nText
                      :k="
                        lesson.credited_ms
                          ? 'trainingCenter.continue'
                          : 'trainingCenter.startLesson'
                      "
                    />
                  </RouterLink>
                  <I18nText
                    v-else-if="!lesson.has_video"
                    k="trainingCenter.noVideo"
                  />
                </div>
                <div
                  v-else-if="lesson.quiz_score == null"
                  class="row-actions"
                >
                  <I18nText
                    v-if="lesson.quiz_answered"
                    k="certification.quizAnswered"
                    :params="{ n: lesson.quiz_answered, total: LESSON_QUIZ_SIZE }"
                  />
                  <I18nText
                    v-else
                    k="trainingCenter.quiz.pending"
                  />
                  <button
                    type="button"
                    :class="active === lesson ? 'outline-action' : 'course-action'"
                    :aria-describedby="`${id}-title-${lesson.id}`"
                    :aria-expanded="active === lesson"
                    :disabled="checkingExam"
                    @click="active = active === lesson ? undefined : lesson"
                  >
                    <template v-if="active === lesson">
                      <X :size="16" /><I18nText k="common.close" />
                    </template>
                    <I18nText
                      v-else
                      :k="lesson.quiz_answered ? 'certification.resume' : 'certification.start'"
                    />
                  </button>
                </div>
              </div>
              <div
                v-if="active === lesson"
                class="inline-quiz"
              >
                <LessonQuiz
                  :lesson="lesson"
                  active
                  @answered="lesson.quiz_answered = $event"
                  @completed="complete(lesson, $event)"
                />
              </div>
            </li>
          </ol>
        </div>
      </article>
    </template>
  </section>
</template>

<style scoped>
.quiz-directory {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 14px;
}
.quiz-directory .quiz-course {
  padding: 0;
}
h2,
.course-toggle,
.quiz-row,
.row-actions,
.state,
.quiz-score {
  display: flex;
  align-items: center;
  gap: 10px;
}
.course-toggle {
  width: 100%;
  text-align: start;
  background: none;
  color: inherit;
  border-radius: 18px;
  border: 0;
  padding: 16px var(--inset);
  gap: 18px;
  font: inherit;
}
.course-toggle:hover {
  background: #f7faff;
}
.course-toggle[aria-expanded='true'] > svg {
  transform: rotate(180deg);
  color: var(--accent);
}
.course-toggle .tc-ring {
  width: 56px;
  font-size: 13px;
}
.title {
  flex: 1;
  display: grid;
  gap: 4px;
  min-width: 0;
}
.title > span {
  color: var(--muted);
  font-weight: 400;
  font-size: 13px;
}
.course-toggle strong {
  font-size: 17px;
}
ol {
  list-style: none;
  margin: 0;
  padding: 0 var(--inset);
}
li {
  border-top: 1px solid var(--line);
  padding-block: 14px;
}
.quiz-row,
.row-actions {
  flex-wrap: wrap;
  justify-content: space-between;
}
.quiz-row .title {
  flex: 1 1 220px;
}
.row-actions {
  color: var(--accent);
  gap: 14px;
}
.row-actions > :is(a, button) {
  min-width: 104px;
  text-decoration: none;
}
.locked {
  color: var(--muted);
}
.quiz-score {
  font-weight: 600;
  color: #137156;
  background: #ebf9f1;
  padding: 8px 14px;
  border-radius: 12px;
}
.open strong {
  color: var(--accent);
}
.inline-quiz {
  margin-top: 14px;
  max-width: 780px;
  margin-inline: auto;
  container-type: inline-size;
}
@container (max-width: 620px) {
  .row-actions {
    flex-basis: 100%;
  }
  .course-toggle {
    gap: 12px;
  }
}
</style>
