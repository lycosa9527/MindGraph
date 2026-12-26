<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRoute } from 'vue-router'

import { useEventListener } from '@vueuse/core'

import {
  ArrowLeft,
  LockKeyhole,
  PanelRightClose,
  PanelRightOpen,
  Pencil,
  ScanEye,
  Scissors,
  Tag,
} from '@lucide/vue'

import ClipInlineEditor from '@/components/clipTeaching/ClipInlineEditor.vue'
import ClipObservationOverlay from '@/components/clipTeaching/ClipObservationOverlay.vue'
import ClipResearchPanel from '@/components/clipTeaching/ClipResearchPanel.vue'
import ClipSliceTools from '@/components/clipTeaching/ClipSliceTools.vue'
import ClipTeachingComments from '@/components/clipTeaching/ClipTeachingComments.vue'
import ClipTeachingPlayer from '@/components/clipTeaching/ClipTeachingPlayer.vue'
import { useClipAnalysis } from '@/components/clipTeaching/useClipAnalysis'
import I18nText from '@/components/common/I18nText.vue'
import '@/components/trainingCenter/courseSpace.css'
import { useLanguage } from '@/composables/core/useLanguage'
import { isPlayableObservation } from '@/utils/clipObservation'
import {
  type ClipComment,
  type ClipLessonDetail,
  type ClipMark,
  type ClipSlice,
  fetchClipLesson,
  listClipComments,
} from '@/utils/clipTeachingApi'
import {
  type ClipClock,
  clipSequence,
  formatClock,
  sequencePosition,
} from '@/utils/clipTeachingTimeline'
import { activeCue } from '@/utils/trainingCenterStudy'

type Draft = { tool: ClipMark['kind'] | null; marks: ClipMark[] }
const route = useRoute()
const { t } = useLanguage()
const player = ref<InstanceType<typeof ClipTeachingPlayer>>()
const view = ref<HTMLElement>()
const panel = ref<InstanceType<typeof ClipResearchPanel>>()
const tools = ref<InstanceType<typeof ClipSliceTools>>()
const notes = ref<InstanceType<typeof ClipTeachingComments>>()
const lesson = ref<ClipLessonDetail>()
const comments = ref<ClipComment[]>([])
const failed = ref(false)
const editing = ref(false)
const dirty = ref(false)
const saving = ref(false)
const toolsReady = computed(
  () =>
    !!lesson.value?.editing_finished &&
    !!lesson.value.slices.length &&
    !dirty.value &&
    !saving.value
)
const expanded = ref(true)
const clock = ref<ClipClock>({ sliceId: '', sourceMs: 0, sequenceMs: 0 })
const duration = ref(0)
const selectedId = ref<number | null>(null)
const draft = ref<Draft | null>(null)
const filter = ref('')
const spans = computed(() => clipSequence(lesson.value?.slices ?? [], duration.value))
const reviewing = computed(() => (editing.value ? undefined : lesson.value))
const { status, statusKey, timeline, run } = useClipAnalysis(reviewing, spans)
const cue = computed(() => activeCue(timeline.value.cues, clock.value.sequenceMs))
const activity = computed(() => activeCue(timeline.value.activities, clock.value.sequenceMs))
const chapters = computed(() =>
  timeline.value.activities.map((row) => ({
    id: row.id,
    ms: row.start_ms,
    label: `${formatClock(row.start_ms)} · ${row.text}`,
    active: activity.value?.id === row.id,
  }))
)
const drawing = computed(() => (editing.value ? null : draft.value))
const locked = computed(() => !!drawing.value?.tool)
const rangeError = ref(false)
let loadGeneration = 0
let previewTimer: ReturnType<typeof setTimeout> | undefined

function canLeave() {
  return !saving.value && (!dirty.value || window.confirm(t('clipTeaching.editor.leave')))
}
onBeforeRouteLeave(canLeave)
onBeforeRouteUpdate((to, from) => to.params.id === from.params.id || canLeave())
useEventListener(window, 'beforeunload', (event) => {
  if (dirty.value || saving.value) event.preventDefault()
})

