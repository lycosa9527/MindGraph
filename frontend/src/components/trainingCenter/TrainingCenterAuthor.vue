<script setup lang="ts">
import { computed, ref, watch } from 'vue'

import { ListVideo, Plus, Save, Trash2, Video } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import {
  type CenterCourse,
  createTrainingLesson,
  deleteTrainingLesson,
  saveTrainingChapters,
} from '@/utils/trainingCenterApi'
import { formatChapterLines, parseChapterLines } from '@/utils/trainingCenterChapters'

const props = defineProps<{
  course: CenterCourse
  initialLessonId?: string
  local: boolean
  vodBlocked: boolean
}>()

const emit = defineEmits<{
  saved: []
  dirty: [value: boolean]
  busy: [value: boolean]
}>()

const { t } = useLanguage()
const notify = useNotifications()
// Planned outline entries have no persisted lesson for markers or deletion.
const lessons = computed(() => props.course.lessons.filter((lesson) => lesson.status !== 'planned'))
const lessonTitle = ref('')
const vodMediaId = ref('')
const durationMinutes = ref(0)
const chapterLessonId = ref(props.initialLessonId ?? '')
const chapterText = ref('')
const busy = ref(false)
const lessonDirty = computed(
  () => !!(lessonTitle.value || vodMediaId.value || durationMinutes.value)
)
const canPublish = computed(
  () => !props.vodBlocked && !!lessonTitle.value.trim() && !!vodMediaId.value.trim()
)
const selected = computed(() => lessons.value.find((item) => item.id === chapterLessonId.value))
const savedChapters = computed(() => formatChapterLines(selected.value?.chapters ?? []))
const chaptersDirty = computed(() => chapterText.value !== savedChapters.value)
const chapters = computed(() => parseChapterLines(chapterText.value))

watch(
  lessons,
  (rows) => {
    if (!selected.value) chapterLessonId.value = rows[0]?.id ?? ''
    chapterText.value = savedChapters.value
  },
  { immediate: true }
)
watch(chapterLessonId, () => {
  chapterText.value = savedChapters.value
})
watch(
  () => lessonDirty.value || chaptersDirty.value,
  (value) => emit('dirty', value)
)

function fail(error: unknown): void {
  const code = error instanceof Error ? error.message : ''
  if (code === 'bad_chapters') {
    notify.errorKey('trainingCenter.chapterHint')
    return
  }
  notify.errorKey('training.builder.saveFailed')
}

async function run(task: () => Promise<unknown>): Promise<void> {
  if (busy.value) return
  busy.value = true
  emit('busy', true)
  try {
    await task()
    notify.successKey('trainingCenter.saved')
    emit('saved')
  } catch (error) {
    fail(error)
  } finally {
    busy.value = false
    emit('busy', false)
  }
}

function removeLesson(): void {
  const lesson = selected.value
  if (!props.local || !lesson || chaptersDirty.value) return
  if (!window.confirm(t('trainingCenter.deleteLesson'))) return
  void run(() => deleteTrainingLesson(lesson.id))
}

function clearLesson(): void {
  lessonTitle.value = ''
  vodMediaId.value = ''
  durationMinutes.value = 0
}

function addLesson(): void {
  if (!props.local || !canPublish.value || chaptersDirty.value) return
  if (props.course.status === 'published' && !window.confirm(t('trainingCenter.desk.liveRelease')))
    return
  void run(async () => {
    const lesson = await createTrainingLesson({
      course_id: props.course.id,
      title: lessonTitle.value.trim(),
      vod_media_id: vodMediaId.value.trim(),
      duration_ms: Math.max(0, Math.round(durationMinutes.value * 60 * 1000)),
      status: 'published',
    })
    clearLesson()
    chapterLessonId.value = lesson.id
  })
}

function saveChapters(): void {
  const lesson = selected.value
  const rows = chapters.value
  if (!lesson || !rows || !chaptersDirty.value || lessonDirty.value) return
  void run(() => saveTrainingChapters(lesson.id, rows))
}
</script>

