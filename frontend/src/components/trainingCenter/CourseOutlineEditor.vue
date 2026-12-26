<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'

import { ArrowDown, ArrowUp, CircleAlert, ListVideo, Plus, Save, Trash2 } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import { type CenterCourse, saveTrainingOutline } from '@/utils/trainingCenterApi'
import {
  editLectures,
  invalidLecture,
  lectureDuration,
  moveItem,
  parseVideoDuration,
  renumberLectures,
  serializeOutline,
} from '@/utils/trainingCenterOutline'
import { videoTime } from '@/utils/trainingCenterProgress'

const props = defineProps<{ course: CenterCourse; loading: boolean }>()
const emit = defineEmits<{ dirty: [dirty: boolean]; busy: [value: boolean]; reload: [] }>()
const { t } = useLanguage()
const notify = useNotifications()
const groups = ref(editLectures(props.course.lessons, t('trainingCenter.desk.firstSection')))
const baseline = ref(JSON.stringify(groups.value))
const revision = ref(props.course.outline_revision ?? props.course.curriculum_revision ?? '')
const selected = ref(0)
const heading = ref<HTMLInputElement>()
const current = computed(() => groups.value[selected.value])
const destinations = computed(() =>
  groups.value.map((group, index) => ({
    key: group.key,
    label:
      group.key === current.value.key
        ? t('trainingCenter.moveToLecture')
        : group.title || `${t('trainingCenter.lectureTitle')} ${index + 1}`,
  }))
)
const dirty = computed(() => JSON.stringify(groups.value) !== baseline.value)
const count = computed(() => groups.value.reduce((sum, group) => sum + group.videos.length, 0))
const duration = computed(() =>
  groups.value.reduce((sum, group) => sum + lectureDuration(group), 0)
)
const invalid = computed(() => groups.value.filter((group) => invalidLecture(group, groups.value)))
const saving = ref(false)
const error = ref('')
const conflict = computed(() => error.value === 'trainingCenter.outlineConflict')

watch(dirty, (value) => emit('dirty', value))

function addLecture(): void {
  groups.value.push({ key: crypto.randomUUID(), title: '', videos: [] })
  selected.value = groups.value.length - 1
  void nextTick(() => heading.value?.focus())
}

function removeEmpty(): void {
  if (current.value.videos.length || groups.value.length <= 1) return
  groups.value.splice(selected.value, 1)
  selected.value = Math.min(selected.value, groups.value.length - 1)
  renumberLectures(groups.value)
}

function shiftLecture(offset: -1 | 1): void {
  moveItem(groups.value, selected.value, offset)
  selected.value += offset
  renumberLectures(groups.value)
}

function transfer(index: number, event: Event): void {
  const select = event.target
  if (!(select instanceof HTMLSelectElement)) return
  const target = groups.value.find((group) => group.key === select.value)
  if (!target || target === current.value) return
  const [video] = current.value.videos.splice(index, 1)
  target.videos.push(video)
}

function discard(): void {
  if (dirty.value && !window.confirm(t('trainingCenter.leaveVideos'))) return
  if (conflict.value) {
    emit('reload')
    return
  }
  groups.value = JSON.parse(baseline.value)
  selected.value = 0
  error.value = ''
}

async function save(): Promise<void> {
  const items = serializeOutline(groups.value)
  if (!items || !revision.value || !dirty.value || saving.value || props.loading || conflict.value)
    return
  saving.value = true
  emit('busy', true)
  error.value = ''
  try {
    const result = await saveTrainingOutline(props.course.id, revision.value, items)
    revision.value = result.revision
    baseline.value = JSON.stringify(groups.value)
    notify.successKey('trainingCenter.saved')
    emit('reload')
  } catch (cause) {
    error.value =
      cause instanceof Error && cause.message === 'outline_conflict'
        ? 'trainingCenter.outlineConflict'
        : 'trainingCenter.outlineFailed'
  } finally {
    saving.value = false
    emit('busy', false)
  }
}
</script>

