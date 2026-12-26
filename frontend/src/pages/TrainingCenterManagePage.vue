<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRoute, useRouter } from 'vue-router'

import { useEventListener } from '@vueuse/core'

import { Plus, RefreshCw } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import CourseDetailsForm from '@/components/trainingCenter/CourseDetailsForm.vue'
import CourseOutlineEditor from '@/components/trainingCenter/CourseOutlineEditor.vue'
import CoursePublish from '@/components/trainingCenter/CoursePublish.vue'
import CourseStudio from '@/components/trainingCenter/CourseStudio.vue'
import StudioDesk from '@/components/trainingCenter/StudioDesk.vue'
import StudioLessonPreview from '@/components/trainingCenter/StudioLessonPreview.vue'
import StudioMediaCenter from '@/components/trainingCenter/StudioMediaCenter.vue'
import StudioMediaLibrary from '@/components/trainingCenter/StudioMediaLibrary.vue'
import StudioReports from '@/components/trainingCenter/StudioReports.vue'
import TrainingCenterAuthor from '@/components/trainingCenter/TrainingCenterAuthor.vue'
import { useCourseStudio } from '@/components/trainingCenter/useCourseStudio'
import { useLanguage } from '@/composables/core/useLanguage'
import { studioView } from '@/router/trainingCenter'
import {
  type CoursePanel,
  type LibraryVideo,
  type QueueFilter,
  libraryVideos,
  studioTasks,
  videoPoster,
} from '@/utils/studioDesk'
import {
  type CenterCourse,
  type CenterProgram,
  fetchTrainingProgram,
} from '@/utils/trainingCenterApi'
import { supportsStudio } from '@/utils/trainingCenterStudio'

const router = useRouter()
const route = useRoute()
const { t } = useLanguage()
const program = ref<CenterProgram | null>(null)
const loading = ref(true)
const failed = ref(false)
const retry = ref<HTMLButtonElement>()
const saving = ref(false)
const editing = ref(false)
const view = computed(() => studioView(route.query))
const creating = computed(() => view.value === 'courses' && route.query.create === '1')
const courseId = computed(() => (typeof route.query.course === 'string' ? route.query.course : ''))
const selected = computed(() =>
  creating.value ? undefined : program.value?.courses.find((course) => course.id === courseId.value)
)
const local = computed(
  () =>
    !selected.value?.outline_revision &&
    !selected.value?.lessons.some((lesson) => lesson.playback === 'file')
)
const uploadCourses = computed(() => program.value?.courses.filter(supportsStudio) ?? [])
const enabled = computed(() => uploadCourses.value.length > 0)
const studio = useCourseStudio(() => enabled.value)
const queueReady = computed(() => !enabled.value || studio.loaded)
const studioCourse = computed(() => !!selected.value && supportsStudio(selected.value))
const tasks = computed(() => studioTasks(studio))
const videos = computed(() => libraryVideos(program.value?.courses ?? []))
const courseVideos = computed(() => videos.value.filter((row) => row.course.id === courseId.value))
const courseLibrary = computed(
  () =>
    !local.value &&
    courseVideos.value.length > 0 &&
    (!studioCourse.value || route.query.section === 'library')
)
const jobsSection = computed(
  () => route.query.section === 'jobs' || typeof route.query.filter === 'string'
)
const library = computed(() => view.value === 'media' && !jobsSection.value)
const mediaFolder = computed(() =>
  view.value === 'media' && typeof route.query.folder === 'string' ? route.query.folder : undefined
)
const inFolder = computed(() => library.value && !!mediaFolder.value && mediaFolder.value !== 'all')
const lessonId = computed(() =>
  typeof route.query.lesson === 'string' ? route.query.lesson : undefined
)
const preview = ref<Pick<LibraryVideo, 'course' | 'lesson'>>()
const pending = computed(
  () =>
    tasks.value.filter((task) => task.courseId === courseId.value && task.state !== 'released')
      .length
)
const revision = computed(
  () => selected.value?.outline_revision ?? selected.value?.curriculum_revision
)
const panels = computed(() => {
  const result: CoursePanel[] = []
  if (revision.value && selected.value?.lessons.length) result.push('outline')
  if (studioCourse.value || local.value || courseVideos.value.length) result.push('media')
  if (!local.value && selected.value?.lessons.some((item) => item.status !== 'planned'))
    result.push('markers')
  result.push('details', 'publish')
  return result
})
const panel = computed(() =>
  creating.value
    ? 'details'
    : (panels.value.find((key) => key === route.query.tab) ?? panels.value[0])
)
const scope = ref<HTMLDivElement>()
const screen = computed(() => creating.value || !!selected.value)
const title = computed(() =>
  creating.value ? 'trainingCenter.addCourse' : `trainingCenter.desk.${view.value}`
)
const legacy = ref(false)
const allowLegacy = computed(
  () => studioCourse.value && local.value && !pending.value && queueReady.value && !studio.error
)
const locked = computed(() => editing.value || loading.value || saving.value || failed.value)
const reportsKey = ref(0)
// A team poll must not unmount a dirty VOD form. Keep Cancel available until it is clean.
watch([allowLegacy, editing], ([allowed, dirty]) => {
  if (!allowed && !dirty) legacy.value = false
})

