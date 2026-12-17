<script setup lang="ts">
import { computed, ref } from 'vue'
import { RouterLink } from 'vue-router'

import { ArrowUpRight, Award, BookOpen, Clock3, History, Play } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import CourseSyllabus from '@/components/trainingCenter/CourseSyllabus.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { formatInBeijing } from '@/utils/beijingClock'
import type { CenterActivity, CenterCourse } from '@/utils/trainingCenterApi'
import {
  bookmark,
  courseMinutes,
  courseStarted,
  quizPending,
  resumeLesson,
  videoTime,
} from '@/utils/trainingCenterProgress'

const props = defineProps<{
  courses: CenterCourse[]
  selected: CenterCourse
  history: CenterActivity[] | null
  historyLoading: boolean
}>()
const emit = defineEmits<{
  choose: [courseId: string]
  open: [lessonId: string]
  retryHistory: []
}>()

const { currentLanguage, t } = useLanguage()
const brokenCover = ref('')
const next = computed(() => resumeLesson(props.selected))
// Older history may record video coverage as completion, before a quiz was required.
const recent = computed(() =>
  props.history?.flatMap((entry) => {
    const course = props.courses.find((item) => item.id === entry.course_id)
    const lesson = course?.lessons.find((item) => item.id === entry.lesson_id)
    if (!lesson?.has_video) return []
    let label = `trainingCenter.activity.${entry.kind}`
    if (entry.kind === 'completed' && lesson.quiz_required && !lesson.complete) {
      label = quizPending(lesson) ? 'trainingCenter.quiz.pending' : 'trainingCenter.inProgress'
    }
    return [{ ...entry, label }]
  })
)
const runtime = computed(() =>
  props.selected.lessons.reduce((sum, item) => sum + item.duration_ms, 0)
)
const destination = computed(() => {
  if (!next.value) return ''
  const number = props.selected.lessons.indexOf(next.value) + 1
  const title = t('trainingCenter.lessonNumber', { n: number })
  if (quizPending(next.value)) return `${title} · ${t('trainingCenter.quiz.pending')}`
  const time = bookmark(next.value)
  return time ? `${title} · ${videoTime(time)}` : title
})
const action = computed(() => {
  if (next.value?.complete) return 'trainingCenter.review'
  return courseStarted(props.selected) ? 'trainingCenter.continue' : 'trainingCenter.startLesson'
})

function changeCourse(event: Event): void {
  if (event.target instanceof HTMLSelectElement) emit('choose', event.target.value)
}

