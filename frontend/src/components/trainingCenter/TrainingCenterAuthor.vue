<script setup lang="ts">
import { ref } from 'vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import {
  type CenterProgram,
  createTrainingCourse,
  createTrainingLesson,
  deleteTrainingCourse,
  deleteTrainingLesson,
  saveTrainingChapters,
  saveTrainingSettings,
  updateTrainingCourse,
} from '@/utils/trainingCenterApi'
import { formatChapterLines, parseChapterLines } from '@/utils/trainingCenterChapters'

const props = defineProps<{
  program: CenterProgram
}>()

const emit = defineEmits<{
  saved: []
}>()

const { t } = useLanguage()
const notify = useNotifications()
const courseTitle = ref('')
const courseSummary = ref('')
const lessonCourseId = ref('')
const lessonTitle = ref('')
const vodMediaId = ref('')
const durationMinutes = ref(0)
const chapterLessonId = ref('')
const chapterText = ref('')
const certificateTitle = ref(props.program.settings?.certificate_title ?? '')
const issuerName = ref(props.program.settings?.issuer_name ?? '')
const watchPercent = ref(props.program.settings?.watch_percent ?? props.program.watch_percent)
const busy = ref(false)

function fail(error: unknown): void {
  const code = error instanceof Error ? error.message : ''
  if (code === 'bad_chapters') {
    notify.errorKey('trainingCenter.chapterHint')
    return
  }
  notify.errorKey('trainingCenter.loadFailed')
}

async function run(task: () => Promise<unknown>): Promise<void> {
  busy.value = true
  try {
    await task()
    notify.successKey('trainingCenter.saved')
    emit('saved')
  } catch (error) {
    fail(error)
  } finally {
    busy.value = false
  }
}

function addCourse(): void {
  void run(() =>
    createTrainingCourse({
      title: courseTitle.value,
      summary: courseSummary.value,
      status: 'draft',
    })
  )
}

function publish(
  courseId: string,
  title: string,
  summary: string,
  status: string,
  sortOrder: number
): void {
  const next = status === 'published' ? 'draft' : 'published'
  void run(() =>
    updateTrainingCourse(courseId, { title, summary, status: next, sort_order: sortOrder })
  )
}

function removeCourse(courseId: string): void {
  if (!window.confirm(t('trainingCenter.delete'))) return
  void run(() => deleteTrainingCourse(courseId))
}

function removeLesson(lessonId: string): void {
  if (!window.confirm(t('trainingCenter.deleteLesson'))) return
  void run(() => deleteTrainingLesson(lessonId))
}

function addLesson(): void {
  void run(() =>
    createTrainingLesson({
      course_id: lessonCourseId.value,
      title: lessonTitle.value,
      vod_media_id: vodMediaId.value.trim(),
      duration_ms: Math.max(0, Math.round(durationMinutes.value * 60 * 1000)),
      status: 'published',
    })
  )
}

function loadChapters(): void {
  const lesson = props.program.courses
    .flatMap((course) => course.lessons)
    .find((item) => item.id === chapterLessonId.value)
  chapterText.value = lesson ? formatChapterLines(lesson.chapters) : ''
}

function saveChapters(): void {
  const chapters = parseChapterLines(chapterText.value)
  if (chapters == null) {
    notify.errorKey('trainingCenter.chapterHint')
    return
  }
  void run(() => saveTrainingChapters(chapterLessonId.value, chapters))
}

function saveSettings(): void {
  void run(() =>
    saveTrainingSettings({
      certificate_title: certificateTitle.value,
      issuer_name: issuerName.value,
      watch_percent: watchPercent.value,
    })
  )
}
</script>

