<script setup lang="ts">
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'

import { Play, Trash2, X } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import {
  type ActivityRange,
  type CutCandidate,
  type CutRange,
  activityRanges,
  keptParts,
  suggestCuts,
} from '@/utils/clipAiCut'
import { type ClipSlice, type SpeechScan, scanClipSpeech } from '@/utils/clipTeachingApi'
import { type ClipSpan, formatClock } from '@/utils/clipTeachingTimeline'

const props = defineProps<{
  lessonId: string
  sourceVersion: number
  duration: number
  spans: ClipSpan[]
  slices: ClipSlice[]
}>()
const open = defineModel<boolean>('open', { required: true })
const emit = defineEmits<{
  preview: [range: CutRange]
  marks: [ranges: CutRange[]]
  activity: [ranges: ActivityRange[]]
  apply: [ranges: CutRange[]]
}>()
const { t } = useLanguage()
const scan = shallowRef<SpeechScan>()
const running = ref(false)
const scanned = ref(0)
const error = ref('')
const minimum = ref(15)
const choices = ref(new Map<number, boolean>())
const legend = ['voice', 'mixed', 'pause', 'quiet', 'review'] as const
const candidates = computed(() =>
  scan.value ? suggestCuts(props.spans, scan.value, minimum.value * 1000) : []
)
const checked = computed(() => candidates.value.filter(isChecked))
const activity = computed(() =>
  open.value && scan.value ? activityRanges(props.spans, scan.value, candidates.value) : []
)
const savedMs = computed(() =>
  checked.value.reduce((sum, range) => sum + range.end - range.start, 0)
)
const remaining = computed(() => keptParts(props.slices, props.spans, checked.value).length)
const invalid = computed(() => remaining.value === 0 || remaining.value > 500)
const all = computed(() => checked.value.length === candidates.value.length)
let controller: AbortController | undefined

function isChecked(range: CutCandidate): boolean {
  return choices.value.get(range.start) ?? !range.review
}

function toggleAll() {
  const select = !all.value
  choices.value = new Map(candidates.value.map(({ start }) => [start, select]))
}

async function analyze() {
  if (running.value || scan.value) return
  const request = new AbortController()
  controller = request
  running.value = true
  scanned.value = 0
  error.value = ''
  try {
    const result = await scanClipSpeech(
      props.lessonId,
      props.sourceVersion,
      request.signal,
      (ms) => {
        if (!request.signal.aborted) scanned.value = ms
      }
    )
    if (!request.signal.aborted) scan.value = result
  } catch (reason) {
    if (request.signal.aborted) return
    const code = reason instanceof Error ? reason.message : ''
    if (code === 'source_changed') error.value = 'clipTeaching.editor.stale'
    else if (code === 'busy') error.value = 'clipTeaching.aiCut.busy'
    else if (code === 'unavailable') error.value = 'clipTeaching.aiCut.unavailable'
    else if (code === 'storage_failed') error.value = 'clipTeaching.smartCut.storageFailed'
    else error.value = 'clipTeaching.aiCut.failed'
  } finally {
    if (controller === request) running.value = false
  }
}

function stop() {
  controller?.abort()
  running.value = false
}

watch([() => props.lessonId, () => props.sourceVersion], () => {
  stop()
  scan.value = undefined
  choices.value.clear()
  open.value = false
})
watch(
  open,
  (visible) => {
    if (visible) void analyze()
    else stop()
  },
  { immediate: true }
)
// Never carry a teacher's previous choices onto a rearranged timeline.
watch(
  () => props.spans.map((s) => `${s.id}:${s.start}:${s.end}`).join('/'),
  () => {
    choices.value.clear()
  }
)
watch([open, checked], () => emit('marks', open.value ? checked.value : []))
watch(activity, (ranges) => emit('activity', ranges))
onBeforeUnmount(stop)
</script>

