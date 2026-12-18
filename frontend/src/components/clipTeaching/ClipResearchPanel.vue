<script setup lang="ts">
import { computed, ref, watch } from 'vue'

import { Captions, LoaderCircle, Sparkles, Tag } from '@lucide/vue'

import ClipTeachingSlideStrip from '@/components/clipTeaching/ClipTeachingSlideStrip.vue'
import I18nText from '@/components/common/I18nText.vue'
import CourseCaptions from '@/components/trainingCenter/CourseCaptions.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { type TimedObservation, teachingTags } from '@/utils/clipObservation'
import type { ClipComment, ClipLessonDetail } from '@/utils/clipTeachingApi'
import { type ClipSpan, formatClock, sequenceLength } from '@/utils/clipTeachingTimeline'
import type { LessonCue } from '@/utils/trainingCenterStudy'

import type { Activity, AnalysisStatus } from './useClipAnalysis'

const props = defineProps<{
  lesson: ClipLessonDetail
  visible: boolean
  locked: boolean
  status: AnalysisStatus
  statusKey: string
  cues: LessonCue[]
  activities: Activity[]
  cueId?: number
  activityId?: number
  spans: ClipSpan[]
  sliceId: string
  observations: TimedObservation[]
  activeNoteId?: number
  canTag: boolean
}>()
const emit = defineEmits<{
  run: []
  seek: [ms: number]
  select: [comment: ClipComment]
  tag: [label: string]
  reload: []
}>()
const { t } = useLanguage()
type Tab = 'captions' | 'activities' | 'tags' | 'slides'
const tab = ref<Tab>('captions')
const tabs = computed(() => {
  const items: Tab[] = ['captions', 'activities', 'tags']
  if (props.lesson.has_deck) items.push('slides')
  return items
})
const filter = ref('')
const tagged = computed(() =>
  props.observations
    .filter(({ note }) => note.tags.length || note.marks.length)
    .sort((a, b) => a.ms - b.ms)
)
const tags = computed(() => [...new Set(tagged.value.flatMap(({ note }) => note.tags))])
const filtered = computed(() =>
  tagged.value.filter(({ note }) => !filter.value || note.tags.includes(filter.value))
)
watch(tags, (values) => {
  if (!values.includes(filter.value)) filter.value = ''
})
const waiting = computed(() => ['loading', 'processing'].includes(props.status))
// Course cue ids start at zero. Negative ids let a tag in a pause stand on its
// own without attaching it to a sentence or changing that sentence's timestamp.
const notesById = computed(() => new Map(props.observations.map(({ note }) => [-note.id, note])))
const lines = computed(() => {
  const notes = props.observations.map(({ note, ms, endMs }) => ({
    id: -note.id,
    start_ms: ms,
    end_ms: endMs ?? ms + 1,
    text: [note.author_name, ...note.tags, note.body].join(' '),
  }))
  return [...props.cues, ...notes].sort((a, b) => a.start_ms - b.start_ms)
})
const followId = computed(() => (props.activeNoteId == null ? props.cueId : -props.activeNoteId))
function selectLine(cue: LessonCue) {
  if (props.locked) return
  const note = notesById.value.get(cue.id)
  if (note) emit('select', note)
  else emit('seek', cue.start_ms)
}
const chapterList = ref<HTMLElement>()
watch(
  [() => props.activityId, tab, () => props.visible],
  () => {
    const list = chapterList.value
    if (!list || tab.value !== 'activities' || !props.visible) return
    const active = list.querySelector<HTMLElement>('[aria-current="step"]')
    if (
      active &&
      (active.offsetTop < list.scrollTop ||
        active.offsetTop + active.offsetHeight > list.scrollTop + list.clientHeight)
    ) {
      list.scrollTop = active.offsetTop
    }
  },
  { flush: 'post' }
)
defineExpose({
  showTranscript: () => {
    tab.value = 'captions'
  },
  showActivities: () => {
    tab.value = 'activities'
  },
})
</script>