function confirmDiscard(): boolean {
  return window.confirm(
    t(panel.value === 'outline' ? 'trainingCenter.leaveVideos' : 'trainingCenter.leaveCourse')
  )
}
onBeforeRouteLeave(() => {
  if (saving.value || studio.active) return false
  return (!editing.value && !studio.transfers.length) || confirmDiscard()
})
onBeforeRouteUpdate((to, from) => {
  if (saving.value) return false
  if (
    !editing.value ||
    (to.query.course === from.query.course &&
      to.query.create === from.query.create &&
      to.query.lesson === from.query.lesson &&
      to.query.section === from.query.section &&
      to.query.tab === from.query.tab &&
      studioView(to.query) === studioView(from.query))
  )
    return true
  return confirmDiscard()
})
watch([view, courseId, creating, panel, lessonId, courseLibrary, library], () => {
  editing.value = false
  legacy.value = false
  if (scope.value) scope.value.scrollTop = 0
})
watch(
  () => route.fullPath,
  () => {
    preview.value = undefined
  }
)
useEventListener(window, 'beforeunload', (event) => {
  if (editing.value || saving.value || studio.transfers.length) event.preventDefault()
})

function open(course: string, media = false, job?: string) {
  void router.push({ query: { view: 'courses', course, ...(media ? { tab: 'media', job } : {}) } })
}

function showFilter(filter: QueueFilter) {
  void router.push({
    query: {
      view: 'media',
      folder: mediaFolder.value,
      section: 'jobs',
      ...(filter === 'all' ? {} : { filter }),
    },
  })
}
function showLibrary() {
  void router.push({ query: { view: 'media', folder: mediaFolder.value } })
}
function showMarkers({ course, lesson }: LibraryVideo) {
  void router.push({
    query: {
      view: 'courses',
      course: course.id,
      tab: lesson.playback === 'file' ? 'markers' : 'media',
      lesson: lesson.id,
    },
  })
}

async function saved(id?: string) {
  editing.value = false
  await nextTick()
  if (id !== courseId.value) await router.replace({ query: { view: 'courses', course: id } })
  await load()
}

function syncMetadata(details: Pick<CenterCourse, 'title' | 'summary' | 'edit_revision'>): void {
  if (selected.value) Object.assign(selected.value, details)
}

async function load(): Promise<void> {
  if (loading.value && program.value) return
  loading.value = true
  failed.value = false
  try {
    const result = await fetchTrainingProgram()
    if (!result.author) {
      program.value = null
      editing.value = false
      await router.replace('/certification/courses')
      return
    }
    program.value = result
    editing.value = false
  } catch {
    failed.value = true
    void nextTick(() => retry.value?.focus())
  } finally {
    loading.value = false
  }
}

function refresh() {
  if (view.value === 'reports') {
    reportsKey.value++
    return
  }
  if (enabled.value) void studio.refresh()
  void load()
}

onMounted(() => {
  void load()
})
</script>

