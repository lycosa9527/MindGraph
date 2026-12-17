<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import { onBeforeRouteLeave, useRouter } from 'vue-router'

import { useEventListener } from '@vueuse/core'

import { Plus } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import CourseDetailsForm from '@/components/trainingCenter/CourseDetailsForm.vue'
import CourseOutlineEditor from '@/components/trainingCenter/CourseOutlineEditor.vue'
import TrainingCenterAuthor from '@/components/trainingCenter/TrainingCenterAuthor.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import {
  type CenterCourse,
  type CenterProgram,
  fetchTrainingProgram,
} from '@/utils/trainingCenterApi'

const router = useRouter()
const { t } = useLanguage()
const program = ref<CenterProgram | null>(null)
const loading = ref(true)
const failed = ref(false)
const retry = ref<HTMLButtonElement>()
const retryId = ref('')
const saving = ref(false)
const editing = ref<'details' | 'outline' | 'lessons' | null>(null)
const courseId = ref('')
const creating = ref(false)
const selected = computed(() =>
  creating.value ? undefined : program.value?.courses.find((course) => course.id === courseId.value)
)
const local = computed(
  () =>
    !selected.value?.outline_revision &&
    !selected.value?.lessons.some((lesson) => lesson.playback === 'file')
)
// Planned videos belong in the outline, but have no persisted lesson to edit or delete.
const authorProgram = computed(() => {
  if (!program.value) return null
  return {
    ...program.value,
    courses: program.value.courses.map((course) => ({
      ...course,
      lessons: course.lessons.filter((lesson) => lesson.status !== 'planned'),
    })),
  }
})

onBeforeRouteLeave(() => {
  if (saving.value) return false
  if (!editing.value) return true
  return window.confirm(
    t(editing.value === 'outline' ? 'trainingCenter.leaveVideos' : 'trainingCenter.leaveCourse')
  )
})
useEventListener(window, 'beforeunload', (event) => {
  if (editing.value || saving.value) event.preventDefault()
})

function cancelCreation(): void {
  creating.value = false
  editing.value = null
}

function syncMetadata(details: Pick<CenterCourse, 'title' | 'summary'>): void {
  if (selected.value) Object.assign(selected.value, details)
}

async function load(id = courseId.value): Promise<void> {
  loading.value = true
  failed.value = false
  try {
    const result = await fetchTrainingProgram()
    if (!result.author) {
      program.value = null
      editing.value = null
      await router.replace('/certification/courses')
      return
    }
    program.value = result
    courseId.value =
      result.courses.find((course) => course.id === id)?.id ?? result.courses[0]?.id ?? ''
    creating.value = !courseId.value
    editing.value = null
  } catch {
    failed.value = true
    retryId.value = id
    void nextTick(() => retry.value?.focus())
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void load()
})
</script>