<template>
  <form
    class="course-panel outline-editor"
    @submit.prevent="save"
  >
    <header>
      <h2 class="form-heading"><ListVideo :size="19" /><I18nText k="trainingCenter.videos" /></h2>
      <span class="stats">
        <I18nText
          k="trainingCenter.lessonCount"
          :params="{ n: count }"
        />
        <span dir="ltr">{{ videoTime(duration) }}</span>
      </span>
    </header>
    <fieldset
      v-if="current"
      :disabled="saving || loading"
    >
      <div class="layout">
        <nav :aria-label="t('trainingCenter.lectures')">
          <button
            v-for="(group, index) in groups"
            :key="group.key"
            type="button"
            class="lecture"
            :aria-pressed="selected === index"
            @click="selected = index"
          >
            <span v-if="group.title">{{ group.title }}</span>
            <I18nText
              v-else
              k="trainingCenter.lectureTitle"
            />
            <small>
              <I18nText
                k="trainingCenter.lessonCount"
                :params="{ n: group.videos.length }"
              />
              <span dir="ltr">{{ videoTime(lectureDuration(group)) }}</span>
              <CircleAlert
                v-if="invalid.includes(group)"
                class="warning"
                :size="15"
              />
            </small>
          </button>
          <button
            class="add"
            type="button"
            :disabled="groups.length >= count"
            @click="addLecture"
          >
            <Plus :size="16" /><I18nText k="trainingCenter.addLecture" />
          </button>
        </nav>
        <section :key="current.key">
          <div class="heading">
            <label>
              <I18nText k="trainingCenter.lectureTitle" />
              <input
                ref="heading"
                v-model="current.title"
                required
                maxlength="200"
                :aria-invalid="
                  !current.title.trim() ||
                  groups.some((g) => g !== current && g.title.trim() === current.title.trim())
                "
              />
            </label>
            <div class="arrows">
              <button
                type="button"
                :aria-label="t('trainingCenter.moveUp')"
                :disabled="selected === 0"
                @click="shiftLecture(-1)"
              >
                <ArrowUp :size="17" />
              </button>
              <button
                type="button"
                :aria-label="t('trainingCenter.moveDown')"
                :disabled="selected === groups.length - 1"
                @click="shiftLecture(1)"
              >
                <ArrowDown :size="17" />
              </button>
            </div>
          </div>
          <p
            v-if="current.videos.some((row) => row.status === 'planned')"
            class="hint"
          >
            <I18nText k="trainingCenter.durationHint" />
          </p>
          <div
            v-if="!current.videos.length"
            class="empty"
          >
            <I18nText k="trainingCenter.emptyLecture" />
            <button
              type="button"
              @click="removeEmpty"
            >
              <Trash2 :size="16" /><I18nText k="common.delete" />
            </button>
          </div>
          <div
            v-for="(row, index) in current.videos"
            :key="row.id"
            class="video"
          >
            <span class="ordinal">{{ String(index + 1).padStart(2, '0') }}</span>
            <input
              v-model="row.title"
              required
              maxlength="200"
              class="video-title"
              :aria-label="t('trainingCenter.lessonTitle')"
              :aria-invalid="!row.title.trim()"
            />
            <input
              v-model="row.duration"
              :readonly="row.status !== 'planned'"
              :required="row.status === 'planned'"
              dir="ltr"
              class="duration"
              maxlength="12"
              :aria-label="t('trainingCenter.videoDuration')"
              :aria-invalid="parseVideoDuration(row.duration) == null"
            />
            <div class="arrows">
              <button
                type="button"
                :disabled="index === 0"
                :aria-label="t('trainingCenter.moveUp')"
                @click="moveItem(current.videos, index, -1)"
              >
                <ArrowUp :size="16" />
              </button>
              <button
                type="button"
                :disabled="index === current.videos.length - 1"
                :aria-label="t('trainingCenter.moveDown')"
                @click="moveItem(current.videos, index, 1)"
              >
                <ArrowDown :size="16" />
              </button>
            </div>
            <div class="video-meta">
              <span
                class="badge"
                :class="{ published: row.status === 'published' && course.status === 'published' }"
              >
                <I18nText
                  :k="
                    row.status === 'planned'
                      ? 'trainingCenter.planned'
                      : row.status === 'published'
                        ? course.status === 'published'
                          ? 'trainingCenter.published'
                          : 'trainingCenter.desk.inDraft'
                        : 'trainingCenter.draftMark'
                  "
                />
              </span>
              <select
                v-if="groups.length > 1"
                :aria-label="t('trainingCenter.moveToLecture')"
                :value="current.key"
                @change="transfer(index, $event)"
              >
                <option
                  v-for="group in destinations"
                  :key="group.key"
                  :value="group.key"
                >
                  {{ group.label }}
                </option>
              </select>
            </div>
          </div>
        </section>
      </div>
      <footer>
        <p
          v-if="error || invalid.length"
          role="alert"
          class="warning"
        >
          <I18nText :k="error || 'trainingCenter.invalidOutline'" />
        </p>
        <p class="hint"><I18nText k="trainingCenter.sharedVideoHint" /></p>
        <div class="actions">
          <button
            type="button"
            :disabled="!dirty && !conflict"
            @click="discard"
          >
            <I18nText
              :k="conflict ? 'trainingCenter.reloadVideos' : 'trainingCenter.discardVideos'"
            />
          </button>
          <button
            type="submit"
            class="course-action primary"
            :disabled="!dirty || !!invalid.length || conflict"
          >
            <Save :size="16" /><I18nText k="trainingCenter.saveVideos" />
          </button>
        </div>
      </footer>
    </fieldset>
  </form>
</template>

<style scoped src="./courseOutlineEditor.css"></style>