const anchored = computed(() => {
  const current = lesson.value
  if (!current || !duration.value) return []
  return comments.value.flatMap((note) => {
    if (
      !isPlayableObservation(note, current, duration.value) ||
      note.start_ms == null ||
      !note.slice_id
    )
      return []
    const ms = sequencePosition(spans.value, note.slice_id, note.start_ms)
    if (ms == null) return []
    return [{ note, ms, endMs: note.end_ms == null ? null : ms + note.end_ms - note.start_ms }]
  })
})
const visibleNotes = computed(() =>
  anchored.value
    .filter(({ note }) => !filter.value || note.tags.includes(filter.value))
    .sort((a, b) => b.ms - a.ms)
)
const activeNoteId = computed(() => {
  const now = clock.value.sequenceMs
  // Briefly follow each tag, then let the next spoken line take over, even in a long range.
  return visibleNotes.value.find(
    ({ ms }) => ms <= now && now - ms < 2200 && ms >= (cue.value?.start_ms ?? 0)
  )?.note.id
})
const markers = computed(() =>
  visibleNotes.value.map(({ note, ms, endMs }) => ({
    id: note.id,
    ms,
    endMs,
    label: `${formatClock(ms)} · ${note.author_name} ${note.tags.join(' ')} ${note.body}`,
    active:
      note.id === selectedId.value ||
      (clock.value.sequenceMs >= ms && clock.value.sequenceMs < (endMs ?? ms + 400)),
  }))
)
const frameMarks = computed(() => {
  if (drawing.value) return drawing.value.marks
  const item = anchored.value.find((row) => row.note.id === selectedId.value)
  if (!item || item.note.slice_id !== clock.value.sliceId) return []
  const now = clock.value.sequenceMs
  return now >= item.ms - 20 && now < (item.endMs ?? item.ms + 80) ? item.note.marks : []
})

function seek(ms: number) {
  if (locked.value) return
  selectedId.value = null
  player.value?.seek(ms, true)
}

function transcribe() {
  if (status.value === 'stale') {
    if (canLeave()) void load()
    return
  }
  expanded.value = true
  panel.value?.showTranscript()
  void run()
}

function replay(start: number, end: number) {
  if (editing.value || locked.value) return
  selectedId.value = null
  player.value?.seek(start, true, end)
}

function jumpChapter(id: number) {
  const row = timeline.value.activities[id]
  if (!row || locked.value) return
  expanded.value = true
  panel.value?.showActivities()
  seek(row.start_ms)
}

function savedSpan(start: number, end?: number, preferred = clock.value.sliceId) {
  const matches = spans.value.filter(
    (span) => span.start <= start && start < span.end && (end == null || end <= span.end)
  )
  return matches.find((span) => span.id === preferred) ?? matches[0]
}

const canTag = computed(() => duration.value > 0 && !!savedSpan(clock.value.sourceMs))

let resumeAt = 0
function changeTab(edit: boolean) {
  if (editing.value === edit || (!edit && !toolsReady.value)) return
  if (edit) resumeAt = clock.value.sequenceMs
  notes.value?.hideDrawing()
  selectedId.value = null
  rangeError.value = false
  editing.value = edit
}

function loaded(ms: number) {
  duration.value = ms
  if (resumeAt) {
    player.value?.seek(resumeAt)
    resumeAt = 0
  }
}

function finished(detail: ClipLessonDetail) {
  if (detail.id !== lesson.value?.id || detail.revision !== lesson.value.revision) return
  lesson.value = detail
  dirty.value = false
  saving.value = false
  expanded.value = true
  editing.value = false
}

async function select(note: ClipComment) {
  if (editing.value) return
  selectedId.value = note.id
  await nextTick()
  if (selectedId.value !== note.id) return
  const item = anchored.value.find((row) => row.note.id === note.id)
  if (item) player.value?.seek(item.ms, item.endMs != null, item.endMs ?? undefined)
}

function selectId(id: number) {
  const note = comments.value.find((row) => row.id === id)
  if (note) select(note)
}

function openLinkedNote() {
  const id = Number(route.query.observation)
  if (!id || !lesson.value || editing.value || (lesson.value.has_video && !duration.value)) return
  selectId(id)
}