<template>
  <section
    v-if="local || lessons.length"
    class="lessons"
    :class="{ split: local && lessons.length }"
  >
    <form
      v-if="local"
      class="course-panel add-lesson"
      @submit.prevent="addLesson"
    >
      <fieldset
        class="form-panel"
        :disabled="busy || chaptersDirty"
      >
        <h2 class="form-heading"><Video :size="19" /><I18nText k="trainingCenter.addLesson" /></h2>
        <label>
          <I18nText k="trainingCenter.lessonTitle" />
          <input
            v-model="lessonTitle"
            type="text"
            maxlength="200"
            required
          />
        </label>
        <label>
          <I18nText k="trainingCenter.vodMediaId" />
          <input
            v-model="vodMediaId"
            type="text"
            maxlength="128"
            required
          />
        </label>
        <label>
          <I18nText k="trainingCenter.durationMinutes" />
          <input
            v-model.number="durationMinutes"
            type="number"
            min="0"
            max="480"
            step="1"
          />
        </label>
        <div class="form-actions">
          <button
            type="submit"
            class="course-action"
            :disabled="!canPublish"
          >
            <Plus :size="16" /><I18nText k="trainingCenter.addLesson" />
          </button>
          <button
            v-if="lessonDirty"
            class="secondary"
            type="button"
            @click="clearLesson"
          >
            <I18nText k="common.cancel" />
          </button>
        </div>
      </fieldset>
    </form>

    <form
      v-if="lessons.length"
      class="course-panel chapters"
      @submit.prevent="saveChapters"
    >
      <fieldset
        class="form-panel"
        :disabled="busy || lessonDirty"
      >
        <h2 class="form-heading">
          <ListVideo :size="19" /><I18nText k="trainingCenter.chapterLines" />
        </h2>
        <label>
          <I18nText k="trainingCenter.lessonTitle" />
          <select
            v-model="chapterLessonId"
            required
            :disabled="chaptersDirty"
          >
            <option
              v-for="lesson in lessons"
              :key="lesson.id"
              :value="lesson.id"
            >
              {{ lesson.lecture_title ? `${lesson.lecture_title} · ` : '' }}{{ lesson.title }}
            </option>
          </select>
        </label>
        <div>
          <textarea
            v-model="chapterText"
            rows="5"
            :aria-label="t('trainingCenter.chapterLines')"
            aria-describedby="chapter-hint"
            :aria-invalid="!chapters"
          />
          <p
            id="chapter-hint"
            class="form-hint"
          >
            <I18nText k="trainingCenter.chapterHint" />
          </p>
        </div>
        <div class="form-actions">
          <button
            type="submit"
            class="course-action"
            :disabled="!chaptersDirty || !chapters"
          >
            <Save :size="16" /><I18nText k="trainingCenter.saveChapters" />
          </button>
          <button
            v-if="chaptersDirty"
            type="button"
            class="secondary"
            @click="chapterText = savedChapters"
          >
            <I18nText k="common.cancel" />
          </button>
          <button
            v-if="local && selected"
            type="button"
            class="secondary danger"
            :aria-label="`${t('trainingCenter.remove')} · ${selected.title}`"
            :disabled="chaptersDirty"
            @click="removeLesson"
          >
            <Trash2 :size="16" /><I18nText k="trainingCenter.remove" />
          </button>
        </div>
      </fieldset>
    </form>
  </section>
</template>

<style scoped>
.lessons {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 20px;
}
.chapters textarea[aria-invalid='true'] {
  border-color: #b43722;
}
.chapters textarea[aria-invalid='true'] + p {
  color: #b43722;
}
@container (min-width: 820px) {
  .split {
    grid-template-columns: minmax(0, 2fr) minmax(0, 3fr);
  }
  .lessons:not(.split) .add-lesson .form-panel {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
  .form-heading,
  .form-actions {
    grid-column: 1 / -1;
  }
}
</style>
