<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'

import { Film, ImagePlus, Pause, Pencil, RefreshCw, Trash2, Upload, Video } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import StudioReviewEditor from '@/components/trainingCenter/StudioReviewEditor.vue'
import type { CourseStudioState } from '@/components/trainingCenter/useCourseStudio'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import { taskLabel } from '@/utils/studioDesk'
import type { CenterCourse } from '@/utils/trainingCenterApi'
import { videoTime } from '@/utils/trainingCenterProgress'
import {
  type StudioAction,
  type StudioJob,
  type StudioReview,
  applyStudioAction,
  fetchStudioReview,
  saveStudioReview,
  studioError,
} from '@/utils/trainingCenterStudio'

const props = defineProps<{
  course: CenterCourse
  studio: CourseStudioState
  target?: string
}>()
const emit = defineEmits<{
  busy: [value: boolean]
  dirty: [value: boolean]
  reload: []
}>()
const { t } = useLanguage()
const notify = useNotifications()
const busy = ref(false)
const picker = ref<HTMLInputElement>()
const problem = ref('')
const invalid = ref(0)
const editor = ref<{ job: StudioJob; review: StudioReview }>()
const published = computed(() => props.course.status === 'published')
const transfers = computed(() =>
  props.studio.transfers.filter((item) => item.courseId === props.course.id)
)
const jobs = computed(() =>
  props.studio.jobs
    .filter(
      (job) =>
        job.course_id === props.course.id &&
        !transfers.value.some((item) => item.job?.id === job.id)
    )
    .sort((a, b) => a.sort_order - b.sort_order)
)
watch(
  () =>
    props.target &&
    (jobs.value.some((job) => job.id === props.target) ||
      transfers.value.some((item) => item.job?.id === props.target))
      ? props.target
      : undefined,
  async (target) => {
    await nextTick()
    if (target) document.getElementById(`studio-job-${target}`)?.focus()
  },
  { immediate: true }
)
const stale = computed(() => {
  const current = editor.value
  return (
    !!current &&
    jobs.value.find((job) => job.id === current.job.id)?.version !== current.review.version
  )
})

function pick(): void {
  const input = picker.value
  if (!input?.files || busy.value) return
  invalid.value = props.studio.enqueue(props.course, Array.from(input.files))
  input.value = ''
}

function close(): void {
  editor.value = undefined
  problem.value = ''
  emit('dirty', false)
}

function reload(): void {
  problem.value = ''
  void props.studio.refresh()
  emit('reload')
}

async function run(task: () => Promise<void>): Promise<void> {
  if (busy.value) return
  busy.value = true
  emit('busy', true)
  problem.value = ''
  try {
    await task()
  } catch (reason) {
    problem.value = studioError(reason)
  } finally {
    void props.studio.refresh()
    busy.value = false
    emit('busy', false)
  }
}

function open(job: StudioJob): void {
  void run(async () => {
    const review = await fetchStudioReview(job.id)
    if (review.version !== job.version) throw new Error('conflict')
    editor.value = { job, review }
  })
}

function save(body: StudioReview & Pick<StudioJob, 'title' | 'sort_order'>): void {
  const current = editor.value
  if (!current || stale.value) return
  void run(async () => {
    const job = await saveStudioReview(current.job.id, body)
    props.studio.update(job)
    close()
    if (job.state === 'ready') {
      editor.value = { job, review: { ...body, version: job.version } }
    }
    notify.successKey('trainingCenter.saved')
  })
}

function act(job: StudioJob, action: StudioAction): void {
  if (action === 'release') {
    if (job.state !== 'ready' || stale.value || !editor.value) return
    const hint = t(
      published.value ? 'trainingCenter.desk.liveRelease' : 'trainingCenter.desk.toDraft'
    )
    if (!window.confirm(`${t('trainingCenter.studio.confirm', { title: job.title })}\n${hint}`))
      return
  }
  if (
    action === 'discard' &&
    !window.confirm(t('trainingCenter.studio.discardConfirm', { title: job.title }))
  )
    return
  void run(async () => {
    await applyStudioAction(job, action, props.course.status)
    if (action === 'discard') props.studio.forget(job.id)
    if (action === 'retry' || action === 'release') {
      props.studio.update({ ...job, state: action === 'retry' ? 'queued' : 'released', error: '' })
    }
    if (action === 'release' || action === 'cover') {
      close()
      emit('reload')
    }
    notify.successKey('trainingCenter.saved')
  })
}