<template>
  <div class="min-h-0 flex-1">
    <div
      class="course-space"
      tabindex="0"
    >
      <div class="course-shell manage">
        <header>
          <h1><I18nText k="trainingCenter.manageTitle" /></h1>
          <template v-if="program && !creating">
            <select
              v-if="program.courses.length > 1"
              v-model="courseId"
              :aria-label="t('trainingCenter.pickCourse')"
              :disabled="!!editing || loading || saving || failed"
            >
              <option
                v-for="course in program.courses"
                :key="course.id"
                :value="course.id"
              >
                {{ course.title
                }}{{ course.status === 'draft' ? ` · ${t('trainingCenter.draftMark')}` : '' }}
              </option>
            </select>
            <button
              type="button"
              class="secondary"
              :disabled="!!editing || loading || saving || failed"
              @click="creating = true"
            >
              <Plus :size="16" /><I18nText k="trainingCenter.addCourse" />
            </button>
          </template>
        </header>
        <p
          v-if="loading && !program"
          role="status"
        >
          <I18nText k="certification.loading" />
        </p>
        <div
          v-if="failed"
          role="alert"
        >
          <p><I18nText k="trainingCenter.loadFailed" /></p>
          <button
            ref="retry"
            type="button"
            class="course-action"
            @click="load(retryId)"
          >
            <I18nText k="trainingCenter.retry" />
          </button>
        </div>
        <fieldset
          v-if="authorProgram"
          :disabled="loading || saving || failed"
          :aria-busy="loading || saving"
        >
          <CourseDetailsForm
            :key="`details:${selected?.id}`"
            :course="selected"
            :local="local"
            :can-cancel="!!authorProgram.courses.length"
            :disabled="!!editing && editing !== 'details'"
            @dirty="editing = $event ? 'details' : null"
            @busy="saving = $event"
            @cancel="cancelCreation"
            @metadata="syncMetadata"
            @saved="load"
          />
          <CourseOutlineEditor
            v-if="selected?.outline_revision"
            :key="`${selected.id}:${selected.outline_revision}`"
            :course="selected"
            :loading="loading || (!!editing && editing !== 'outline')"
            @dirty="editing = $event ? 'outline' : null"
            @busy="saving = $event"
            @reload="load"
          />
          <TrainingCenterAuthor
            v-if="selected"
            :key="`lessons:${selected.id}`"
            :program="authorProgram"
            :course-id="selected.id"
            :local="local"
            :disabled="!!editing && editing !== 'lessons'"
            @dirty="editing = $event ? 'lessons' : null"
            @busy="saving = $event"
            @saved="load"
          />
        </fieldset>
      </div>
    </div>
  </div>
</template>

<style scoped>
.manage,
.manage > fieldset,
.manage :deep(.form-panel) {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 20px;
}
.manage > fieldset,
.manage :deep(.form-panel) {
  border: 0;
  padding: 0;
  margin: 0;
  min-width: 0;
}
header,
.manage :deep(.form-actions),
.manage :deep(.form-heading) {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}
h1 {
  margin: 0;
  margin-inline-end: auto;
  font-size: 22px;
}
header select {
  max-width: min(100%, 320px);
}
.manage :deep(.form-panel) {
  padding: clamp(16px, 2.5cqi, 28px);
  min-width: 0;
}
.manage :deep(.form-heading) {
  margin: 0;
  font-size: 17px;
  gap: 8px;
}
.manage :deep(.form-heading svg) {
  color: var(--accent);
}
.manage :deep(.form-panel label) {
  display: grid;
  min-width: 0;
  gap: 7px;
  color: var(--muted);
  font-weight: 500;
}
.manage :deep(.form-panel :is(input, textarea, select)),
header select,
.manage :deep(.secondary) {
  box-sizing: border-box;
  min-width: 0;
  min-height: 42px;
  border-radius: 10px;
  background: white;
  padding: 9px 12px;
  border: 1px solid #cdd8e8;
  font: inherit;
  font-weight: 400;
  color: #152440;
}
.manage :deep(.form-panel :is(input, textarea, select)) {
  width: 100%;
}
.manage :deep(textarea) {
  resize: vertical;
}
.manage :deep(:is(input, textarea):focus-visible) {
  outline: 2px solid #4796fa;
  outline-offset: 2px;
}
.manage :deep(.secondary) {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
  font-weight: 600;
  color: var(--accent);
}
.manage :deep(.danger) {
  color: #b43722;
  margin-inline-start: auto;
}
.manage :deep(.secondary:enabled:hover) {
  border-color: currentColor;
}
.manage :deep(:is(button, input, select, textarea):disabled) {
  opacity: 0.55;
  cursor: not-allowed;
}
.manage :deep(.form-hint) {
  color: var(--muted);
  margin: 0;
  font-size: 13px;
}
@container (max-width: 560px) {
  h1,
  header select {
    flex-basis: 100%;
    max-width: 100%;
  }
}
</style>
