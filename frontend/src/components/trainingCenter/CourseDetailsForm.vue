<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'

import { BookOpen, ImagePlus, Plus, Save, Trash2 } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import {
  type CenterCourse,
  createTrainingCourse,
  deleteTrainingCourse,
  updateTrainingCourse,
  uploadTrainingCourseCover,
} from '@/utils/trainingCenterApi'

const props = defineProps<{
  course?: CenterCourse
  local: boolean
  pending: boolean
}>()

const emit = defineEmits<{
  saved: [id?: string]
  metadata: [details: Pick<CenterCourse, 'title' | 'summary' | 'edit_revision'>]
  cancel: []
  dirty: [value: boolean]
  busy: [value: boolean]
}>()

const notify = useNotifications()
const { t } = useLanguage()
const title = ref('')
const summary = ref('')
const file = ref<File | null>(null)
const coverInput = ref<HTMLInputElement>()
const localPreview = ref('')
const busy = ref(false)
const maxBytes = 2 * 1024 * 1024
const published = computed(() => props.course?.status === 'published')
const conflict = ref(false)
const metadataChanged = computed(
  () =>
    title.value !== (props.course?.title ?? '') || summary.value !== (props.course?.summary ?? '')
)
const dirty = computed(() => metadataChanged.value || !!file.value)

function revokeLocal(): void {
  if (!localPreview.value) return
  URL.revokeObjectURL(localPreview.value)
  localPreview.value = ''
}

function applyCourse(): void {
  conflict.value = false
  title.value = props.course?.title ?? ''
  summary.value = props.course?.summary ?? ''
  file.value = null
  if (coverInput.value) coverInput.value.value = ''
  revokeLocal()
}

watch(() => props.course, applyCourse, { immediate: true })
watch(dirty, (value) => emit('dirty', value))

function onFile(event: Event): void {
  const input = event.target
  if (!(input instanceof HTMLInputElement)) return
  const next = input.files?.[0] ?? null
  file.value = null
  revokeLocal()
  if (!next) return
  if (
    !['image/jpeg', 'image/png', 'image/webp'].includes(next.type) ||
    !next.size ||
    next.size > maxBytes
  ) {
    notify.errorKey('trainingCenter.badCover')
    input.value = ''
    return
  }
  file.value = next
  localPreview.value = URL.createObjectURL(next)
}

async function run(task: () => Promise<string | undefined>): Promise<void> {
  if (busy.value) return
  busy.value = true
  emit('busy', true)
  try {
    const id = await task()
    notify.successKey('trainingCenter.saved')
    emit('saved', id)
  } catch (error) {
    const code = error instanceof Error ? error.message : ''
    if (code === 'conflict') {
      conflict.value = true
      return
    }
    notify.errorKey(
      code === 'bad_cover' ? 'trainingCenter.badCover' : 'training.builder.saveFailed'
    )
  } finally {
    busy.value = false
    emit('busy', false)
  }
}

function save(): void {
  const course = props.course
  const details = { title: title.value.trim(), summary: summary.value.trim() }
  if (!details.title || !dirty.value || conflict.value) return
  void run(async () => {
    if (!course) return (await createTrainingCourse({ ...details, status: 'draft' })).id
    if (metadataChanged.value) {
      const saved = await updateTrainingCourse(course.id, {
        ...details,
        status: course.status,
        edit_revision: course.edit_revision,
        sort_order: course.sort_order,
      })
      // The metadata is committed independently; retrying a failed cover must not republish it.
      if (file.value) {
        title.value = details.title
        summary.value = details.summary
        emit('metadata', { ...details, edit_revision: saved?.edit_revision })
      }
    }
    if (file.value) await uploadTrainingCourseCover(course.id, file.value)
    return course.id
  })
}

function remove(): void {
  const course = props.course
  if (
    !course ||
    !props.local ||
    props.pending ||
    dirty.value ||
    !window.confirm(t('trainingCenter.delete'))
  )
    return
  void run(async () => {
    await deleteTrainingCourse(course.id)
    return undefined
  })
}