function percent(uploaded: number, size: number): string {
  return `${Math.floor((uploaded / size) * 100)}%`
}
</script>

<template>
  <section class="course-panel studio">
    <fieldset
      class="form-panel"
      :disabled="busy"
      :aria-busy="busy"
    >
      <div class="form-actions">
        <h2 class="form-heading">
          <Film :size="19" />
          <I18nText :k="editor ? 'trainingCenter.studio.review' : 'trainingCenter.studio.title'" />
        </h2>
        <span
          v-if="editor"
          class="form-hint"
          >{{ editor.job.title }}</span
        >
        <button
          v-else
          type="button"
          class="secondary refresh"
          @click="reload"
        >
          <RefreshCw :size="15" /><I18nText k="trainingCenter.reloadVideos" />
        </button>
      </div>
      <div
        v-if="problem || studio.error"
        role="alert"
        class="problem"
      >
        <I18nText :k="problem || studio.error" />
      </div>
      <StudioReviewEditor
        v-if="editor"
        :key="`${editor.job.id}:${editor.review.version}`"
        :job="editor.job"
        :review="editor.review"
        :stale="stale"
        :published="published"
        @close="close"
        @save="save"
        @dirty="emit('dirty', $event)"
        @release="act(editor.job, 'release')"
      />
      <template v-else>
        <div class="picker">
          <div>
            <strong><I18nText k="trainingCenter.studio.batch" /></strong>
            <p class="form-hint"><I18nText k="trainingCenter.studio.hint" /></p>
          </div>
          <input
            ref="picker"
            type="file"
            accept="video/mp4,.mp4"
            multiple
            hidden
            @change="pick"
          />
          <button
            type="button"
            class="course-action"
            :disabled="!studio.loaded"
            @click="picker?.click()"
          >
            <Upload :size="17" /><I18nText k="trainingCenter.studio.pick" />
          </button>
        </div>
        <p
          v-if="invalid"
          role="alert"
          class="problem"
        >
          <I18nText
            k="trainingCenter.studio.skipped"
            :params="{ n: invalid }"
          />
        </p>
        <p
          v-if="!studio.loaded && !studio.error"
          role="status"
        >
          <I18nText k="certification.loading" />
        </p>
        <div
          v-if="transfers.length || jobs.length"
          class="queue"
        >
          <article
            v-for="item in transfers"
            :id="item.job ? `studio-job-${item.job.id}` : undefined"
            :key="item.key"
            tabindex="-1"
            class="row"
          >
            <span class="thumb"><Upload :size="22" /></span>
            <div class="info">
              <strong>{{ item.title }}</strong>
              <div class="status">
                <I18nText :k="`trainingCenter.studio.${item.state}`" /> ·
                {{ percent(item.job?.uploaded ?? 0, item.file.size) }}
              </div>
              <progress
                :value="item.job?.uploaded ?? 0"
                :max="item.file.size"
                :aria-label="item.title"
              />
              <span
                v-if="item.error"
                class="problem"
                ><I18nText :k="item.error"
              /></span>
            </div>
            <div class="form-actions">
              <button
                v-if="item.state === 'paused'"
                type="button"
                class="secondary resume"
                @click="studio.resume(item)"
              >
                <I18nText k="trainingCenter.retry" />
              </button>
              <button
                v-if="item.state === 'uploading'"
                type="button"
                class="secondary"
                :disabled="item.cancel"
                @click="studio.pause(item)"
              >
                <Pause :size="16" /><I18nText k="trainingCenter.studio.pause" />
              </button>
              <button
                v-else
                type="button"
                class="secondary danger"
                @click="item.job ? act(item.job, 'discard') : studio.pause(item)"
              >
                <I18nText k="trainingCenter.studio.discard" />
              </button>
            </div>
          </article>
          <article
            v-for="job in jobs"
            :id="`studio-job-${job.id}`"
            :key="job.id"
            tabindex="-1"
            class="row"
            :data-state="job.state"
          >
            <span class="thumb">
              <img
                v-if="job.thumbnail_url"
                :src="job.thumbnail_url"
                alt=""
                loading="lazy"
              />
              <Video
                v-else
                :size="22"
              />
              <span v-if="job.duration_ms">{{ videoTime(job.duration_ms) }}</span>
            </span>
            <div class="info">
              <strong>{{ job.sort_order }} · {{ job.title }}</strong>
              <div
                class="status"
                role="status"
              >
                <I18nText :k="taskLabel(job.state, published)" />
                <template v-if="job.state === 'uploading'">
                  · {{ percent(job.uploaded, job.size) }}</template
                >
              </div>
              <progress
                v-if="job.state === 'uploading'"
                :value="job.uploaded"
                :max="job.size"
                :aria-label="job.title"
              />
              <span
                v-if="job.error"
                class="problem"
                ><I18nText :k="studioError(job.error)"
              /></span>
            </div>
            <div class="form-actions">
              <button
                v-if="job.state === 'ready' || (job.state === 'failed' && job.duration_ms > 0)"
                type="button"
                class="course-action review-job"
                @click="open(job)"
              >
                <Pencil :size="15" /><I18nText k="trainingCenter.studio.review" />
              </button>
              <button
                v-if="job.state === 'failed'"
                type="button"
                class="secondary retry"
                @click="act(job, 'retry')"
              >
                <I18nText k="trainingCenter.retry" />
              </button>
              <button
                v-if="job.thumbnail_url"
                type="button"
                class="secondary set-cover"
                @click="act(job, 'cover')"
              >
                <ImagePlus :size="16" /><I18nText k="trainingCenter.studio.cover" />
              </button>
              <button
                v-if="['uploading', 'failed', 'ready'].includes(job.state)"
                type="button"
                class="secondary danger"
                :aria-label="`${t('trainingCenter.studio.discard')} · ${job.title}`"
                @click="act(job, 'discard')"
              >
                <Trash2 :size="16" />
              </button>
            </div>
          </article>
        </div>
      </template>
    </fieldset>
  </section>
