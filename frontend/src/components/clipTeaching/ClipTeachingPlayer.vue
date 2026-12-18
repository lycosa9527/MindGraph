<script setup lang="ts">
import { computed, ref, watch } from 'vue'

import { useElementSize, useFullscreen, useRafFn } from '@vueuse/core'

import {
  Captions,
  LoaderCircle,
  Maximize,
  Minimize,
  Pause,
  Play,
  RotateCcw,
  Volume2,
  VolumeX,
} from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import type { ClipSlice } from '@/utils/clipTeachingApi'
import {
  type ClipClock,
  clipSequence,
  clockAt,
  formatClock,
  imageBounds,
  sequenceLength,
  sequencePosition,
} from '@/utils/clipTeachingTimeline'

import { useClipMedia } from './useClipMedia'

const props = defineProps<{
  lessonId: string
  sourceVersion: number
  slices: ClipSlice[]
  sourceMode?: boolean
  monitor?: boolean
  videoHidden?: boolean
  locked?: boolean
  markers?: { id: number; ms: number; endMs: number | null; label: string; active: boolean }[]
  chapters?: { id: number; ms: number; label: string; active: boolean }[]
  caption?: string
}>()
const emit = defineEmits<{
  time: [clock: ClipClock]
  duration: [ms: number]
  marker: [id: number]
  chapter: [id: number]
  activate: []
}>()
const { t } = useLanguage()
const container = ref<HTMLElement>()
const { isFullscreen, toggle: toggleFullscreen, isSupported } = useFullscreen(container)
const duration = ref(0)
const clock = ref<ClipClock>({ sliceId: '', sequenceMs: 0, sourceMs: 0 })
const playing = ref(false)
const muted = defineModel<boolean>('muted', { default: false })
const captionsEnabled = ref(true)
const preview = ref<number>()
const position = computed(() => preview.value ?? clock.value.sequenceMs)
const rate = ref(1)
const spans = computed(() =>
  clipSequence(
    props.sourceMode ? [{ id: '', title: '', start_ms: 0, end_ms: null }] : props.slices,
    duration.value
  )
)
const total = computed(() => sequenceLength(spans.value))
const ready = computed(() => !failed.value && duration.value > 0 && total.value > 0)
const activeIndex = computed(() => spans.value.findIndex((span) => span.id === clock.value.sliceId))
const percent = (ms: number) => `${(100 * ms) / Math.max(total.value, 1)}%`
let rangeEnd: number | undefined

const { resume, pause: stopTick } = useRafFn(() => tick(), { immediate: false })
const media = useClipMedia(props, {
  metadata(ms) {
    const element = media.video()
    if (element) element.muted = muted.value
    if (ms === duration.value) return
    duration.value = ms
    seek(clock.value.sequenceMs, playing.value)
    emit('duration', ms)
  },
  playing(value) {
    if (value && !playing.value) emit('activate')
    playing.value = value
    if (value) resume()
    else stopTick()
  },
  reset() {
    stopTick()
    playing.value = false
    if (!props.monitor) muted.value = false
    rate.value = 1
    duration.value = 0
    preview.value = undefined
    rangeEnd = undefined
    clock.value = { sliceId: '', sequenceMs: 0, sourceMs: 0 }
  },
  tick: () => tick(),
  ended: () => tick(true),
})
const { host, intrinsic, failed, buffered, waiting, seeking } = media
const buffering = computed(() => seeking.value || (playing.value && waiting.value))
// A downloaded frame can occur more than once, or not at all, in the edited sequence.
const bufferedSpans = computed(() =>
  spans.value.flatMap((span) =>
    buffered.value.flatMap(([from, to]) => {
      const start = Math.max(span.start, from)
      const end = Math.min(span.end, to)
      return end > start ? [{ offset: span.offset + start - span.start, length: end - start }] : []
    })
  )
)
const { width, height } = useElementSize(host)
const picture = computed(() =>
  imageBounds(width.value, height.value, intrinsic.value.width, intrinsic.value.height)
)

function publish(value: ClipClock) {
  clock.value = value
  emit('time', value)
}

function move(value: ClipClock) {
  publish(value)
  media.seek(value.sourceMs)
}

function seek(ms: number, play = false, until?: number) {
  preview.value = undefined
  if (!ready.value) return
  const target = clockAt(spans.value, Math.min(total.value - 1, ms))
  if (!target) return
  rangeEnd = until
  if (!play) media.pause()
  move(target)
  if (play) void media.play()
}