<template>
  <section
    v-if="open"
    class="ai-cut"
    @keydown.stop
    @keydown.esc="open = false"
  >
    <div class="bar">
      <label>
        <I18nText k="clipTeaching.aiCut.threshold" />
        <select v-model.number="minimum">
          <option
            v-for="seconds in [5, 10, 15, 30, 60]"
            :key="seconds"
            :value="seconds"
          >
            {{ formatClock(seconds * 1000) }}
          </option>
        </select>
      </label>
      <template v-if="running">
        <span role="status"><I18nText k="clipTeaching.aiCut.scanning" /></span>
        <progress
          :value="scanned"
          :max="duration || 1"
        />
        <time>{{ formatClock(scanned) }} / {{ formatClock(duration) }}</time>
      </template>
      <template v-else-if="error">
        <span role="alert"><I18nText :k="error" /></span>
        <button
          type="button"
          @click="analyze"
        >
          <I18nText k="clipTeaching.retry" />
        </button>
      </template>
      <template v-else-if="candidates.length">
        <label>
          <input
            type="checkbox"
            :checked="all"
            :indeterminate="!all && checked.length > 0"
            @change="toggleAll"
          />
          <I18nText k="clipTeaching.aiCut.selectAll" />
        </label>
        <span role="status"
          ><I18nText
            k="clipTeaching.aiCut.summary"
            :params="{ count: checked.length, time: formatClock(savedMs) }"
        /></span>
        <button
          type="button"
          class="apply"
          :disabled="!checked.length || invalid"
          @click="emit('apply', checked)"
        >
          <Trash2 :size="14" /><I18nText k="clipTeaching.aiCut.remove" />
        </button>
      </template>
      <span
        v-else
        role="status"
        ><I18nText :k="scan?.has_speech ? 'clipTeaching.aiCut.none' : 'clipTeaching.aiCut.noVoice'"
      /></span>
      <button
        type="button"
        class="close"
        :aria-label="t('clipTeaching.closeSlide')"
        @click="open = false"
      >
        <X :size="16" />
      </button>
    </div>
    <div
      v-if="activity.length"
      class="legend"
    >
      <span
        v-for="kind in legend"
        :key="kind"
        :class="kind"
      >
        <I18nText
          :k="`clipTeaching.smartCut.${kind}`"
          dense
        />
      </span>
    </div>
    <template v-if="candidates.length">
      <div class="ranges">
        <div
          v-for="(range, index) in candidates"
          :key="range.start"
          class="range"
          :class="{ marked: isChecked(range), uncertain: range.review }"
        >
          <input
            type="checkbox"
            :aria-label="`${formatClock(range.start)} – ${formatClock(range.end)}`"
            :checked="isChecked(range)"
            @change="choices.set(range.start, !isChecked(range))"
          />
          <button
            type="button"
            :title="t('clipTeaching.aiCut.preview')"
            @click="emit('preview', range)"
          >
            <Play :size="13" />
            <I18nText
              v-if="range.review"
              k="clipTeaching.smartCut.review"
              dense
            />
            <span dir="ltr"
              >{{ index + 1 }} · {{ formatClock(range.start) }} – {{ formatClock(range.end) }}</span
            >
          </button>
        </div>
      </div>
      <p
        v-if="invalid"
        role="alert"
      >
        <I18nText k="clipTeaching.aiCut.limit" />
      </p>
      <p v-else><I18nText k="clipTeaching.smartCut.hint" /></p>
    </template>
  </section>
</template>

<style scoped>
.ai-cut {
  background: #192942;
  color: #dae9fa;
  border: 1px solid #354c69;
  border-radius: 8px;
  padding: 7px 10px;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}
.bar,
.legend,
.legend span,
.ranges,
.range,
label,
button {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}
.bar {
  gap: 6px 14px;
}
.legend {
  gap: 6px 14px;
  margin-top: 6px;
}
.legend > span::before {
  content: '';
  width: 10px;
  height: 10px;
  border-radius: 3px;
  background: var(--activity);
}
button,
select {
  border: 0;
  color: inherit;
  background: #304562;
  border-radius: 5px;
  padding: 5px 8px;
  min-height: 28px;
  font: inherit;
}
button:hover:not(:disabled) {
  background: #3c587b;
}
button:disabled {
  opacity: 0.45;
}
input,
progress {
  accent-color: #6dccff;
}
input {
  cursor: pointer;
}
.apply {
  background: #983e45;
  color: white;
}
.close {
  margin-inline-start: auto;
}
.ranges {
  margin-top: 6px;
  max-height: 108px;
  overflow: auto;
}
.range {
  padding-inline-start: 6px;
  border-radius: 6px;
  background: #243956;
}
.range.marked {
  background: #64373e;
}
.range.uncertain:not(.marked) {
  color: #ffbf75;
}
.range button {
  background: transparent;
}
p {
  margin: 5px 0 0;
  color: #b4c9e3;
}
[role='alert'] {
  color: #ffb598;
}
</style>
