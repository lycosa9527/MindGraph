<script setup lang="ts">
import { computed, ref, watch } from 'vue'

import { useElementSize } from '@vueuse/core'

import { Eye, EyeOff, Link2, Volume2, VolumeX } from '@lucide/vue'

import { useClipWaveform, waveformPath } from '@/components/clipTeaching/useClipWaveform'
import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import type { ActivityRange, CutRange } from '@/utils/clipAiCut'
import { editorClock } from '@/utils/clipEditor'
import type { ClipSlice } from '@/utils/clipTeachingApi'
import {
  type ClipSpan,
  clockAt,
  formatClock,
  seekMsForRatio,
  sequenceLength,
} from '@/utils/clipTeachingTimeline'

const props = defineProps<{
  lessonId?: string
  sourceVersion?: number
  slices: ClipSlice[]
  spans: ClipSpan[]
  active: number
  position: number
  marks?: CutRange[]
  activity?: ActivityRange[]
}>()
const emit = defineEmits<{
  select: [slice: ClipSlice, ms: number]
  move: [from: number, to: number]
}>()
const zoom = defineModel<number>('zoom', { required: true })
const videoHidden = defineModel<boolean>('videoHidden', { default: false })
const audioMuted = defineModel<boolean>('audioMuted', { default: false })
const { t } = useLanguage()
const lanes = computed(() => [
  {
    code: 'V1',
    className: 'track',
    labelKey: 'clipTeaching.editor.videoTrack',
    action: t(
      videoHidden.value ? 'clipTeaching.editor.showVideo' : 'clipTeaching.editor.hideVideo'
    ),
    icon: videoHidden.value ? EyeOff : Eye,
    off: videoHidden.value,
    toggle: () => (videoHidden.value = !videoHidden.value),
  },
  {
    code: 'A1',
    className: 'audio-track',
    labelKey: 'clipTeaching.editor.audioTrack',
    action: t(audioMuted.value ? 'clipTeaching.unmute' : 'clipTeaching.mute'),
    icon: audioMuted.value ? VolumeX : Volume2,
    off: audioMuted.value,
    toggle: () => (audioMuted.value = !audioMuted.value),
  },
])
const dragging = ref(-1)
const over = ref(-1)
const scroller = ref<HTMLElement>()
const { width } = useElementSize(scroller, undefined, { box: 'border-box' })
const trackWidth = computed(() => `${zoom.value * 100}%`)
const bands = computed(() => {
  const lines = new Map<string, string[]>()
  for (const { kind, start, end } of props.activity ?? []) {
    if (!lines.has(kind)) lines.set(kind, [])
    lines.get(kind)?.push(`M${start} 0.5H${end}`)
  }
  return Array.from(lines, ([kind, parts]) => ({ kind, d: parts.join('') }))
})
const total = computed(() => sequenceLength(props.spans))
const ready = computed(() => props.spans.length === props.slices.length && total.value > 0)
const { wave, status, retry } = useClipWaveform(props)
const paths = computed(() => {
  const audio = wave.value
  if (!audio || !ready.value || !width.value) return []
  const scale = (width.value * zoom.value) / total.value
  return props.spans.map((span) => waveformPath(audio, span, (span.end - span.start) * scale))
})
const progress = computed(() =>
  ready.value ? Math.min(1, Math.max(0, props.position / total.value)) : 0
)

// Use the same time scale for every edge, tick and the playhead. No minimum clip width.
function percent(ms: number): string {
  return `${(ms / total.value) * 100}%`
}

const items = computed(() =>
  props.slices.map((slice, index) => {
    const span = ready.value ? props.spans[index] : null
    const length = span ? span.end - span.start : 0
    const name = slice.title || t('clipTeaching.editor.sliceN', { n: index + 1 })
    const label = `${index + 1}. ${name}`
    const duration = length ? editorClock(length) : '—'
    return {
      slice,
      label,
      length,
      duration,
      title: span
        ? `${label} · ${editorClock(span.offset)} → ${editorClock(span.offset + length)} · ${duration}`
        : label,
      style: span ? { left: percent(span.offset), width: percent(length) } : undefined,
    }
  })
)
const ruler = computed(() => {
  if (!ready.value) return null
  const pixels = Math.max(1, width.value * zoom.value)
  // Leave space for timecodes, and step in whole seconds/minutes when possible.
  const minStep = Math.max(1, (total.value * 88) / pixels)
  const unit = minStep >= 60000 ? 60000 : 1
  const scale = unit * 10 ** Math.floor(Math.log10(minStep / unit))
  const step = [1, 2, 5, 10].map((n) => n * scale).find((ms) => ms >= minStep) ?? scale * 10
  const ticks = []
  for (let ms = 0; ms < total.value; ms += step) {
    if (ms && (1 - ms / total.value) * pixels < 76) break
    ticks.push({ left: percent(ms), label: step < 1000 ? editorClock(ms) : formatClock(ms) })
  }
  return { ticks, minor: percent(step / 5) }
})