<template>
  <section class="center-author">
    <h2><I18nText k="trainingCenter.authorTitle" /></h2>

    <form @submit.prevent="addCourse">
      <label>
        <I18nText k="trainingCenter.courseTitle" />
        <input
          v-model="courseTitle"
          type="text"
          required
        />
      </label>
      <label>
        <I18nText k="trainingCenter.courseSummary" />
        <input
          v-model="courseSummary"
          type="text"
        />
      </label>
      <button
        type="submit"
        :disabled="busy"
      >
        <I18nText k="trainingCenter.addCourse" />
      </button>
    </form>

    <ul>
      <li
        v-for="course in program.courses"
        :key="course.id"
      >
        <span>{{ course.title }}</span>
        <button
          type="button"
          :disabled="busy"
          @click="
            publish(course.id, course.title, course.summary, course.status, course.sort_order)
          "
        >
          <I18nText
            :k="course.status === 'published' ? 'trainingCenter.draft' : 'trainingCenter.publish'"
          />
        </button>
        <button
          type="button"
          :disabled="busy"
          @click="removeCourse(course.id)"
        >
          <I18nText k="trainingCenter.remove" />
        </button>
        <ul>
          <li
            v-for="lesson in course.lessons"
            :key="lesson.id"
          >
            <span>{{ lesson.title }}</span>
            <button
              type="button"
              :disabled="busy"
              @click="removeLesson(lesson.id)"
            >
              <I18nText k="trainingCenter.remove" />
            </button>
          </li>
        </ul>
      </li>
    </ul>

    <form @submit.prevent="addLesson">
      <label>
        <I18nText k="trainingCenter.courseTitle" />
        <select
          v-model="lessonCourseId"
          required
        >
          <option
            v-for="course in program.courses"
            :key="course.id"
            :value="course.id"
          >
            {{ course.title }}
          </option>
        </select>
      </label>
      <label>
        <I18nText k="trainingCenter.lessonTitle" />
        <input
          v-model="lessonTitle"
          type="text"
          required
        />
      </label>
      <label>
        <I18nText k="trainingCenter.vodMediaId" />
        <input
          v-model="vodMediaId"
          type="text"
        />
      </label>
      <label>
        <I18nText k="trainingCenter.durationMinutes" />
        <input
          v-model.number="durationMinutes"
          type="number"
          min="0"
          step="1"
        />
      </label>
      <button
        type="submit"
        :disabled="busy"
      >
        <I18nText k="trainingCenter.addLesson" />
      </button>
    </form>

    <form @submit.prevent="saveChapters">
      <label>
        <I18nText k="trainingCenter.chapterLines" />
        <select
          v-model="chapterLessonId"
          required
          @change="loadChapters"
        >
          <option
            v-for="lesson in program.courses.flatMap((course) => course.lessons)"
            :key="lesson.id"
            :value="lesson.id"
          >
            {{ lesson.title }}
          </option>
        </select>
      </label>
      <p><I18nText k="trainingCenter.chapterHint" /></p>
      <textarea
        v-model="chapterText"
        rows="6"
      />
      <button
        type="submit"
        :disabled="busy || !chapterLessonId"
      >
        <I18nText k="trainingCenter.saveChapters" />
      </button>
    </form>

    <form @submit.prevent="saveSettings">
      <h3><I18nText k="trainingCenter.settingsTitle" /></h3>
      <label>
        <I18nText k="trainingCenter.certificateName" />
        <input
          v-model="certificateTitle"
          type="text"
          required
        />
      </label>
      <label>
        <I18nText k="trainingCenter.issuer" />
        <input
          v-model="issuerName"
          type="text"
          required
        />
      </label>
      <label>
        <I18nText k="trainingCenter.watchPercent" />
        <input
          v-model.number="watchPercent"
          type="number"
          min="50"
          max="100"
          required
        />
      </label>
      <button
        type="submit"
        :disabled="busy"
      >
        <I18nText k="trainingCenter.save" />
      </button>
    </form>
  </section>
</template>

<style scoped>
.center-author {
  margin-top: 32px;
  max-width: 40rem;
}

.center-author form {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin: 16px 0;
}

.center-author label {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.center-author input,
.center-author select,
.center-author textarea {
  font: inherit;
  padding: 6px 8px;
}

.center-author ul {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.center-author li {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}

.center-author li ul {
  flex-basis: 100%;
  margin: 0;
  padding-left: 16px;
}
</style>