function tick(ended = false) {
  if (!ready.value || seeking.value) return
  const span = spans.value[activeIndex.value]
  if (!span) return
  const sourceMs = media.position()
  if (!Number.isFinite(sourceMs) || media.video()?.seeking) return
  if (ended && sourceMs < duration.value - 100) return
  const sequenceMs = span.offset + sourceMs - span.start
  const boundary = Math.min(
    span.end,
    rangeEnd == null ? span.end : span.start + rangeEnd - span.offset
  )
  if (sourceMs >= boundary || (ended && sourceMs >= duration.value - 100)) {
    const next = spans.value[activeIndex.value + 1]
    if (rangeEnd != null || !next) {
      media.pause()
      rangeEnd = undefined
      const stop = Math.max(span.start, boundary - 1)
      if (clock.value.sourceMs !== stop) {
        move({ sliceId: span.id, sourceMs: stop, sequenceMs: span.offset + stop - span.start })
      }
      return
    }
    if (!playing.value && !ended) return
    if (!ended && span.end === next.start && sourceMs < next.end) {
      publish({ sliceId: next.id, sequenceMs, sourceMs })
      return
    }
    move({ sliceId: next.id, sequenceMs: next.offset, sourceMs: next.start })
    if (ended || media.video()?.paused) void media.play()
  } else if (
    sourceMs >= span.start &&
    sourceMs !== clock.value.sourceMs &&
    (!playing.value || Math.abs(sourceMs - clock.value.sourceMs) >= 50)
  ) {
    publish({ sliceId: span.id, sourceMs, sequenceMs })
  }
}

function toggle() {
  if (!ready.value || props.locked) return
  if (playing.value) media.pause()
  else if (clock.value.sequenceMs >= total.value - 1) seek(0, true)
  else void media.play()
}

function toggleMute() {
  muted.value = !muted.value
}

watch(
  muted,
  (value) => {
    const video = media.video()
    if (video) video.muted = value
  },
  { flush: 'sync' }
)

function scrub(event: Event, commit = false) {
  if (props.locked || !(event.target instanceof HTMLInputElement)) return
  if (commit) seek(event.target.valueAsNumber, playing.value)
  else preview.value = event.target.valueAsNumber
}

watch(rate, (value) => {
  const video = media.video()
  if (video) video.playbackRate = value
})
watch(
  () => props.locked,
  (locked) => {
    if (locked) {
      preview.value = undefined
      media.pause()
    }
  }
)
watch(
  [() => props.sourceMode, () => props.slices],
  () => {
    if (!ready.value) {
      media.pause()
      return
    }
    const old = clock.value
    const position = props.sourceMode
      ? old.sourceMs
      : sequencePosition(spans.value, old.sliceId, old.sourceMs)
    seek(position ?? 0)
  },
  { deep: true }
)

defineExpose({ seek, pause: media.pause })
</script>