function activityTime(date: string): string {
  return formatInBeijing(date, currentLanguage.value, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}
</script>

<template>
  <header class="landing-head">
    <h1><I18nText k="trainingCenter.coursesTitle" /></h1>
    <select
      v-if="courses.length > 1"
      :value="selected.id"
      :aria-label="t('trainingCenter.pickCourse')"
      @change="changeCourse"
    >
      <option
        v-for="course in courses"
        :key="course.id"
        :value="course.id"
      >
        {{ course.title
        }}{{ course.status !== 'published' ? ` · ${t('trainingCenter.draftMark')}` : '' }}
      </option>
    </select>
  </header>

  <section class="feature course-panel">
    <div class="feature-copy">
      <div class="facts">
        <BookOpen :size="16" />
        <I18nText
          k="trainingCenter.lessonCount"
          :params="{ n: selected.lessons.length }"
        />
        <template v-if="runtime > 0">
          <Clock3 :size="16" />
          <span
            v-if="runtime < 60000 || selected.lessons.some((item) => item.lecture_title)"
            dir="ltr"
            >{{ videoTime(runtime) }}</span
          >
          <I18nText
            v-else
            k="trainingCenter.minutesTotal"
            :params="{ n: courseMinutes(selected) }"
          />
        </template>
        <I18nText
          v-if="selected.status !== 'published'"
          k="trainingCenter.draftMark"
        />
      </div>
      <h2>{{ selected.title }}</h2>
      <p v-if="selected.summary">{{ selected.summary }}</p>
      <button
        v-if="next"
        class="course-action"
        type="button"
        :title="next.title"
        @click="emit('open', next.id)"
      >
        <Play
          :size="16"
          fill="currentColor"
        />
        <I18nText :k="action" />
        <span class="destination">{{ destination }}</span>
      </button>
      <p
        v-else-if="selected.lessons.length"
        class="unavailable"
      >
        <I18nText
          :k="
            selected.lessons.every((lesson) => lesson.status === 'planned')
              ? 'trainingCenter.planned'
              : 'trainingCenter.noVideo'
          "
        />
      </p>
    </div>
    <div
      class="art"
      aria-hidden="true"
    >
      <img
        v-if="selected.cover_url && brokenCover !== selected.cover_url"
        :src="selected.cover_url"
        alt=""
        @error="brokenCover = selected.cover_url"
      />
      <svg
        v-else
        viewBox="0 0 400 225"
        fill="none"
      >
        <g
          stroke="#a3dfff"
          stroke-width="2"
        >
          <path
            d="M-10 60H70Q90 60 90 80V96Q90 112 114 112H200M85 172H116Q134 172 134 150V132Q134 112 160 112"
          />
          <path
            d="M200 112H236Q260 112 260 88V65Q260 41 282 41H315M219 112H282Q303 112 303 136V146Q303 166 326 166H410M296 118L346 88"
          />
          <circle
            cx="200"
            cy="112"
            r="64"
            stroke-opacity=".24"
          />
          <circle
            cx="200"
            cy="112"
            r="98"
            stroke-opacity=".14"
          />
        </g>
        <g fill="#99eff3">
          <circle
            cx="90"
            cy="81"
            r="7"
          />
          <circle
            cx="84"
            cy="172"
            r="13"
          />
          <circle
            cx="315"
            cy="41"
            r="10"
          />
          <circle
            cx="346"
            cy="88"
            r="6"
          />
          <circle
            cx="303"
            cy="140"
            r="8"
          />
        </g>
        <circle
          cx="200"
          cy="112"
          r="42"
          fill="#fff"
        />
        <path
          d="M176 106L200 94L224 106L200 118Z M184 114V124Q200 136 216 124V114L200 122Z"
          fill="#215ad9"
        />
      </svg>
    </div>
  </section>

  <div class="overview">
    <CourseSyllabus
      :lessons="selected.lessons"
      :highlight="next?.id"
      @open="emit('open', $event)"
    />
    <aside>
      <section class="course-panel activity">
        <h2><History :size="19" /><I18nText k="trainingCenter.recent" /></h2>
        <p
          v-if="historyLoading"
          role="status"
        >
          <I18nText k="certification.loading" />
        </p>
        <button
          v-else-if="!recent"
          type="button"
          class="retry"
          @click="emit('retryHistory')"
        >
          <I18nText k="trainingCenter.retry" />
        </button>
        <p v-else-if="!recent.length"><I18nText k="trainingCenter.historyEmpty" /></p>
        <ol v-else>
          <li
            v-for="item in recent"
            :key="`${item.lesson_id}:${item.kind}:${item.occurred_at}`"
          >
            <button
              type="button"
              @click="emit('open', item.lesson_id)"
            >
              <span class="event">
                <I18nText :k="item.label" />
                <time :datetime="item.occurred_at">{{ activityTime(item.occurred_at) }}</time>
              </span>
              <span
                v-if="courses.length > 1"
                class="activity-course"
                >{{ item.course_title }}</span
              >
              {{ item.lesson_title }}
            </button>
          </li>
        </ol>
      </section>
      <RouterLink
        class="course-panel certificate"
        to="/certification/certificate"
      >
        <Award :size="21" />
        <I18nText k="trainingCenter.programCertificate" />
        <ArrowUpRight :size="18" />
      </RouterLink>
    </aside>
  </div>
</template>

<style scoped>
.landing-head,
.facts,
.event,
.activity h2,
.certificate {
  display: flex;
  align-items: center;
  gap: 10px;
}
.landing-head,
.event {
  justify-content: space-between;
}
.landing-head {
  margin-bottom: 20px;
  flex-wrap: wrap;
}
.landing-head h1 {
  margin: 0;
  font-size: 22px;
}
.landing-head select {
  min-width: 0;
  max-width: min(100%, 320px);
  background: white;
  border: 1px solid var(--line);
  border-radius: 10px;
  padding: 9px 12px;
  color: inherit;
  font: inherit;
}
.feature {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 38%;
  align-items: center;
  gap: 24px;
  padding: clamp(20px, 3cqi, 38px);
}
.feature h2 {
  margin: 14px 0;
  font-size: clamp(24px, 3cqi, 36px);
  letter-spacing: -0.035em;
  line-height: 1.24;
}
.facts {
  color: var(--accent);
  font-weight: 600;
  flex-wrap: wrap;
  gap: 8px;
}
.facts svg + span + svg {
  margin-inline-start: 12px;
}
p {
  color: var(--muted);
  line-height: 1.7;
  margin: 0;
  white-space: pre-line;
}
.feature .course-action,
.unavailable {
  margin-top: 22px;
  max-width: 100%;
  flex-wrap: wrap;
}
.destination {
  padding-inline-start: 12px;
  border-inline-start: 1px solid #ffffff60;
  font-size: 13px;
}
.art {
  aspect-ratio: 16/9;
  overflow: hidden;
  border-radius: 14px;
  background:
    radial-gradient(ellipse at 10% 0%, #3779ee, transparent 80%),
    linear-gradient(125deg, #103794, #152354);
}
.art img,
.art svg {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.overview {
  display: grid;
  grid-template-columns: minmax(0, 1fr) clamp(280px, 29%, 360px);
  align-items: start;
  gap: 22px;
  margin-top: 22px;
}
.activity,
.certificate {
  padding: 20px;
}
.activity h2 {
  font-size: 17px;
  margin: 0 0 12px;
}
.activity ol {
  list-style: none;
  padding: 0;
  margin: 0;
}
.activity li + li {
  border-top: 1px solid var(--line);
}
.activity button {
  width: 100%;
  padding: 12px 0;
  color: inherit;
  background: transparent;
  border: 0;
  text-align: start;
  font: inherit;
  overflow-wrap: anywhere;
}
.activity li:last-child button {
  padding-bottom: 0;
}
.event {
  margin-bottom: 5px;
  font-size: 12px;
  color: var(--accent);
  flex-wrap: wrap;
}
time,
.activity-course {
  color: var(--muted);
  font-size: 12px;
}
.activity-course {
  display: block;
}
.activity button:hover,
.activity .retry,
.certificate {
  color: var(--accent);
}
.certificate {
  text-decoration: none;
  margin-top: 16px;
  font-weight: 600;
}
.certificate:hover {
  border-color: var(--accent);
}
.certificate svg:last-child {
  margin-inline-start: auto;
}
@container (max-width: 760px) {
  .overview,
  .feature {
    grid-template-columns: minmax(0, 1fr);
    gap: 16px;
  }
  .art {
    order: -1;
    width: min(100%, 420px);
    justify-self: center;
  }
}
@container (max-width: 480px) {
  .landing-head select,
  .feature .course-action {
    width: 100%;
    max-width: none;
  }
  .feature {
    padding: 16px;
  }
  .feature h2 {
    margin: 10px 0;
  }
}
</style>
