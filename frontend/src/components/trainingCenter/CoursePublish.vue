<script setup lang="ts">
import { computed, ref, watch } from 'vue'

import { Eye, ListVideo } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import { includedLessons } from '@/utils/studioDesk'
import {
  type CenterCourse,
  type CenterLesson,
  updateTrainingCourse,
} from '@/utils/trainingCenterApi'
import { videoTime } from '@/utils/trainingCenterProgress'

const props = defineProps<{
  course: CenterCourse
  watchPercent: number
  pending: number
}>()
const emit = defineEmits<{ busy: [value: boolean]; reload: []; preview: [lesson: CenterLesson] }>()
const { t } = useLanguage()
const notify = useNotifications()
const problem = ref('')
const busy = ref(false)
const lessons = computed(() => includedLessons(props.course))
const duration = computed(() => lessons.value.reduce((sum, lesson) => sum + lesson.duration_ms, 0))
const published = computed(() => props.course.status === 'published')
const canChange = computed(
  () =>
    !busy.value &&
    problem.value !== 'trainingCenter.desk.conflict' &&
    (published.value || lessons.value.length > 0)
)
const impact = computed(() =>
  published.value ? 'trainingCenter.desk.withdraw' : 'trainingCenter.desk.impact'
)
watch(
  () => props.course,
  () => {
    problem.value = ''
  }
)

async function changeVisibility() {
  if (!canChange.value) return
  const course = props.course
  const message = [
    `${t(published.value ? 'trainingCenter.draft' : 'trainingCenter.publish')} · ${course.title}`,
    t('trainingCenter.lessonCount', { n: lessons.value.length }),
    t(impact.value),
  ]
  if (course.outline_revision && published.value) message.push(t('trainingCenter.desk.examWarning'))
  if (!window.confirm(message.join('\n'))) return
  problem.value = ''
  busy.value = true
  emit('busy', true)
  try {
    await updateTrainingCourse(course.id, {
      title: course.title,
      summary: course.summary,
      sort_order: course.sort_order,
      edit_revision: course.edit_revision,
      status: published.value ? 'draft' : 'published',
    })
    notify.successKey('trainingCenter.saved')
    emit('reload')
  } catch (error) {
    problem.value =
      error instanceof Error && error.message === 'conflict'
        ? 'trainingCenter.desk.conflict'
        : 'training.builder.saveFailed'
  } finally {
    busy.value = false
    emit('busy', false)
  }
}
</script>

<template>
  <section class="publication">
    <div class="course-panel syllabus">
      <h2 class="form-heading"><Eye :size="18" /><I18nText k="trainingCenter.desk.preview" /></h2>
      <img
        v-if="course.cover_url"
        :src="course.cover_url"
        alt=""
      />
      <h3>{{ course.title }}</h3>
      <p
        v-if="course.summary"
        class="copy"
      >
        {{ course.summary }}
      </p>
      <div class="form-actions">
        <ListVideo :size="17" /><I18nText
          k="trainingCenter.lessonCount"
          :params="{ n: lessons.length }"
        /><span dir="ltr">{{ videoTime(duration) }}</span>
      </div>
      <template
        v-for="(lesson, index) in lessons"
        :key="lesson.id"
      >
        <h4
          v-if="lesson.lecture_title && lessons[index - 1]?.lecture_title !== lesson.lecture_title"
        >
          {{ lesson.lecture_title }}
        </h4>
        <div class="row">
          <span>{{ lesson.title }}</span>
          <div class="form-actions">
            <span dir="ltr">{{ videoTime(lesson.duration_ms) }}</span>
            <button
              v-if="lesson.playback === 'file'"
              type="button"
              class="secondary"
              @click="emit('preview', lesson)"
            >
              <I18nText k="trainingCenter.library.preview" />
            </button>
          </div>
        </div>
      </template>
      <p v-if="!lessons.length"><I18nText k="trainingCenter.studio.emptyDraft" /></p>
      <p v-if="pending">
        <I18nText
          k="trainingCenter.desk.excluded"
          :params="{ n: pending }"
        />
      </p>
    </div>
    <div class="course-panel decision">
      <h2 class="form-heading">
        <I18nText :k="published ? 'trainingCenter.published' : 'trainingCenter.draftMark'" />
      </h2>
      <p v-if="lessons.length">
        <I18nText
          v-if="lessons.some((lesson) => lesson.playback === 'file')"
          k="trainingCenter.desk.sharedRules"
        />
        <I18nText
          v-else
          k="trainingCenter.desk.vodRules"
          :params="{ percent: watchPercent }"
        />
      </p>
      <p class="impact"><I18nText :k="impact" /></p>
      <p v-if="course.outline_revision && published">
        <I18nText k="trainingCenter.desk.examWarning" />
      </p>
      <div
        v-if="problem"
        role="alert"
      >
        <I18nText :k="problem" />
        <button
          type="button"
          class="secondary"
          @click="emit('reload')"
        >
          <I18nText k="trainingCenter.reloadVideos" />
        </button>
      </div>
      <button
        type="button"
        class="publish"
        :class="published ? 'secondary' : 'course-action'"
        :disabled="!canChange"
        @click="changeVisibility"
      >
        <I18nText :k="published ? 'trainingCenter.draft' : 'trainingCenter.publish'" />
      </button>
    </div>
  </section>
</template>

<style scoped>
.publication {
  display: grid;
  grid-template-columns: minmax(0, 1.6fr) minmax(300px, 1fr);
  align-items: start;
  gap: 20px;
}
.course-panel {
  padding: clamp(18px, 2.5cqi, 28px);
}
.syllabus img {
  width: min(100%, 360px);
  aspect-ratio: 16/9;
  object-fit: cover;
  border-radius: 12px;
  margin-top: 18px;
}
h3 {
  font-size: 19px;
  margin: 18px 0 8px;
}
h4 {
  margin: 20px 0 6px;
}
.copy {
  white-space: pre-wrap;
  color: var(--muted);
}
.form-actions {
  margin: 16px 0;
  color: var(--muted);
}
.row {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  padding: 12px 0;
  border-top: 1px solid var(--line);
}
.impact {
  background: #fff6e5;
  border-radius: 10px;
  padding: 14px;
  color: #764912;
}
[role='alert'] {
  color: #a33121;
  margin-bottom: 12px;
  display: grid;
  gap: 12px;
}
.publish {
  width: 100%;
}
@container (max-width:720px) {
  .publication {
    grid-template-columns: 1fr;
  }
}
</style>