function seek(ms: number): void {
  const target = clockAt(props.spans, Math.min(ms, total.value - 1))
  const slice = props.slices.find((item) => item.id === target?.sliceId)
  if (target && slice) emit('select', slice, target.sourceMs)
}

function onRulerKey(event: KeyboardEvent): void {
  if (event.altKey || event.ctrlKey || event.metaKey) return
  const delta = event.shiftKey ? 1 : 1000
  const times: Record<string, number> = {
    ArrowLeft: props.position - delta,
    ArrowRight: props.position + delta,
    Home: 0,
    End: total.value,
  }
  if (typeof times[event.key] === 'number') {
    event.preventDefault()
    seek(times[event.key])
  }
}

function choose(event: MouseEvent, slice: ClipSlice, length: number): void {
  const rect = (event.currentTarget as HTMLElement).getBoundingClientRect()
  const ratio = event.detail && rect.width ? (event.clientX - rect.left) / rect.width : 0
  const offset = Math.min(seekMsForRatio(ratio, 0, length), Math.max(0, length - 1))
  emit('select', slice, slice.start_ms + offset)
}

function startDrag(event: DragEvent, index: number): void {
  dragging.value = index
  if (event.dataTransfer) {
    event.dataTransfer.effectAllowed = 'move'
    event.dataTransfer.setData('text/plain', props.slices[index].id)
  }
}

function drop(to: number): void {
  move(dragging.value, to)
  dragging.value = over.value = -1
}

function move(from: number, to: number): void {
  if (from !== to && props.slices[from] && props.slices[to]) emit('move', from, to)
}

watch(
  [progress, () => props.active, zoom, width],
  () => {
    const viewport = scroller.value
    if (!viewport || !ready.value || dragging.value !== -1) return
    const size = viewport.clientWidth
    const x = progress.value * zoom.value * size
    if (x < viewport.scrollLeft || x >= viewport.scrollLeft + size) {
      viewport.scrollLeft = Math.max(0, x - size / 2)
    }
  },
  { flush: 'post' }
)
</script>