</template>

<style scoped>
.refresh {
  margin-inline-start: auto;
}
.picker {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 16px;
  flex-wrap: wrap;
  background: #f5f8ff;
  border: 1px dashed #a9c3ee;
  border-radius: 14px;
  padding: 20px;
}
.picker strong {
  display: block;
  margin-bottom: 4px;
}
.row {
  display: grid;
  grid-template-columns: clamp(84px, 13cqi, 140px) minmax(0, 1fr);
  align-items: center;
  gap: 14px;
  padding: 16px 0;
  border-top: 1px solid var(--line);
}
.row:last-child {
  padding-bottom: 0;
}
.row .form-actions {
  grid-column: 1 / -1;
}
.thumb {
  display: grid;
  place-items: center;
  position: relative;
  overflow: hidden;
  border-radius: 10px;
  aspect-ratio: 16 / 9;
  background: #edf3ff;
  color: var(--accent);
}
.thumb img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.thumb span {
  position: absolute;
  inset-inline-end: 4px;
  bottom: 4px;
  background: #112342d9;
  color: white;
  padding: 1px 5px;
  font-size: 12px;
  border-radius: 4px;
}
.info {
  display: grid;
  gap: 4px;
}
.status {
  font-size: 13px;
  color: var(--accent);
  font-variant-numeric: tabular-nums;
}
[data-state='ready'] .status,
[data-state='released'] .status {
  color: #087851;
}
.problem,
[data-state='failed'] .status {
  color: #b43722;
  margin: 0;
}
progress {
  width: 100%;
  height: 8px;
  accent-color: var(--accent);
}
@container (min-width: 840px) {
  .row {
    grid-template-columns: min(13cqi, 140px) minmax(0, 1fr) minmax(0, auto);
  }
  .row .form-actions {
    grid-column: auto;
    justify-content: flex-end;
    max-width: 400px;
  }
}
</style>
