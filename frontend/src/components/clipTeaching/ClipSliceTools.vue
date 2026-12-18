<script setup lang="ts">
import { computed, ref, watch } from 'vue'

import { AudioLines, Captions, ListVideo, Play, Tag, X } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { observationStamp, teachingTags } from '@/utils/clipObservation'
import type { ClipSlice } from '@/utils/clipTeachingApi'
import type { ClipClock, ClipSpan } from '@/utils/clipTeachingTimeline'
import type { LessonCue } from '@/utils/trainingCenterStudy'

import type { AnalysisStatus } from './useClipAnalysis'

const props = defineProps<{
  clock: ClipClock
  spans: ClipSpan[]
  cue?: LessonCue
  activity?: LessonCue
  status: AnalysisStatus
  statusKey: string
  locked: boolean
}>()
const emit = defineEmits<{
  transcribe: []
  replay: [start: number, end: number]
  observe: [tag: string, range?: ClipSlice]
}>()
const { t } = useLanguage()
const start = ref<number>()
const end = ref<number>()
const current = computed(() => props.spans.find((s) => s.id === props.clock.sliceId))
const available = computed(() => !!current.value && !props.locked)
const selected = computed<ClipSlice | undefined>(() => {
  const from = start.value
  const to = end.value
  if (from == null || to == null || to <= from) return
  const span = props.spans.find((s) => s.offset <= from && to <= s.offset + s.end - s.start)
  if (!span) return
  return {
    id: span.id,
    title: span.title,
    start_ms: span.start + from - span.offset,
    end_ms: span.start + to - span.offset,
  }
})
const incomplete = computed(() => start.value != null && !selected.value)
const pending = computed(() => props.status === 'processing' || props.status === 'loading')
const buttonKey = computed(() => {
  switch (props.status) {
    case 'ready':
      return 'clipTeaching.tools.open'
    case 'idle':
      return 'clipTeaching.tools.transcribe'
    case 'stale':
      return 'clipTeaching.editor.reload'
    case 'unavailable':
    case 'failed':
      return 'clipTeaching.retry'
    default:
      return props.statusKey
  }
})

function clear() {
  start.value = end.value = undefined
}

function captureStart() {
  start.value = props.clock.sequenceMs
  end.value = undefined
}

function capture(cue: LessonCue) {
  start.value = cue.start_ms
  end.value = cue.end_ms
}

function replay() {
  if (!selected.value || start.value == null || end.value == null) return
  emit('replay', start.value, end.value)
}

function tag(label: string) {
  if (incomplete.value || !available.value) return
  emit('observe', label, selected.value)
}

watch(() => props.spans, clear)
defineExpose({ clear })
</script>

<template>
  <section class="slice-tools">
    <div class="tool-row">
      <button
        class="audio"
        type="button"
        :disabled="pending"
        @click="emit('transcribe')"
      >
        <AudioLines :size="17" /><I18nText :k="buttonKey" />
      </button>
      <button
        type="button"
        :disabled="!available || !cue"
        @click="cue && capture(cue)"
      >
        <Captions :size="16" /><I18nText k="clipTeaching.tools.sentence" />
      </button>
      <button
        type="button"
        :disabled="!available || !activity"
        @click="activity && capture(activity)"
      >
        <ListVideo :size="16" /><I18nText k="clipTeaching.tools.activity" />
      </button>
    </div>
    <div class="tool-row selection">
      <button
        type="button"
        :disabled="!available"
        @click="captureStart"
      >
        <I18nText k="clipTeaching.trimStart" />
        <time v-if="start != null">{{ observationStamp(start) }}</time>
      </button>
      <button
        type="button"
        :disabled="!available || start == null || clock.sequenceMs <= start"
        @click="end = clock.sequenceMs"
      >
        <I18nText k="clipTeaching.trimEnd" />
        <time v-if="end != null">{{ observationStamp(end) }}</time>
      </button>
      <button
        type="button"
        :disabled="!selected || locked"
        @click="replay"
      >
        <Play :size="14" /><I18nText k="clipTeaching.note.replay" />
      </button>
      <button
        v-if="selected"
        type="button"
        :disabled="locked"
        @click="tag('')"
      >
        <I18nText k="clipTeaching.inline.observe" />
      </button>
      <button
        v-if="start != null"
        type="button"
        :aria-label="t('clipTeaching.tools.clear')"
        @click="clear"
      >
        <X :size="16" />
      </button>
      <span
        v-if="incomplete"
        role="status"
      >
        <I18nText :k="end == null ? 'clipTeaching.tools.markEnd' : 'clipTeaching.inline.outside'" />
      </span>
    </div>
    <div class="tool-row presets">
      <strong
        ><Tag :size="15" /><I18nText
          :k="selected ? 'clipTeaching.tools.tagRange' : 'clipTeaching.tagNow'"
      /></strong>
      <button
        v-for="key in teachingTags"
        :key="key"
        type="button"
        :disabled="!available || incomplete"
        @click="tag(t(`clipTeaching.note.${key}`))"
      >
        <I18nText :k="`clipTeaching.note.${key}`" />
      </button>
      <button
        type="button"
        :disabled="!available || incomplete"
        @click="tag('')"
      >
        + <I18nText k="clipTeaching.note.custom" />
      </button>
    </div>
  </section>
</template>

<style scoped>
.slice-tools {
  display: grid;
  gap: 10px;
  padding: 14px;
  font-size: 13px;
}
.tool-row,
button,
strong {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}
strong {
  margin-inline-end: 4px;
}
button {
  padding: 6px 10px;
  min-height: 34px;
  background: white;
  color: var(--muted);
  border: 1px solid var(--line);
  border-radius: 9px;
  font: inherit;
}
.audio {
  color: var(--accent);
  background: #eef4ff;
  border-color: #cfdffc;
  font-weight: 600;
}
.selection {
  color: var(--muted);
}
time {
  font-variant-numeric: tabular-nums;
  color: var(--accent);
}
.presets {
  padding-block-start: 10px;
  border-top: 1px solid var(--line);
}
.presets button {
  color: #17665f;
  background: #f2faf8;
  border-color: #d1ebe5;
}
button:disabled {
  opacity: 0.5;
}
button:enabled:hover {
  border-color: currentColor;
}
</style>