<template>
  <section class="timeline">
    <div class="bar">
      <strong><I18nText k="clipTeaching.editor.track" /></strong>
      <output
        v-if="ready"
        dir="ltr"
        aria-live="off"
      >
        <b>{{ editorClock(position) }}</b> / {{ editorClock(total) }}
      </output>
      <span
        v-if="status !== 'idle'"
        role="status"
        class="wave-status"
      >
        <I18nText
          v-if="status === 'loading'"
          k="clipTeaching.waveform.loading"
          dense
        />
        <template v-else>
          <I18nText
            k="clipTeaching.waveform.failed"
            dense
          />
          <button
            type="button"
            @click="retry"
          >
            <I18nText
              k="clipTeaching.retry"
              dense
            />
          </button>
        </template>
      </span>
      <label>
        <I18nText
          k="clipTeaching.editor.zoom"
          dense
        />
        <input
          v-model.number="zoom"
          type="range"
          dir="ltr"
          min="1"
          max="12"
          step="1"
        />
        <span dir="ltr">{{ zoom }}×</span>
      </label>
    </div>
    <div
      v-if="items.length"
      class="tracks"
      dir="ltr"
    >
      <div class="headers">
        <Link2
          :size="15"
          aria-hidden="true"
        />
        <button
          v-for="lane in lanes"
          :key="lane.code"
          type="button"
          :aria-label="`${t(lane.labelKey)} · ${lane.action}`"
          :title="`${t(lane.labelKey)} · ${lane.action}`"
          :aria-pressed="lane.off"
          @click="lane.toggle"
        >
          {{ lane.code }}
          <component
            :is="lane.icon"
            :size="16"
            aria-hidden="true"
          />
        </button>
      </div>
      <div
        ref="scroller"
        class="scroller"
      >
        <div
          class="ruler"
          :style="{ width: trackWidth, '--minor': ruler?.minor }"
        >
          <template v-if="ruler">
            <span
              v-for="tick in ruler.ticks"
              :key="tick.left"
              aria-hidden="true"
              :style="{ left: tick.left }"
              >{{ tick.label }}</span
            >
            <input
              type="range"
              min="0"
              :max="total"
              step="1"
              :value="position"
              :aria-label="t('clipTeaching.editor.track')"
              :aria-valuetext="editorClock(position)"
              @input="seek(($event.target as HTMLInputElement).valueAsNumber)"
              @keydown="onRulerKey"
            />
          </template>
        </div>
        <div
          v-for="lane in lanes"
          :key="lane.code"
          v-memo="[lane, items, active, zoom, dragging, over, paths, bands]"
          class="lane"
          :class="[lane.className, { off: lane.off, untimed: !ready, classified: bands.length }]"
          :style="{ width: trackWidth }"
          role="group"
          :aria-label="t(lane.labelKey)"
        >
          <button
            v-for="({ slice, label, length, title, duration, style }, i) in items"
            :key="slice.id"
            type="button"
            :style="style"
            :aria-pressed="i === active"
            :class="{ target: over === i && dragging !== i, moving: dragging === i }"
            :title="title"
            draggable="true"
            aria-keyshortcuts="Alt+ArrowLeft Alt+ArrowRight"
            @dragstart="startDrag($event, i)"
            @dragover.prevent="over = dragging < 0 ? -1 : i"
            @dragend="dragging = over = -1"
            @drop.prevent="drop(i)"
            @click="choose($event, slice, length)"
            @keydown.alt.left.exact.prevent="move(i, i - 1)"
            @keydown.alt.right.exact.prevent="move(i, i + 1)"
          >
            <span class="caption">
              <b dir="auto">{{ label }}</b>
              <span>{{ duration }}</span>
            </span>
            <svg
              v-if="lane.code === 'A1' && paths[i]?.d"
              class="waveform"
              aria-hidden="true"
              preserveAspectRatio="none"
              :viewBox="paths[i].viewBox"
            >
              <path
                :d="paths[i].d"
                stroke="currentColor"
                stroke-width="1.1"
              />
            </svg>
          </button>
          <svg
            v-if="lane.code === 'A1' && ready && bands.length"
            class="activity-strip"
            :viewBox="`0 0 ${total} 1`"
            preserveAspectRatio="none"
            aria-hidden="true"
          >
            <path
              v-for="band in bands"
              :key="band.kind"
              :class="band.kind"
              :d="band.d"
            />
          </svg>
        </div>
        <div
          v-if="ready"
          class="playhead-layer"
          :style="{ width: trackWidth }"
          aria-hidden="true"
        >
          <div
            v-if="marks?.length"
            v-memo="[marks, total]"
            class="cut-marks"
          >
            <i
              v-for="mark in marks"
              :key="mark.start"
              :style="{ left: percent(mark.start), width: percent(mark.end - mark.start) }"
            />
          </div>
          <i
            class="cursor"
            :style="{ left: `${progress * 100}%` }"
          />
        </div>
      </div>
    </div>
    <p>
      <I18nText
        v-if="items.length"
        k="clipTeaching.editor.trackHint"
      /><I18nText
        v-else
        k="clipTeaching.editor.empty"
      />
    </p>
  </section>
</template>