<template>
  <div class="min-h-0 flex-1">
    <div
      ref="scope"
      class="course-space"
      data-theme="Udacity"
      tabindex="0"
    >
      <div class="course-shell manage">
        <header>
          <h1 v-if="selected">
            {{ selected.title
            }}<small
              ><I18nText
                :k="
                  selected.status === 'published'
                    ? 'trainingCenter.published'
                    : 'trainingCenter.draftMark'
                "
            /></small>
          </h1>
          <h1 v-else><I18nText :k="title" /></h1>
          <template v-if="program && !creating">
            <select
              v-if="selected && program.courses.length > 1"
              :value="courseId"
              :aria-label="t('trainingCenter.pickCourse')"
              :disabled="locked"
              @change="open(($event.target as HTMLSelectElement).value)"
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
            <select
              v-if="view === 'media' && !inFolder && enabled"
              class="upload-course"
              :aria-label="t('trainingCenter.studio.batch')"
              :disabled="locked"
              @change="open(($event.target as HTMLSelectElement).value, true)"
            >
              <option
                disabled
                selected
                value=""
                :label="t('trainingCenter.studio.batch')"
              />
              <option
                v-for="course in uploadCourses"
                :key="course.id"
                :value="course.id"
              >
                {{ course.title }}
              </option>
            </select>
            <button
              v-if="view !== 'reports' && !inFolder"
              type="button"
              :class="selected || (view === 'media' && enabled) ? 'secondary' : 'course-action'"
              :disabled="locked"
              @click="router.push({ query: { view: 'courses', create: '1' } })"
            >
              <Plus :size="16" /><I18nText k="trainingCenter.addCourse" />
            </button>
            <button
              v-if="!selected || !studioCourse || panel !== 'media' || courseLibrary"
              type="button"
              class="secondary"
              :disabled="locked"
              @click="refresh"
            >
              <RefreshCw :size="16" /><I18nText k="trainingCenter.reloadVideos" />
            </button>
          </template>
        </header>
        <p
          v-if="studio.active"
          class="upload-note"
          role="status"
        >
          <I18nText
            k="trainingCenter.studio.active"
            :params="{ n: studio.active }"
          />
        </p>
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
            @click="load"
          >
            <I18nText k="trainingCenter.retry" />
          </button>
        </div>
        <template v-if="program && !screen">
          <p
            v-if="courseId && !failed && !loading"
            role="alert"
          >
            <I18nText k="trainingCenter.desk.missing" />
          </p>
          <p
            v-if="studio.error && (view === 'home' || view === 'courses')"
            role="alert"
          >
            <I18nText :k="studio.error" />
          </p>
          <StudioReports
            v-if="view === 'reports'"
            :key="reportsKey"
          />
          <StudioMediaCenter
            v-else-if="view === 'media'"
            :library="library"
            :courses="program.courses"
            :videos="videos"
            :studio="studio"
            :tasks="tasks"
            :filter="typeof route.query.filter === 'string' ? route.query.filter : undefined"
            :queue-ready="queueReady"
            :queue-error="studio.error"
            @open="open"
            @filter="showFilter"
            @library="showLibrary"
            @preview="preview = $event"
            @markers="showMarkers"
          />
          <StudioDesk
            v-else
            :key="view"
            :courses="program.courses"
            :video-count="videos.length"
            :tasks="tasks"
            :view="view"
            :queue-ready="queueReady"
            :queue-error="!!studio.error"
            @open="open"
            @courses="router.push({ query: { view: 'courses' } })"
            @filter="showFilter"
            @library="showLibrary"
          />
        </template>
        <fieldset
          v-if="program && screen"
          :key="courseId"
          :disabled="loading || saving || failed"
          :aria-busy="loading || saving"
        >
          <div
            v-if="selected"
            class="panels"
            role="group"
            :aria-label="t('trainingCenter.manageTitle')"
          >
            <button
              v-for="item in panels"
              :key="item"
              type="button"
              :data-panel="item"
              :aria-pressed="panel === item"
              :disabled="editing && item !== panel"
              @click="
                panel !== item &&
                router.push({ query: { view: 'courses', course: courseId, tab: item } })
              "
            >
              <I18nText :k="`trainingCenter.desk.${item === 'media' ? 'lessons' : item}`" />
              <span
                v-if="item === 'media' && pending"
                class="pending"
                >{{ pending }}</span
              >
            </button>
          </div>
          <CourseDetailsForm
            v-if="panel === 'details'"
            :course="selected"
            :local="local"
            :pending="!!pending || (studioCourse && (!queueReady || !!studio.error))"
            @dirty="editing = $event"
            @busy="saving = $event"
            @cancel="router.push({ query: { view: 'courses' } })"
            @metadata="syncMetadata"
            @saved="saved"
          />
          <CourseOutlineEditor
            v-else-if="selected && panel === 'outline'"
            :key="revision"
            :course="selected"
            :loading="loading"
            @dirty="editing = $event"
            @busy="saving = $event"
            @reload="load"
          />
          <CoursePublish
            v-else-if="selected && panel === 'publish'"
            :course="selected"
            :pending="pending"
            :watch-percent="program.watch_percent"
            @preview="preview = { course: selected, lesson: $event }"
            @busy="saving = $event"
            @reload="load"
          />
          <template v-else-if="selected">
            <div
              v-if="studioCourse && panel === 'media' && courseVideos.length"
              class="form-actions"
            >
              <button
                v-if="courseLibrary"
                class="secondary"
                type="button"
                @click="open(courseId, true)"
              >
                <I18nText k="trainingCenter.studio.title" />
              </button>
              <button
                v-else
                class="secondary course-library"
                type="button"
                :disabled="editing"
                @click="
                  router.push({
                    query: { view: 'courses', course: courseId, tab: 'media', section: 'library' },
                  })
                "
              >
                <I18nText k="trainingCenter.library.title" /> · {{ courseVideos.length }}
              </button>
            </div>
            <label
              v-if="allowLegacy && panel === 'media'"
              class="legacy"
            >
              <input
                v-model="legacy"
                type="checkbox"
                :disabled="editing"
              />
              <I18nText k="trainingCenter.desk.legacy" />
            </label>
            <p
              v-if="legacy && !allowLegacy"
              role="alert"
            >
              <I18nText :k="studio.error || 'trainingCenter.desk.conflict'" />
            </p>
            <CourseStudio
              v-if="studioCourse && panel === 'media' && !legacy && !courseLibrary"
              :course="selected"
              :studio="studio"
              :target="typeof route.query.job === 'string' ? route.query.job : undefined"
              @dirty="editing = $event"
              @busy="saving = $event"
              @reload="load"
            />
            <TrainingCenterAuthor
              v-else-if="panel === 'markers' || local"
              :key="lessonId"
              :initial-lesson-id="lessonId"
              :course="selected"
              :local="local"
              :vod-blocked="legacy && !allowLegacy"
              @dirty="editing = $event"
              @busy="saving = $event"
              @saved="load"
            />
            <StudioMediaLibrary
              v-else-if="panel === 'media' && courseLibrary"
              :videos="courseVideos"
              :studio="studio"
              @preview="preview = $event"
              @markers="showMarkers"
            />
          </template>
        </fieldset>
        <StudioLessonPreview
          v-if="preview"
          :key="preview.lesson.id"
          :lesson="preview.lesson"
          :poster="videoPoster(preview.course, preview.lesson.id, studio.jobs)"
          @close="preview = undefined"
        />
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
h1 small {
  margin-inline-start: 12px;
  color: var(--muted);
  font-size: 13px;
  font-weight: 400;
  white-space: nowrap;
}
.upload-note {
  margin: 0;
  padding: 12px 16px;
  background: #e8f0ff;
  color: var(--accent);
  border-radius: 10px;
}
.panels,
.legacy {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.panels {
  gap: 4px;
  padding: 4px;
  border-radius: 13px;
  background: #e9eff8;
  width: fit-content;
  max-width: 100%;
}
.panels button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  min-height: 42px;
  color: var(--muted);
  border: 0;
  background: transparent;
  font-weight: 600;
  border-radius: 9px;
  padding: 8px 16px;
}
.panels button:enabled:hover {
  color: var(--accent);
  background: #ffffff80;
}
.panels button[aria-pressed='true'] {
  color: var(--accent);
  background: white;
  box-shadow: 0 1px 3px #11295220;
}
.panels .pending {
  background: #e4ecfc;
  border-radius: 12px;
  padding: 0 7px;
  font-size: 12px;
  line-height: 21px;
  font-variant-numeric: tabular-nums;
}
.legacy {
  color: var(--muted);
}
[role='alert'] {
  color: #a33121;
}
header select {
  max-width: min(100%, 320px);
}
header .upload-course {
  background: var(--accent);
  border-color: var(--accent);
  color: white;
  font-weight: 600;
  width: auto;
  field-sizing: content;
}
header .upload-course:enabled:hover {
  background: #1642ad;
}
header .upload-course option {
  background: white;
  color: #152440;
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
  .panels {
    width: 100%;
  }
  .panels button {
    flex: 1 1 auto;
    padding-inline: 10px;
  }
  h1,
  header select {
    flex-basis: 100%;
    max-width: 100%;
  }
}
</style>