<template>
  <aside class="course-panel side">
    <nav>
      <button
        v-for="item in tabs"
        :key="item"
        type="button"
        :aria-pressed="tab === item"
        @click="tab = item"
      >
        <I18nText
          :k="item === 'captions' ? 'clipTeaching.tools.feed' : `clipTeaching.${item}`"
          dense
        />
        <small v-if="item === 'tags' && tagged.length">{{ tagged.length }}</small>
        <small v-if="item === 'activities' && activities.length">{{ activities.length }}</small>
      </button>
    </nav>
    <template v-if="tab === 'captions' || tab === 'activities'">
      <div
        v-if="status !== 'ready' && lesson.has_video"
        class="status"
        role="status"
      >
        <LoaderCircle
          v-if="waiting"
          class="spin"
          :size="19"
        />
        <Sparkles
          v-else
          :size="19"
        />
        <div>
          <strong v-if="status === 'idle'"><I18nText k="clipTeaching.analysis.heading" /></strong>
          <p><I18nText :k="statusKey" /></p>
          <button
            v-if="!waiting"
            type="button"
            class="course-action"
            @click="status === 'stale' ? emit('reload') : emit('run')"
          >
            <I18nText
              :k="
                status === 'idle'
                  ? 'clipTeaching.tools.transcribe'
                  : status === 'stale'
                    ? 'clipTeaching.editor.reload'
                    : 'clipTeaching.retry'
              "
            />
          </button>
        </div>
      </div>
      <div
        v-if="activities.length && tab === 'captions' && activityId != null"
        class="now"
      >
        <button
          type="button"
          @click="tab = 'activities'"
        >
          <Sparkles :size="16" />
          <I18nText
            k="clipTeaching.activityN"
            :params="{ n: activityId + 1 }"
          />
          <strong>{{ activities[activityId]?.text }}</strong>
        </button>
      </div>
    </template>
    <CourseCaptions
      v-if="lines.length"
      v-show="tab === 'captions'"
      class="transcript"
      :inert="locked"
      :visible="visible && tab === 'captions'"
      :search-label="t('clipTeaching.tools.search')"
      :cues="lines"
      :active-id="followId"
      :furthest-ms="sequenceLength(spans)"
      @select="selectLine"
    >
      <template #line="{ cue }">
        <span
          v-if="cue.id < 0"
          class="feed-note"
        >
          <b>{{ notesById.get(cue.id)?.author_name }}</b>
          <span
            v-for="tag in notesById.get(cue.id)?.tags"
            :key="tag"
            class="feed-tag"
            >{{ tag }}</span
          >
          <I18nText
            v-if="notesById.get(cue.id)?.marks.length"
            k="clipTeaching.note.marks"
            :params="{ count: notesById.get(cue.id)?.marks.length ?? 0 }"
          />
          <span
            v-if="notesById.get(cue.id)?.body"
            class="excerpt"
            >{{ notesById.get(cue.id)?.body }}</span
          >
        </span>
        <span
          v-else
          :class="{ speaking: cueId === cue.id }"
          >{{ cue.text }}</span
        >
      </template>
    </CourseCaptions>
    <p
      v-else-if="tab === 'captions' && status === 'ready'"
      class="empty"
    >
      <Captions :size="18" /><I18nText k="clipTeaching.analysis.noCues" />
    </p>
    <div
      v-show="tab === 'activities' || (tab === 'captions' && !lines.length)"
      ref="chapterList"
      class="list"
    >
      <template v-if="activities.length && tab === 'activities'">
        <h3><Sparkles :size="15" /><I18nText k="clipTeaching.analysis.generated" /></h3>
        <button
          v-for="row in activities"
          :key="row.id"
          type="button"
          class="row"
          :disabled="locked"
          :aria-current="activityId === row.id ? 'step' : undefined"
          @click="emit('seek', row.start_ms)"
        >
          <time>{{ formatClock(row.start_ms) }}</time>
          <span
            ><small
              ><I18nText
                k="clipTeaching.activityN"
                :params="{ n: row.id + 1 }"
            /></small>
            <strong>{{ row.text }}</strong>
            <small v-if="row.summary">{{ row.summary }}</small>
          </span>
        </button>
      </template>
      <h3><I18nText k="clipTeaching.outline" /> · {{ formatClock(sequenceLength(spans)) }}</h3>
      <button
        v-for="span in spans"
        :key="span.id"
        type="button"
        class="row"
        :disabled="locked"
        :aria-current="span.id === sliceId ? 'true' : undefined"
        @click="emit('seek', span.offset)"
      >
        <time>{{ formatClock(span.offset) }}</time>
        <span
          ><strong
            ><template v-if="span.title">{{ span.title }}</template
            ><I18nText
              v-else
              k="clipTeaching.editor.source"
          /></strong>
          <small>{{ formatClock(span.end - span.start) }}</small></span
        >
      </button>
    </div>
    <div
      v-show="tab === 'tags'"
      class="list"
    >
      <h3><Tag :size="15" /><I18nText k="clipTeaching.tagNow" /></h3>
      <div class="chips">
        <button
          v-for="key in teachingTags"
          :key="key"
          type="button"
          :disabled="!canTag"
          @click="emit('tag', t(`clipTeaching.note.${key}`))"
        >
          <I18nText :k="`clipTeaching.note.${key}`" />
        </button>
        <button
          type="button"
          :disabled="!canTag"
          @click="emit('tag', '')"
        >
          + <I18nText k="clipTeaching.note.custom" />
        </button>
      </div>
      <h3><I18nText k="clipTeaching.tagged" /> · {{ tagged.length }}</h3>
      <div
        v-if="tags.length"
        class="chips"
      >
        <button
          v-for="tag in tags"
          :key="tag"
          type="button"
          :aria-pressed="filter === tag"
          @click="filter = filter === tag ? '' : tag"
        >
          {{ tag }}
        </button>
      </div>
      <p
        v-if="!filtered.length"
        class="empty"
      >
        <I18nText k="clipTeaching.tagsEmpty" />
      </p>
      <button
        v-for="{ note, ms } in filtered"
        :key="note.id"
        type="button"
        class="row"
        :aria-current="activeNoteId === note.id ? 'time' : undefined"
        @click="emit('select', note)"
      >
        <time>{{ formatClock(ms) }}</time>
        <span>
          <strong v-if="note.tags.length">{{ note.tags.join(' · ') }}</strong>
          <I18nText
            v-if="note.marks.length"
            k="clipTeaching.note.marks"
            :params="{ count: note.marks.length }"
          />
          <small>{{ note.author_name }} {{ note.body }}</small>
        </span>
      </button>
    </div>
    <ClipTeachingSlideStrip
      v-if="lesson.has_deck"
      v-show="tab === 'slides'"
      class="list"
      :lesson-id="lesson.id"
      :status="lesson.preview_status"
      :can-edit="false"
      :busy="false"
    />
  </aside>