async function compose(tag = '', range?: ClipSlice) {
  const current = lesson.value
  if (!current?.editing_finished || editing.value) return
  const start = range?.start_ms ?? clock.value.sourceMs
  const end = range ? (range.end_ms ?? duration.value) : undefined
  const span = savedSpan(start, end, range?.id)
  if (!span || (end != null && end <= start)) {
    rangeError.value = true
    return
  }
  player.value?.pause()
  rangeError.value = false
  selectedId.value = null
  player.value?.seek(span.offset + start - span.start)
  await nextTick()
  notes.value?.startAt({
    slice_id: span.id,
    source_version: current.source_version,
    start_ms: start,
    end_ms: end ?? null,
    tags: tag ? [tag] : [],
    marks: [],
  })
}

async function saved(detail: ClipLessonDetail) {
  if (detail.id !== lesson.value?.id) return
  const gen = ++loadGeneration
  clearTimeout(previewTimer)
  resumeAt = 0
  duration.value = 0
  if (detail.source_version !== lesson.value.source_version) {
    selectedId.value = null
    clock.value = { sliceId: '', sourceMs: 0, sequenceMs: 0 }
  }
  lesson.value = detail
  pollPreview(lesson.value, gen)
  refreshFailed.value = false
  rangeError.value = false
  // A saved split can move existing notes to a new occurrence.
  const previous = comments.value
  try {
    const threads = await listClipComments(detail.id)
    if (gen === loadGeneration && previous === comments.value) comments.value = threads
  } catch {
    if (gen === loadGeneration) refreshFailed.value = true
  }
}

const refreshFailed = ref(false)
function pollPreview(current: ClipLessonDetail, gen: number) {
  if (current.preview_status !== 'pending') return
  previewTimer = setTimeout(async () => {
    try {
      const data = await fetchClipLesson(current.id)
      if (gen !== loadGeneration) return
      current.preview_status = data.preview_status
      pollPreview(current, gen)
    } catch {
      if (gen === loadGeneration) current.preview_status = 'failed'
    }
  }, 2500)
}

async function load() {
  const gen = ++loadGeneration
  clearTimeout(previewTimer)
  lesson.value = undefined
  comments.value = []
  duration.value = 0
  draft.value = null
  filter.value = ''
  selectedId.value = null
  failed.value = false
  refreshFailed.value = false
  dirty.value = false
  rangeError.value = false
  expanded.value = true
  saving.value = false
  resumeAt = 0
  clock.value = { sliceId: '', sourceMs: 0, sequenceMs: 0 }
  const id = String(route.params.id)
  try {
    const [data, threads] = await Promise.all([fetchClipLesson(id), listClipComments(id)])
    if (gen !== loadGeneration) return
    comments.value = threads
    editing.value = data.has_video && (!data.editing_finished || !data.slices.length)
    lesson.value = data
    pollPreview(lesson.value, gen)
    openLinkedNote()
  } catch {
    if (gen === loadGeneration) failed.value = true
  }
}

watch(() => route.params.id, load, { immediate: true })
watch([() => route.query.observation, () => duration.value > 0], openLinkedNote)
watch(
  locked,
  (drawingNow) => {
    if (drawingNow)
      view.value?.querySelector('.clip-player')?.scrollIntoView?.({ block: 'nearest' })
  },
  { flush: 'post' }
)
onBeforeUnmount(() => {
  ++loadGeneration
  clearTimeout(previewTimer)
})
</script>