<template>
  <div
    ref="container"
    class="clip-player"
    @pointerdown="emit('activate')"
    @keydown="emit('activate')"
  >
    <div class="stage">
      <div
        ref="host"
        class="host"
        :style="{ visibility: videoHidden ? 'hidden' : undefined }"
      />
      <div
        v-if="failed"
        class="message"
        role="alert"
      >
        <I18nText k="clipTeaching.playFailed" />
        <button
          type="button"
          @click="media.load"
        >
          <I18nText k="clipTeaching.retry" />
        </button>
      </div>
      <div
        v-else-if="!ready"
        class="message"
      >
        <I18nText :k="duration ? 'clipTeaching.noSlices' : 'clipTeaching.loading'" />
      </div>
      <button
        v-else
        class="surface"
        type="button"
        :disabled="locked"
        :aria-label="t(playing ? 'clipTeaching.pause' : 'clipTeaching.play')"
        @click="toggle"
      >
        <span v-if="!playing && !locked && !buffering && !clock.sequenceMs"
          ><Play
            :size="30"
            fill="currentColor"
        /></span>
      </button>
      <div
        v-if="ready && buffering"
        class="buffering"
        role="status"
        :aria-label="t('clipTeaching.buffering')"
      >
        <LoaderCircle
          :size="34"
          aria-hidden="true"
        />
      </div>
      <div
        v-if="ready && !failed"
        class="picture"
        :style="picture"
      >
        <div
          v-if="captionsEnabled && caption?.trim()"
          class="caption"
          dir="auto"
        >
          {{ caption }}
        </div>
        <slot />
      </div>
    </div>
    <div class="transport">
      <div
        class="timeline"
        :class="{ 'has-chapters': chapters?.length }"
        dir="ltr"
      >
        <div class="track">
          <div
            v-for="range in bufferedSpans"
            :key="range.offset"
            class="buffered"
            :style="{ left: percent(range.offset), width: percent(range.length) }"
          />
          <div
            class="progress"
            :style="{ width: percent(position) }"
          />
          <i
            v-for="span in spans.slice(1)"
            :key="span.id"
            :style="{ left: percent(span.offset) }"
          />
        </div>
        <input
          type="range"
          min="0"
          :max="total"
          step="1"
          :value="position"
          :aria-label="t('clipTeaching.seek')"
          :aria-valuetext="formatClock(position)"
          :disabled="!ready || locked"
          @input="scrub($event)"
          @change="scrub($event, true)"
          @pointercancel="preview = undefined"
          @blur="preview = undefined"
          @keydown.left.prevent="seek(clock.sequenceMs - 1000, playing)"
          @keydown.right.prevent="seek(clock.sequenceMs + 1000, playing)"
        />
        <button
          v-for="marker in markers"
          :key="marker.id"
          class="marker"
          type="button"
          :class="{ active: marker.active }"
          :disabled="locked"
          :style="{
            left: percent(marker.ms),
            width: percent((marker.endMs ?? marker.ms) - marker.ms),
          }"
          :title="marker.label"
          :aria-label="marker.label"
          @click="emit('marker', marker.id)"
        />
        <button
          v-for="chapter in chapters"
          :key="chapter.id"
          class="chapter"
          type="button"
          :class="{ active: chapter.active }"
          :disabled="!ready || locked"
          :style="{ left: percent(chapter.ms) }"
          :title="chapter.label"
          :aria-label="chapter.label"
          :aria-current="chapter.active ? 'time' : undefined"
          @click="emit('chapter', chapter.id)"
        />
      </div>
      <div class="controls">
        <button
          type="button"
          :disabled="!ready || locked"
          :aria-label="t(playing ? 'clipTeaching.pause' : 'clipTeaching.play')"
          @click="toggle"
        >
          <Pause
            v-if="playing"
            :size="18"
            fill="currentColor"
          />
          <RotateCcw
            v-else-if="ready && clock.sequenceMs >= total - 1"
            :size="18"
          />
          <Play
            v-else
            :size="18"
            fill="currentColor"
          />
        </button>
        <span
          class="time"
          dir="ltr"
          >{{ formatClock(position) }} / {{ formatClock(total) }}</span
        >
        <select
          v-model="rate"
          :aria-label="t('clipTeaching.speed')"
        >
          <option
            v-for="speed in [0.5, 0.75, 1, 1.25, 1.5, 2]"
            :key="speed"
            :value="speed"
          >
            {{ speed }}×
          </option>
        </select>
        <button
          v-if="caption !== undefined"
          type="button"
          :aria-label="t('clipTeaching.captions')"
          :title="t('clipTeaching.captions')"
          :aria-pressed="captionsEnabled"
          @click="captionsEnabled = !captionsEnabled"
        >
          <Captions :size="20" />
        </button>
        <button
          type="button"
          :aria-label="t(muted ? 'clipTeaching.unmute' : 'clipTeaching.mute')"
          @click="toggleMute"
        >
          <VolumeX
            v-if="muted"
            :size="19"
          /><Volume2
            v-else
            :size="19"
          />
        </button>
        <button
          v-if="isSupported"
          type="button"
          :aria-label="t('clipTeaching.fullscreen')"
          @click="toggleFullscreen"
        >
          <Minimize
            v-if="isFullscreen"
            :size="18"
          /><Maximize
            v-else
            :size="18"
          />
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.clip-player {
  background: #101a30;
  color: white;
  border-radius: 16px;
  overflow: hidden;
  min-width: 0;
}
.clip-player:fullscreen {
  display: flex;
  flex-direction: column;
  border-radius: 0;
}
.clip-player:fullscreen .stage {
  flex: 1;
  min-height: 0;
  max-height: none;
}
.stage {
  position: relative;
  display: grid;
  place-items: center;
  aspect-ratio: 16/9;
  width: 100%;
  max-height: 65vh;
  background: #070e1b;
}
.host,
.surface,
.message {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
}
.host :deep(video),
.host :deep(.video-js),
.host :deep(.tcplayer) {
  width: 100%;
  height: 100%;
  object-fit: contain;
}
.host {
  isolation: isolate;
}
.buffering {
  position: absolute;
  display: grid;
  place-items: center;
  width: 54px;
  height: 54px;
  background: #070e1b99;
  border-radius: 50%;
  pointer-events: none;
}
@media (prefers-reduced-motion: no-preference) {
  .buffering svg {
    animation: spin 1s linear infinite;
  }
}
@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}
.picture {
  position: absolute;
  inset: 0;
  margin: auto;
  pointer-events: none;
  container-type: inline-size;
}
.caption {
  position: absolute;
  inset: auto 5% 5%;
  margin: auto;
  width: fit-content;
  max-width: 90%;
  box-sizing: border-box;
  padding: 0.15em 0.5em;
  border-radius: 4px;
  background: #000c;
  text-align: center;
  white-space: pre-line;
  overflow-wrap: anywhere;
  font-size: clamp(14px, 3cqi, 36px);
  line-height: 1.4;
  pointer-events: none;
  user-select: none;
}
.clip-player button,
.controls select {
  display: inline-grid;
  place-items: center;
  color: inherit;
  border: none;
  background: transparent;
  padding: 0;
}
.message {
  display: flex;
  gap: 12px;
  align-items: center;
  justify-content: center;
  background: #101a30;
}
.message button {
  text-decoration: underline;
}
.surface span {
  display: grid;
  place-items: center;
  width: 64px;
  height: 64px;
  background: #2055cfdf;
  border-radius: 50%;
}
.transport {
  padding: 0 16px 6px;
}
.timeline {
  position: relative;
  height: 26px;
  display: flex;
  align-items: center;
}
.timeline.has-chapters {
  height: 42px;
}
.timeline.has-chapters .marker {
  top: 4px;
}
.track {
  height: 5px;
  width: 100%;
  background: #44506a;
  position: relative;
  border-radius: 4px;
}
.track i {
  position: absolute;
  top: 0;
  bottom: 0;
  width: 2px;
  background: #101a30;
}
.buffered {
  position: absolute;
  height: 100%;
  background: #99a7be;
  border-radius: 4px;
}
.progress {
  position: relative;
  background: #659bff;
  height: 100%;
  border-radius: 4px;
}
.timeline input {
  position: absolute;
  margin: 0;
  inset: 0;
  width: 100%;
  appearance: none;
  background: transparent;
  cursor: pointer;
}
.timeline input::-webkit-slider-thumb {
  appearance: none;
  background: white;
  width: 13px;
  height: 13px;
  border-radius: 50%;
}
.timeline input::-moz-range-track {
  background: transparent;
}
.timeline input::-moz-range-thumb {
  background: white;
  width: 13px;
  height: 13px;
  border-radius: 50%;
  border: 0;
}
.timeline .marker {
  position: absolute;
  top: 0;
  height: 9px;
  min-width: 10px;
  border-radius: 6px;
  background: #ffc663;
  transform: translateX(-4px);
}
.timeline .marker.active,
.timeline .marker:hover {
  background: #32e2cd;
  box-shadow: 0 0 0 2px #fff;
  z-index: 1;
}
.timeline .chapter {
  position: absolute;
  bottom: 0;
  width: 20px;
  height: 18px;
  transform: translateX(-50%);
  border-radius: 50%;
  cursor: pointer;
}
.chapter::before {
  content: '';
  width: 9px;
  height: 9px;
  border-radius: 50%;
  background: #c3a5ff;
  box-shadow: 0 0 0 1px #101a30;
}
.chapter.active::before,
.chapter:hover::before,
.chapter:focus-visible::before {
  background: #9861ff;
  box-shadow: 0 0 0 2px white;
}
.controls {
  display: flex;
  align-items: center;
  gap: 4px;
  flex-wrap: wrap;
}
.controls button,
.controls select {
  min-width: 34px;
  height: 34px;
  border-radius: 6px;
}
.controls button:hover,
.controls select:hover {
  background: #ffffff1f;
}
.controls button[aria-pressed='true'] {
  color: #91bbff;
  box-shadow: inset 0 -2px currentColor;
}
.controls select {
  font-size: 13px;
  color-scheme: dark;
}
.controls option {
  background: #101a30;
}
.time {
  margin-right: auto;
  font-size: 13px;
  font-variant-numeric: tabular-nums;
}
</style>
