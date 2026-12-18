<script setup lang="ts">
import { computed, ref } from 'vue'

import { PanelLeftClose, PanelRightClose, SkipForward } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { editorClock, validRange } from '@/utils/clipEditor'
import type { ClipSlice } from '@/utils/clipTeachingApi'

const props = defineProps<{ slice: ClipSlice; duration: number; sourceMs: number }>()
const emit = defineEmits<{
  seek: [ms: number]
  trim: [start: number, end: number | null, group: string, ms: number | null]
  finish: []
  pause: []
}>()
const { t } = useLanguage()
const error = ref(false)
const start = computed(() => props.slice.start_ms)
const end = computed(() => props.slice.end_ms ?? props.duration)
const edges = ['start', 'end'] as const
type Edge = (typeof edges)[number]

function seconds(edge: Edge): number | string {
  if (edge === 'start') return start.value / 1000
  return props.slice.end_ms == null ? '' : props.slice.end_ms / 1000
}

function update(edge: Edge, ms: number | null, group = ''): boolean {
  const left = edge === 'start' && ms != null ? ms : start.value
  const right = edge === 'end' ? ms : props.slice.end_ms
  error.value = !validRange(left, right, props.duration)
  if (error.value) return false
  if (left !== start.value || right !== props.slice.end_ms) emit('trim', left, right, group, ms)
  else if (ms != null) emit('seek', ms)
  return true
}

function onSeconds(edge: Edge, event: Event): void {
  const input = event.target as HTMLInputElement
  const ms =
    input.value === '' && !input.validity.badInput && edge === 'end'
      ? null
      : Math.round(input.valueAsNumber * 1000)
  if (!update(edge, ms)) input.value = String(seconds(edge))
}

function drag(edge: Edge, event: Event): void {
  const input = event.target as HTMLInputElement
  const ms =
    edge === 'start'
      ? Math.max(0, Math.min(input.valueAsNumber, end.value - 1))
      : Math.min(props.duration, Math.max(input.valueAsNumber, start.value + 1))
  input.value = String(ms)
  update(edge, ms, edge)
}
</script>

<template>
  <section class="source">
    <span :title="t('clipTeaching.editor.sourceHint')"
      ><I18nText k="clipTeaching.editor.source"
    /></span>
    <div
      v-if="duration"
      class="scrubber"
    >
      <div class="rail">
        <div
          class="selection"
          :style="{
            left: `${(start / duration) * 100}%`,
            right: `${100 - (end / duration) * 100}%`,
          }"
        />
      </div>
      <input
        class="playhead"
        type="range"
        :aria-label="t('clipTeaching.editor.scrub')"
        :aria-valuetext="editorClock(sourceMs)"
        :max="duration"
        :value="sourceMs"
        @input="emit('seek', ($event.target as HTMLInputElement).valueAsNumber)"
      />
      <input
        v-for="edge in edges"
        :key="edge"
        type="range"
        class="handle"
        :class="edge"
        :aria-label="edge === 'start' ? t('clipTeaching.trimStart') : t('clipTeaching.trimEnd')"
        :aria-valuetext="editorClock(edge === 'start' ? start : end)"
        :max="duration"
        :value="edge === 'start' ? start : end"
        @input="drag(edge, $event)"
        @change="emit('finish')"
        @pointercancel="emit('finish')"
      />
    </div>
    <div class="fields">
      <div
        v-for="edge in edges"
        :key="edge"
        class="point"
      >
        <label>
          <I18nText
            v-if="edge === 'start'"
            k="clipTeaching.editor.start"
          /><I18nText
            v-else
            k="clipTeaching.editor.end"
          />
          <input
            type="number"
            class="course-input"
            min="0"
            step="0.001"
            :max="duration ? duration / 1000 : undefined"
            :placeholder="edge === 'end' ? t('clipTeaching.editor.toEnd') : undefined"
            :value="seconds(edge)"
            @focus="emit('pause')"
            @change="onSeconds(edge, $event)"
            @keydown.enter.prevent="($event.target as HTMLInputElement).blur()"
          />
        </label>
        <button
          type="button"
          :title="edge === 'start' ? t('clipTeaching.trimStart') : t('clipTeaching.trimEnd')"
          :aria-label="edge === 'start' ? t('clipTeaching.trimStart') : t('clipTeaching.trimEnd')"
          :aria-keyshortcuts="edge === 'start' ? 'I' : 'O'"
          @click="update(edge, sourceMs)"
        >
          <PanelLeftClose
            v-if="edge === 'start'"
            :size="16"
          />
          <PanelRightClose
            v-else
            :size="16"
          />
        </button>
      </div>
      <button
        type="button"
        :aria-label="t('clipTeaching.clearTrimEnd')"
        :title="t('clipTeaching.clearTrimEnd')"
        :disabled="slice.end_ms == null"
        @click="update('end', null)"
      >
        <SkipForward :size="16" />
      </button>
    </div>
    <p
      v-if="error"
      role="alert"
    >
      <I18nText k="clipTeaching.editor.rangeError" />
    </p>
  </section>
</template>

<style scoped>
.source,
.fields,
.point,
.point label {
  display: flex;
  align-items: center;
  gap: 5px;
}
.source {
  font-size: 12px;
  color: var(--muted);
}
.source,
.fields {
  flex-wrap: wrap;
}
.source button {
  border: none;
  border-radius: 6px;
  width: 30px;
  height: 30px;
  color: inherit;
  background: #22344e;
  display: grid;
  place-items: center;
}
.source button:hover {
  color: var(--accent);
}
.source button:disabled {
  opacity: 0.4;
}
.point .course-input {
  width: 96px;
  background: #1c293e;
  color: #e8f1ff;
  border-radius: 6px;
  padding: 5px;
  font-variant-numeric: tabular-nums;
}
p {
  margin: 0;
}
[role='alert'] {
  color: #ffb08e;
  width: 100%;
}
.scrubber {
  position: relative;
  flex: 1 1 210px;
  height: 36px;
  margin: 0 1px;
}
.rail,
.selection {
  position: absolute;
  inset: 12px 10px;
  background: #2e405a;
  border-radius: 5px;
}
.selection {
  inset-block: 0;
  background: #285d86;
  border-block: 2px solid var(--accent);
}
.scrubber input {
  position: absolute;
  inset: 0;
  margin: 0;
  appearance: none;
  width: 100%;
  height: 100%;
  background: transparent;
  touch-action: pan-y;
  cursor: pointer;
  --thumb: #ff965a;
  --shape: polygon(20% 0, 80% 0, 56% 20%, 56% 100%, 44% 100%, 44% 20%);
}
.scrubber .handle {
  pointer-events: none;
  --thumb: var(--accent);
  --shape: polygon(0 0, 100% 0, 60% 28%, 60% 100%, 40% 100%, 40% 28%);
}
.scrubber .end {
  --shape: polygon(40% 0, 60% 0, 60% 72%, 100% 100%, 0 100%, 40% 72%);
}
.scrubber input::-webkit-slider-thumb {
  appearance: none;
  width: 20px;
  height: 36px;
  background: var(--thumb);
  clip-path: var(--shape);
  pointer-events: auto;
  cursor: ew-resize;
}
.scrubber input::-moz-range-thumb {
  width: 20px;
  height: 36px;
  border: 0;
  background: var(--thumb);
  clip-path: var(--shape);
  pointer-events: auto;
  cursor: ew-resize;
}
</style>