<template>
  <div
    class="course-space lesson-space min-h-0 flex-1"
    data-theme="Udacity"
  >
    <div
      class="room"
      :class="{ cutting: editing }"
    >
      <header>
        <RouterLink
          class="quiet"
          to="/clip-teaching"
          ><ArrowLeft :size="18" /><I18nText k="clipTeaching.title"
        /></RouterLink>
        <h1>{{ lesson?.title }}</h1>
        <nav v-if="lesson?.has_video">
          <button
            type="button"
            :aria-pressed="editing"
            @click="changeTab(true)"
          >
            <Scissors :size="16" /><I18nText k="clipTeaching.inline.edit" />
          </button>
          <button
            type="button"
            :aria-pressed="!editing"
            :disabled="!toolsReady"
            :title="toolsReady ? undefined : t('clipTeaching.editor.locked')"
            @click="changeTab(false)"
          >
            <ScanEye
              v-if="toolsReady"
              :size="16"
            />
            <LockKeyhole
              v-else
              :size="15"
            />
            <I18nText k="clipTeaching.tools.tab" />
          </button>
        </nav>
        <RouterLink
          v-if="lesson?.can_manage && !lesson.has_video"
          class="quiet"
          :to="`/clip-teaching/${lesson.id}/edit`"
        >
          <Pencil :size="16" /><I18nText k="clipTeaching.edit" />
        </RouterLink>
        <button
          v-if="lesson?.has_video && !editing"
          type="button"
          class="quiet"
          :aria-expanded="expanded"
          :aria-label="t('clipTeaching.togglePanel')"
          @click="expanded = !expanded"
        >
          <PanelRightClose
            v-if="expanded"
            :size="19"
          /><PanelRightOpen
            v-else
            :size="19"
          />
        </button>
      </header>
      <div
        v-if="failed"
        class="course-notice"
        role="alert"
      >
        <I18nText k="clipTeaching.loadFailed" />
        <button
          class="course-action"
          @click="load"
        >
          <I18nText k="clipTeaching.retry" />
        </button>
      </div>
      <div
        v-else-if="!lesson"
        class="course-notice"
        role="status"
      >
        <I18nText k="clipTeaching.loading" />
      </div>
      <div
        v-else
        class="columns"
        :class="{ expanded: expanded && lesson.has_video && !editing, editing }"
      >
        <section
          ref="view"
          class="view"
        >
          <ClipInlineEditor
            v-if="editing"
            :lesson="lesson"
            :initial-clock="clock"
            @saved="saved"
            @dirty="dirty = $event"
            @busy="saving = $event"
            @finished="finished"
          />
          <ClipTeachingPlayer
            v-else-if="lesson.has_video"
            ref="player"
            :lesson-id="lesson.id"
            :source-version="lesson.source_version"
            :slices="lesson.slices"
            :markers="markers"
            :chapters="chapters"
            :caption="timeline.cues.length ? (cue?.text ?? '') : undefined"
            :locked="locked"
            @duration="loaded"
            @time="clock = $event"
            @marker="selectId"
            @chapter="jumpChapter"
          >
            <ClipObservationOverlay
              :marks="frameMarks"
              :tool="drawing?.tool ?? null"
              @add="notes?.addMark($event)"
            />
          </ClipTeachingPlayer>
          <div
            v-else
            class="course-panel course-notice"
          >
            <I18nText k="clipTeaching.awaitingVideo" />
          </div>
          <section
            v-show="!editing"
            class="course-panel workbench"
          >
            <div class="below">
              <strong>
                <I18nText
                  :k="lesson.has_video ? 'clipTeaching.tools.tab' : 'clipTeaching.discussion'"
                />
              </strong>
              <button
                v-if="lesson.has_video && !editing"
                class="course-action"
                type="button"
                :disabled="!canTag"
                @click="compose()"
              >
                <Tag :size="16" /><I18nText k="clipTeaching.tagNow" />
              </button>
            </div>
            <div
              v-if="rangeError"
              class="warning"
              role="alert"
            >
              <I18nText k="clipTeaching.inline.outside" />
            </div>
            <div
              v-if="refreshFailed"
              class="warning"
              role="alert"
            >
              <I18nText k="clipTeaching.loadFailed" />
              <button
                class="quiet"
                @click="canLeave() && load()"
              >
                <I18nText k="clipTeaching.editor.reload" />
              </button>
            </div>
            <ClipSliceTools
              v-if="lesson.has_video && !editing"
              ref="tools"
              :clock="clock"
              :spans="spans"
              :cue="cue"
              :activity="activity"
              :status="status"
              :status-key="statusKey"
              :locked="locked || !duration"
              @observe="compose"
              @replay="replay"
              @transcribe="transcribe"
            />
            <h2
              v-if="lesson.has_video && !editing"
              class="discussion"
            >
              <I18nText k="clipTeaching.discussion" /> · {{ comments.length }}
            </h2>
            <ClipTeachingComments
              v-if="!lesson.has_video || lesson.editing_finished"
              ref="notes"
              :lesson="lesson"
              :comments="comments"
              :clock="clock"
              :duration="duration"
              :selected-id="selectedId"
              @pause="player?.pause()"
              @select="select"
              @updated="comments = $event"
              @posted="tools?.clear()"
              @drawing="draft = $event"
              @filter="filter = $event"
            />
          </section>
        </section>
        <ClipResearchPanel
          v-if="lesson.has_video && !editing"
          v-show="expanded"
          ref="panel"
          :lesson="lesson"
          :visible="expanded"
          :locked="locked"
          :can-tag="canTag"
          :spans="spans"
          :slice-id="clock.sliceId"
          :status="status"
          :status-key="statusKey"
          :cues="timeline.cues"
          :activities="timeline.activities"
          :cue-id="cue?.id"
          :activity-id="activity?.id"
          :observations="anchored"
          :active-note-id="activeNoteId"
          @run="run"
          @reload="canLeave() && load()"
          @seek="seek"
          @select="select"
          @tag="compose($event)"
        />
      </div>
    </div>
  </div>