onBeforeUnmount(revokeLocal)
</script>

<template>
  <form
    class="course-panel details"
    @submit.prevent="save()"
  >
    <fieldset
      class="form-panel"
      :disabled="busy"
    >
      <div class="form-actions">
        <h2 class="form-heading">
          <BookOpen :size="19" />
          <I18nText :k="course ? 'trainingCenter.courseInfo' : 'trainingCenter.addCourse'" />
        </h2>
        <span
          class="status"
          :class="{ published }"
        >
          <I18nText :k="published ? 'trainingCenter.published' : 'trainingCenter.draftMark'" />
        </span>
      </div>
      <div
        v-if="course && conflict"
        role="alert"
        class="form-actions"
      >
        <I18nText k="trainingCenter.desk.conflict" />
        <button
          type="button"
          class="secondary"
          @click="emit('saved', course.id)"
        >
          <I18nText k="trainingCenter.desk.discardReload" />
        </button>
      </div>
      <div
        class="fields"
        :class="{ existing: course }"
      >
        <div class="copy">
          <label>
            <I18nText k="trainingCenter.courseTitle" />
            <input
              v-model="title"
              type="text"
              maxlength="200"
              required
            />
          </label>
          <label>
            <I18nText k="trainingCenter.courseSummary" />
            <textarea
              v-model="summary"
              rows="4"
              maxlength="2000"
            />
          </label>
        </div>
        <label
          v-if="course"
          class="cover"
        >
          <I18nText k="trainingCenter.cover" />
          <span class="preview">
            <img
              v-if="localPreview || course.cover_url"
              :src="localPreview || course.cover_url"
              alt=""
            />
            <ImagePlus
              v-else
              :size="32"
            />
          </span>
          <input
            ref="coverInput"
            type="file"
            accept="image/jpeg,image/png,image/webp"
            aria-describedby="cover-hint"
            @change="onFile"
          />
          <span
            id="cover-hint"
            class="form-hint"
            ><I18nText k="trainingCenter.coverHint"
          /></span>
        </label>
      </div>
      <div class="form-actions">
        <button
          type="submit"
          class="course-action"
          :disabled="!dirty || !title.trim() || conflict"
        >
          <Save
            v-if="course"
            :size="16"
          />
          <Plus
            v-else
            :size="16"
          />
          <I18nText :k="course ? 'trainingCenter.saveCourse' : 'trainingCenter.addCourse'" />
        </button>
        <button
          v-if="!course || dirty"
          type="button"
          class="secondary"
          @click="course ? applyCourse() : emit('cancel')"
        >
          <I18nText k="common.cancel" />
        </button>
        <button
          v-if="course && local"
          type="button"
          class="secondary danger"
          :aria-label="`${t('trainingCenter.remove')} · ${course.title}`"
          :disabled="dirty || pending"
          @click="remove"
        >
          <Trash2 :size="16" /><I18nText k="trainingCenter.remove" />
        </button>
      </div>
    </fieldset>
  </form>
</template>

<style scoped>
.fields,
.copy {
  display: grid;
  gap: 18px;
  min-width: 0;
  grid-template-columns: minmax(0, 1fr);
}
.copy {
  grid-template-rows: auto 1fr;
}
.copy label {
  grid-template-rows: auto 1fr;
}
.status {
  font-size: 12px;
  border-radius: 6px;
  padding: 4px 9px;
  color: var(--muted);
  background: #f0f4fa;
}
.published {
  color: #087851;
  background: #d9f7ec;
}
.preview {
  display: grid;
  place-items: center;
  background: #edf3ff;
  color: var(--accent);
  aspect-ratio: 16 / 9;
  border-radius: 12px;
  overflow: hidden;
  max-width: 100%;
}
.preview img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
@container (min-width: 720px) {
  .fields.existing {
    grid-template-columns: minmax(0, 1fr) minmax(260px, 32%);
    gap: 28px;
  }
}
</style>