<style scoped>
.timeline {
  --video: #95d5ff;
  --audio: #83e4ce;
  --dim: #adbed4;
  --edge: #2c3c54;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  min-width: 0;
  container-type: inline-size;
  border: 1px solid var(--edge);
  border-radius: 10px;
  background: #111b2c;
  color: #eff6ff;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}
.bar,
label {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 10px;
}
.bar {
  padding: 9px 12px;
  border-bottom: 1px solid var(--edge);
}
.wave-status {
  color: var(--dim);
}
.wave-status button {
  margin-inline-start: 6px;
  color: var(--audio);
  background: transparent;
  text-decoration: underline;
}
strong {
  font-size: 13px;
}
label {
  margin-inline-start: auto;
  max-width: 100%;
}
label,
output,
p {
  color: var(--dim);
}
output,
.ruler,
.caption span {
  font-family: ui-monospace, Consolas, monospace;
  white-space: nowrap;
}
output b {
  color: #77deff;
}
p {
  margin: 0;
  padding: 8px 12px;
}
label input {
  margin: 0;
  width: clamp(72px, 18cqi, 140px);
  accent-color: #65cff9;
  cursor: pointer;
}
label span {
  min-width: 3ch;
  text-align: right;
}
.tracks {
  display: grid;
  grid-template-columns: 68px minmax(0, 1fr);
  padding-inline-end: 8px;
}
.headers,
.scroller {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  grid-template-rows: 31px 52px clamp(64px, 8dvh, 96px);
  row-gap: 3px;
}
.headers {
  padding-inline: 5px;
  color: var(--dim);
}
.headers > svg {
  place-self: center;
}
button {
  padding: 0;
  border: 0;
  border-radius: 4px;
  font: inherit;
  user-select: none;
}
.headers button {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
  font-weight: 700;
  color: var(--video);
  background: #20314b;
  cursor: pointer;
}
.headers button:last-child {
  color: var(--audio);
}
.headers button[aria-pressed='true'] {
  color: #ffc891;
  background: #45323a;
}
.headers button:hover {
  filter: brightness(1.25);
}
.scroller {
  position: relative;
  overflow-x: auto;
  overflow-y: hidden;
  overscroll-behavior-x: contain;
  scrollbar-color: #526984 #142138;
  scrollbar-width: thin;
}
.ruler {
  position: relative;
  overflow: hidden;
  color: var(--dim);
  font-size: 11px;
  background: linear-gradient(to right, #5b7089 1px, transparent 1px) 0 bottom / var(--minor) 5px
    repeat-x;
}
.ruler span {
  position: absolute;
  bottom: 0;
  padding: 0 0 8px 4px;
  border-left: 1px solid #8ca5bf;
}
.ruler input {
  appearance: none;
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  margin: 0;
  opacity: 0;
  cursor: ew-resize;
  touch-action: pan-y;
}
.ruler input::-webkit-slider-thumb {
  appearance: none;
  width: 0;
}
.ruler input::-moz-range-thumb {
  width: 0;
  border: 0;
}
.lane {
  position: relative;
  display: flex;
  background: #0b1422;
  --fill: #72b7ed;
  --selected: var(--video);
  --ink: #0c3355;
}
.audio-track {
  --fill: #56bea9;
  --selected: var(--audio);
  --ink: #093e38;
}
.audio-track button {
  display: flex;
  align-items: flex-start;
  padding-top: 4px;
}
.audio-track .caption {
  grid-template-columns: minmax(0, auto) auto;
  align-items: center;
  gap: 8px;
}
.waveform {
  position: absolute;
  left: 0;
  bottom: 4px;
  width: 100%;
  height: calc(100% - 26px);
  pointer-events: none;
}
.activity-strip {
  position: absolute;
  top: 22px;
  left: 0;
  width: 100%;
  height: 9px;
  background: #102034;
  pointer-events: none;
}
.activity-strip path {
  stroke: var(--activity);
}
.classified .waveform {
  height: calc(100% - 36px);
}
.lane button {
  position: absolute;
  height: 100%;
  min-width: 0;
  overflow: clip;
  color: var(--ink);
  background: var(--fill);
  box-shadow: inset 0 0 0 1px #0b1422;
  text-align: start;
  cursor: grab;
}
.lane.untimed button {
  position: relative;
  flex: 1 1 0;
}
.lane.off button {
  filter: saturate(0.3) brightness(0.82);
}
.lane button:hover,
.lane button[aria-pressed='true'] {
  background: var(--selected);
}
.lane button[aria-pressed='true'] {
  box-shadow:
    inset 0 0 0 2px #fff,
    inset 0 0 0 3px var(--ink);
}
.lane button.moving {
  opacity: 0.55;
}
.lane button.target {
  box-shadow: inset 0 0 0 3px #ffbe60;
}
button:focus-visible,
.ruler:focus-within {
  outline: 2px solid #ffd475;
  outline-offset: -2px;
}
.caption {
  position: sticky;
  left: 0;
  display: grid;
  width: fit-content;
  max-width: 100%;
  box-sizing: border-box;
  padding-inline: 9px;
  line-height: 1.4;
  pointer-events: none;
}
.caption b,
.caption span {
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}
.caption span {
  font-size: 11px;
}
.playhead-layer {
  position: absolute;
  inset: 0 auto 0 0;
  overflow: hidden;
  pointer-events: none;
}
.cut-marks i {
  position: absolute;
  inset-block: 27px 0;
  border-inline: 1px solid #a52b31;
  background: repeating-linear-gradient(135deg, #cd343670 0 5px, #f467678c 5px 9px);
  box-shadow: inset 0 4px #fe6d63;
}
.cursor {
  position: absolute;
  inset-block: 0;
  width: 2px;
  transform: translateX(-50%);
  background: #ff716c;
  box-shadow: 0 0 0 1px #461a2880;
}
.cursor::before {
  content: '';
  position: absolute;
  left: -5px;
  width: 12px;
  height: 13px;
  background: inherit;
  clip-path: polygon(0 0, 100% 0, 100% 60%, 50% 100%, 0 60%);
}
@container (max-width: 460px) {
  .tracks {
    grid-template-columns: 48px minmax(0, 1fr);
  }
  .headers button {
    flex-direction: column;
    gap: 2px;
    font-size: 11px;
  }
  .bar,
  p {
    padding: 7px 8px;
  }
  label {
    width: 100%;
  }
  label input {
    flex: 1;
  }
}
</style>