</template>

<style scoped>
.course-space.lesson-space {
  overflow: auto;
}
.room {
  padding: clamp(8px, 1cqi, 16px);
}
header,
.below,
.quiet,
nav,
nav button {
  display: flex;
  align-items: center;
  gap: 8px;
}
header,
.below {
  flex-wrap: wrap;
  gap: 14px;
}
header {
  margin-bottom: 20px;
}
.cutting {
  min-height: 100%;
  padding-block: 8px;
}
.cutting,
.cutting .columns,
.cutting .view {
  display: flex;
  flex-direction: column;
}
.cutting .columns,
.cutting .view {
  flex: 1;
  margin: 0;
}
.cutting header {
  margin-bottom: 8px;
}
h1 {
  margin: 0;
  line-height: 1.35;
  font-size: clamp(17px, 2cqi, 22px);
  flex: 1;
  min-width: 140px;
}
.quiet {
  justify-content: center;
  min-height: 40px;
  min-width: 40px;
  padding: 8px;
  border-radius: 10px;
  text-decoration: none;
  font: inherit;
  background: white;
  color: var(--muted);
  border: 1px solid var(--line);
}
.quiet:not(:disabled):hover {
  background: #ecf2ff;
  color: var(--accent);
}
.quiet:disabled {
  opacity: 0.45;
}
.columns {
  display: grid;
  gap: 20px;
  align-items: start;
  grid-template-columns: minmax(0, 1fr);
}
.view {
  min-width: 0;
  width: 100%;
}
.workbench {
  margin-top: 14px;
}
.discussion {
  margin: 0 14px;
  padding-top: 12px;
  font-size: 14px;
  border-top: 1px solid var(--line);
}
.below {
  justify-content: space-between;
  gap: 6px;
  padding: 0 14px;
  border-bottom: 1px solid var(--line);
}
.below .course-action {
  margin: 6px 0;
  min-height: 36px;
  padding: 7px 12px;
}
.warning {
  padding: 10px 14px;
  color: #914911;
}
nav {
  gap: 12px;
}
nav button {
  justify-content: center;
  align-self: stretch;
  padding: 14px 4px;
  gap: 4px;
  border: 0;
  border-bottom: 3px solid transparent;
  background: none;
  color: var(--muted);
  font: inherit;
  font-weight: 600;
}
nav button[aria-pressed='true'] {
  color: var(--accent);
  border-bottom-color: currentColor;
}
nav button:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}
@container (min-width: 880px) {
  .columns.expanded {
    grid-template-columns: minmax(0, 1fr) clamp(324px, 29%, 520px);
  }
}
@container (width < 880px) {
  .columns.expanded .view {
    display: contents;
  }
  .columns.expanded .workbench {
    order: 2;
    margin-top: 0;
  }
  .columns.expanded .side {
    height: clamp(280px, 42vh, 440px);
    overflow-y: auto;
  }
  .columns.expanded :deep(.transcript) {
    min-height: 190px;
  }
}
@container (max-width:520px) {
  header {
    gap: 6px;
  }
  header h1 {
    order: 3;
    flex-basis: 100%;
    margin-top: 8px;
  }
  header a:first-child {
    margin-right: auto;
  }
  .columns {
    gap: 12px;
  }
  .below {
    padding: 0 8px;
    font-size: 13px;
  }
}
</style>
