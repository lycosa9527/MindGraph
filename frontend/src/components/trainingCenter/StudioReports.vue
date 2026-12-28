<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import { ChevronDown } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { apiRequestJson } from '@/utils/apiClient'

interface CourseReport {
  id: string
  title: string
  participants: number
  completed: number
  lessons: { id: string; title: string; completed: number }[]
}

const { currentLanguage } = useLanguage()
const percent = computed(
  () => new Intl.NumberFormat(currentLanguage.value, { style: 'percent', maximumFractionDigits: 1 })
)
const courses = ref<CourseReport[]>()
const loading = ref(true)

async function load() {
  loading.value = true
  try {
    const report = await apiRequestJson<{ courses: CourseReport[] }>(
      '/api/certification/courses/studio/reports',
      { signal: AbortSignal.timeout(30000) }
    )
    courses.value = report.courses
  } catch {
    courses.value = undefined
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<template>
  <section
    class="reports"
    :aria-busy="loading"
  >
    <p><I18nText k="trainingCenter.desk.reportHint" /></p>
    <div
      v-if="loading"
      class="course-panel course-notice"
      role="status"
    >
      <I18nText k="certification.loading" />
    </div>
    <div
      v-else-if="!courses"
      class="course-panel course-notice"
      role="alert"
    >
      <I18nText k="trainingCenter.loadFailed" />
      <button
        type="button"
        class="course-action"
        @click="load"
      >
        <I18nText k="trainingCenter.retry" />
      </button>
    </div>
    <div
      v-else-if="!courses.length"
      class="course-panel course-notice"
      role="status"
    >
      <I18nText k="trainingCenter.desk.reportEmpty" />
    </div>
    <template v-else>
      <details
        v-for="course in courses"
        :key="course.id"
        class="course-panel"
      >
        <summary>
          <span class="title">
            <strong>{{ course.title }}</strong>
            <I18nText
              k="trainingCenter.lessonCount"
              :params="{ n: course.lessons.length }"
            />
          </span>
          <span class="metric">
            <I18nText k="trainingCenter.desk.participants" />
            <strong>{{ course.participants }}</strong>
          </span>
          <span class="metric">
            <I18nText k="trainingCenter.desk.completed" />
            <strong>{{ course.completed }}</strong>
          </span>
          <span class="metric">
            <I18nText k="trainingCenter.desk.completionRate" />
            <strong>{{
              course.participants ? percent.format(course.completed / course.participants) : '—'
            }}</strong>
          </span>
          <ChevronDown
            :size="20"
            aria-hidden="true"
          />
        </summary>
        <table v-if="course.lessons.length">
          <thead>
            <tr>
              <th scope="col"><I18nText k="trainingCenter.lessonTitle" /></th>
              <th scope="col"><I18nText k="trainingCenter.desk.lessonCompleted" /></th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="lesson in course.lessons"
              :key="lesson.id"
            >
              <th scope="row">{{ lesson.title }}</th>
              <td>{{ lesson.completed }}</td>
            </tr>
          </tbody>
        </table>
        <div
          v-else
          class="course-notice"
        >
          <I18nText k="trainingCenter.lessonsEmpty" />
        </div>
      </details>
    </template>
  </section>
</template>

<style scoped>
.reports {
  display: grid;
  gap: 14px;
  font-variant-numeric: tabular-nums;
}
p {
  margin: 0;
  color: var(--muted);
}
summary {
  display: grid;
  grid-template-columns: minmax(0, 2fr) repeat(3, minmax(0, 1fr)) auto;
  gap: 16px;
  align-items: center;
  border-radius: 18px;
  padding: 18px 22px;
  color: var(--muted);
  cursor: pointer;
}
summary::-webkit-details-marker {
  display: none;
}
summary:hover {
  background: #f8faff;
}
.metric,
.title {
  display: grid;
  gap: 4px;
}
.metric strong {
  color: var(--accent);
  font-size: 20px;
}
.title strong {
  color: #152440;
  font-size: 16px;
}
details[open] svg {
  transform: rotate(180deg);
}
table {
  width: 100%;
  table-layout: fixed;
  border-collapse: collapse;
}
th,
td {
  border-top: 1px solid var(--line);
  padding: 12px 22px;
  text-align: start;
  font-weight: 400;
}
thead th {
  background: #f5f7fb;
  color: var(--muted);
  font-weight: 600;
}
th:last-child,
td {
  width: 38%;
  text-align: end;
}
@container (max-width: 680px) {
  summary {
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 12px;
    padding: 16px;
  }
  .title {
    grid-column: 1 / -1;
    padding-inline-end: 30px;
    grid-row: 1;
  }
  summary svg {
    grid-column: 3;
    grid-row: 1;
    justify-self: end;
  }
  .metric {
    align-self: stretch;
    align-content: space-between;
  }
  th,
  td {
    padding: 10px 14px;
  }
}
</style>