</template>

<style scoped>
.side {
  display: flex;
  flex-direction: column;
  overflow: hidden;
  height: clamp(400px, 62vh, 760px);
}
@container (min-width: 880px) {
  .side {
    position: sticky;
    top: 12px;
    height: min(85vh, calc(37cqi + 285px));
  }
}
nav,
.chips,
h3,
.status,
.now button,
.row,
.empty {
  display: flex;
  align-items: center;
  gap: 8px;
}
nav {
  border-bottom: 1px solid var(--line);
  gap: 0;
}
button:not(.course-action) {
  font: inherit;
  color: inherit;
  background: none;
  border: 0;
}
nav button:not(.course-action) {
  flex: 1;
  align-self: stretch;
  padding: 14px 3px;
  border-bottom: 3px solid transparent;
  color: var(--muted);
  font-weight: 600;
}
nav small {
  margin-inline-start: 4px;
}
nav button[aria-pressed='true']:not(.course-action) {
  border-bottom-color: currentColor;
  color: var(--accent);
}
.status,
.now {
  background: #f2f6ff;
  color: #264a9f;
  padding: 14px;
  border-radius: 12px;
  margin: 12px 12px 0;
}
.status,
.row {
  align-items: flex-start;
}
.status svg,
.now svg {
  flex-shrink: 0;
}
.status p {
  margin: 2px 0;
  color: var(--muted);
}
.status .course-action {
  margin-top: 10px;
  min-height: 36px;
  padding: 7px 12px;
}
.now button {
  text-align: start;
  padding: 0;
}
.transcript {
  min-height: 0;
  flex: 1;
  display: flex;
  flex-direction: column;
}
.transcript :deep(.lines) {
  max-height: none;
}
.transcript :deep(.lines > button > span) {
  min-width: 0;
}
.speaking {
  color: var(--accent);
  font-weight: 600;
}
.feed-note {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 5px;
  font-size: 13px;
  padding-inline-start: 9px;
  border-inline-start: 3px solid #47a699;
}
.feed-tag {
  padding: 1px 6px;
  background: #e0f4ef;
  color: #165f54;
  border-radius: 6px;
}
.excerpt {
  flex-basis: 100%;
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.list {
  overflow: auto;
  padding: 12px;
  position: relative;
}
.row {
  width: 100%;
  padding: 12px 10px;
  border-radius: 10px;
  text-align: start;
  gap: 14px;
}
.row span {
  min-width: 0;
  display: grid;
  gap: 3px;
}
.row small,
.empty {
  color: var(--muted);
  font-size: 13px;
}
.empty {
  padding: 8px;
}
time {
  color: var(--accent);
  font-variant-numeric: tabular-nums;
  font-size: 13px;
}
.row:hover {
  background: #f6f8fc;
}
.row[aria-current],
.chips button[aria-pressed='true'] {
  background: #edf3ff;
  color: var(--accent);
}
h3 {
  font-size: 13px;
  margin: 10px 5px;
  color: var(--muted);
}
.chips {
  flex-wrap: wrap;
  margin: 12px 4px 20px;
}
.chips button:not(.course-action) {
  border: 1px solid var(--line);
  border-radius: 9px;
  padding: 6px 9px;
  color: #17665f;
}
.chips button:hover {
  border-color: currentColor;
}
button:disabled {
  opacity: 0.55;
}
@media (prefers-reduced-motion: no-preference) {
  .spin {
    animation: rotate 1s linear infinite;
  }
  @keyframes rotate {
    to {
      transform: rotate(360deg);
    }
  }
}
</style>
