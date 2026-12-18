<script setup lang="ts">
import { computed, nextTick, ref, shallowRef, watch } from 'vue'

import {
  ArrowLeft,
  ArrowRight,
  ClipboardPaste,
  Copy,
  CopyPlus,
  ListStart,
  MonitorPlay,
  Plus,
  Redo2,
  Save,
  Scissors,
  Sparkles,
  Split,
  Trash2,
  Undo2,
  Video,
} from '@lucide/vue'

import ClipAiCut from '@/components/clipTeaching/ClipAiCut.vue'
import ClipEditorTrack from '@/components/clipTeaching/ClipEditorTrack.vue'
import ClipEditorTrim from '@/components/clipTeaching/ClipEditorTrim.vue'
import ClipTeachingPlayer from '@/components/clipTeaching/ClipTeachingPlayer.vue'
import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import type { ActivityRange, CutRange } from '@/utils/clipAiCut'
import { editorClock, type useClipEditor } from '@/utils/clipEditor'
import type { ClipSlice } from '@/utils/clipTeachingApi'
import { type ClipClock, clipSequence, sequenceLength } from '@/utils/clipTeachingTimeline'

const props = defineProps<{
  editor: ReturnType<typeof useClipEditor>
  lessonId: string
  sourceVersion: number
  local?: boolean
  cloudDraft?: boolean
  canSave: boolean
  busy: boolean
}>()
const emit = defineEmits<{ save: [] }>()
const { t } = useLanguage()
const {
  slices,
  sourceMs,
  duration,
  selected,
  index,
  canUndo,
  canRedo,
  canPaste,
  canSplit,
  select,
  travel,
  finishGroup,
  rename,
  trim,
  append,
  duplicate,
  move,
  remove,
  copy,
  split,
  paste,
} = props.editor
const original = ref<InstanceType<typeof ClipTeachingPlayer>>()
const program = ref<InstanceType<typeof ClipTeachingPlayer>>()
const studio = ref<HTMLElement>()
const videoHidden = ref(false)
const audioMuted = ref(false)
const cutting = ref(false)
const marks = ref<CutRange[]>([])
const activity = shallowRef<ActivityRange[]>([])
// Source playback has no cuts. Keep its prop stable so dragging does not remap the player.
const rawSlices: ClipSlice[] = []
const source = ref(true)
const zoom = ref(1)
const spans = computed(() => clipSequence(slices.value, duration.value))
const ready = computed(() => spans.value.length > 0 && spans.value.length === slices.value.length)
const position = computed(() => {
  const span = spans.value.find((item) => item.id === selected.value?.id)
  if (!span) return 0
  return span.offset + Math.max(0, Math.min(span.end, sourceMs.value) - span.start)
})
const playhead = computed(() => (source.value ? sourceMs.value : position.value))
const sourceClock = ref<ClipClock>()
const programClock = ref<ClipClock>()
let syncing = false
let sourceLoaded = false
let programLoaded = false

function loaded(raw: boolean, ms: number) {
  duration.value = ms
  if (raw) {
    sourceLoaded = true
    original.value?.seek(sourceMs.value)
  } else {
    programLoaded = true
    program.value?.seek(position.value)
  }
}

function onTime(raw: boolean, value: ClipClock): void {
  if (raw) sourceClock.value = value
  else programClock.value = value
  if (syncing || raw !== source.value || !(raw ? sourceLoaded : programLoaded)) return
  if (raw) sourceMs.value = value.sourceMs
  else {
    const slice = slices.value.find((item) => item.id === value.sliceId)
    if (slice) select(slice, value.sourceMs)
  }
}

function activate(raw: boolean) {
  if (raw) program.value?.pause()
  else original.value?.pause()
  if (source.value === raw) return
  source.value = raw
  const clock = raw ? sourceClock.value : programClock.value
  if (clock) onTime(raw, clock)
}

function pause() {
  original.value?.pause()
  program.value?.pause()
}

function seek(ms: number, play = false) {
  const player = source.value ? original : program
  player.value?.seek(ms, play)
}

// Only reposition both monitors on a deliberate edit or selection, never per playback frame.
// Ignore the program player's automatic remap while the new slice list renders.
async function align() {
  if (syncing) return
  syncing = true
  await nextTick()
  if (!ready.value) source.value = true
  original.value?.seek(sourceMs.value)
  if (ready.value) program.value?.seek(position.value)
  syncing = false
}
watch(slices, align)
watch(
  () => props.busy,
  (busy) => {
    if (busy) pause()
  }
)

function choose(slice: ClipSlice, ms: number): void {
  source.value = false
  select(slice, ms)
  void align()
}

function scrubSource(ms: number) {
  source.value = true
  sourceMs.value = ms
  void align()
}

function trimTo(start: number, end: number | null, group: string, ms: number | null): void {
  source.value = true
  if (trim(start, end, group) && ms != null) sourceMs.value = ms
}

function replay(): void {
  activate(false)
  program.value?.seek(0, true)
}

function previewGap(range: CutRange) {
  activate(false)
  program.value?.seek(Math.max(0, range.start - 1000), true, range.end + 1000)
}

function applyGaps(ranges: CutRange[]) {
  if (props.busy || !ready.value) return
  pause()
  if (props.editor.removeGaps(ranges)) {
    source.value = false
    cutting.value = false
    studio.value?.focus({ preventScroll: true })
  }
}

function add(): void {
  source.value = true
  append(t('clipTeaching.editor.sliceN', { n: slices.value.length + 1 }))
}

const tools = computed(() => [
  {
    icon: Undo2,
    labelKey: 'clipTeaching.editor.undo',
    keys: 'Ctrl+Z',
    run: () => travel('undo'),
    disabled: !canUndo.value,
  },
  {
    icon: Redo2,
    labelKey: 'clipTeaching.editor.redo',
    keys: 'Ctrl+Y',
    run: () => travel('redo'),
    disabled: !canRedo.value,
  },
  {
    icon: Split,
    labelKey: 'clipTeaching.editor.split',
    keys: 'S',
    run: () => split(),
    disabled: !canSplit.value,
  },
  {
    icon: Scissors,
    labelKey: 'clipTeaching.editor.cut',
    keys: 'Ctrl+X',
    run: () => remove(true),
    disabled: !selected.value,
  },
  {
    icon: Copy,
    labelKey: 'clipTeaching.editor.copy',
    keys: 'Ctrl+C',
    run: copy,
    disabled: !selected.value,
  },
  {
    icon: ClipboardPaste,
    labelKey: 'clipTeaching.editor.paste',
    keys: 'Ctrl+V',
    run: paste,
    disabled: !canPaste.value,
  },
  {
    icon: CopyPlus,
    labelKey: 'clipTeaching.editor.duplicate',
    keys: 'Ctrl+D',
    run: duplicate,
    disabled: !selected.value,
  },
  {
    icon: Trash2,
    labelKey: 'clipTeaching.editor.delete',
    keys: 'Delete',
    run: () => remove(),
    disabled: !selected.value,
  },
  {
    icon: ArrowLeft,
    labelKey: 'clipTeaching.editor.left',
    keys: 'Alt+ArrowLeft',
    run: () => move(index.value, index.value - 1),
    disabled: index.value < 1,
  },
  {
    icon: ArrowRight,
    labelKey: 'clipTeaching.editor.right',
    keys: 'Alt+ArrowRight',
    run: () => move(index.value, index.value + 1),
    disabled: !selected.value || index.value + 1 >= slices.value.length,
  },
  { icon: Plus, labelKey: 'clipTeaching.editor.add', keys: 'A', run: add, disabled: false },
])

const saveKey = computed(() =>
  props.cloudDraft
    ? 'clipTeaching.draft.save'
    : props.local
      ? 'clipTeaching.inline.saveDraft'
      : 'clipTeaching.editor.save'
)
const shortcuts = computed(() => [
  ...tools.value,
  { labelKey: saveKey.value, keys: 'Ctrl+S', run: () => emit('save'), disabled: !props.canSave },
  {
    labelKey: 'clipTeaching.trimStart',
    keys: 'I',
    run: () => selected.value && trim(sourceMs.value, selected.value.end_ms),
    disabled: !selected.value,
  },
  {
    labelKey: 'clipTeaching.trimEnd',
    keys: 'O',
    run: () => selected.value && trim(selected.value.start_ms, sourceMs.value),
    disabled: !selected.value,
  },
  {
    labelKey: 'clipTeaching.editor.zoom',
    keys: '+',
    run: () => (zoom.value = Math.min(12, zoom.value + 1)),
  },
  {
    labelKey: 'clipTeaching.editor.zoom',
    keys: '-',
    run: () => (zoom.value = Math.max(1, zoom.value - 1)),
  },
  { labelKey: 'clipTeaching.editor.play', keys: 'L', run: () => seek(playhead.value, true) },
  { labelKey: 'clipTeaching.editor.pause', keys: 'K', run: pause },
  {
    labelKey: 'clipTeaching.editor.seek',
    keys: 'ArrowLeft',
    run: () => seek(playhead.value - 1000),
  },
  {
    labelKey: 'clipTeaching.editor.seek',
    keys: 'ArrowRight',
    run: () => seek(playhead.value + 1000),
  },
])

function keydown(event: KeyboardEvent): void {
  if (
    props.busy ||
    event.defaultPrevented ||
    event.isComposing ||
    !(event.target instanceof Element)
  )
    return
  const command = event.ctrlKey || event.metaKey
  if (
    !(command && event.key.toLowerCase() === 's') &&
    event.target.closest(
      'input:not([type="range"]),textarea,select,video,[contenteditable],[role="textbox"]'
    )
  )
    return
  if (event.target.matches('input[type="range"]') && event.key.startsWith('Arrow')) return
  if (
    (command && event.altKey) ||
    (event.shiftKey && event.key !== '+' && !(command && event.key.toLowerCase() === 'z'))
  )
    return
  const key =
    event.key === 'Backspace'
      ? 'Delete'
      : event.key.length === 1
        ? event.key.toUpperCase()
        : event.key
  const keys = command
    ? event.shiftKey
      ? 'Ctrl+Y'
      : `Ctrl+${key}`
    : event.altKey
      ? `Alt+${key}`
      : key
  const action = shortcuts.value.find((item) => item.keys === keys)
  if (!action) return
  event.preventDefault()
  if ('disabled' in action && action.disabled) return
  if (!event.repeat || key.startsWith('Arrow') || ['+', '-'].includes(key)) action.run()
}
</script>

<template>
  <section
    ref="studio"
    class="studio"
    tabindex="0"
    :aria-label="t('clipTeaching.editor.heading')"
    @keydown="keydown"
  >
    <div class="monitors">
      <div
        class="monitor"
        :class="{ active: source }"
      >
        <div class="row">
          <Video :size="15" /><I18nText k="clipTeaching.editor.source" />
          <time dir="ltr">{{ editorClock(sourceClock?.sourceMs ?? sourceMs) }}</time>
        </div>
        <ClipTeachingPlayer
          ref="original"
          monitor
          source-mode
          :lesson-id="lessonId"
          :source-version="sourceVersion"
          :slices="rawSlices"
          @activate="activate(true)"
          @time="onTime(true, $event)"
          @duration="loaded(true, $event)"
        />
      </div>
      <div
        class="monitor"
        :class="{ active: !source }"
      >
        <div class="row">
          <MonitorPlay :size="15" /><I18nText k="clipTeaching.editor.preview" />
          <time dir="ltr"
            >{{ editorClock(programClock?.sequenceMs ?? position) }} /
            {{ editorClock(sequenceLength(spans)) }}</time
          >
          <button
            type="button"
            class="icon replay"
            :aria-label="t('clipTeaching.editor.replay')"
            :title="t('clipTeaching.editor.replay')"
            :disabled="!ready"
            @click="replay"
          >
            <ListStart :size="16" />
          </button>
        </div>
        <ClipTeachingPlayer
          ref="program"
          v-model:muted="audioMuted"
          monitor
          :lesson-id="lessonId"
          :source-version="sourceVersion"
          :slices="slices"
          :video-hidden="videoHidden"
          @activate="activate(false)"
          @time="onTime(false, $event)"
          @duration="loaded(false, $event)"
        />
      </div>
    </div>
    <div
      class="row tool-row"
      role="group"
      :aria-label="t('clipTeaching.inline.edit')"
    >
      <button
        v-for="tool in tools"
        :key="tool.keys"
        type="button"
        class="icon"
        :title="`${t(tool.labelKey)} (${tool.keys})`"
        :aria-label="t(tool.labelKey)"
        :disabled="tool.disabled"
        @click="tool.run()"
      >
        <component
          :is="tool.icon"
          :size="17"
        />
      </button>
      <button
        type="button"
        class="ai-button"
        :aria-expanded="cutting"
        :title="t('clipTeaching.smartCut.hint')"
        :disabled="!cutting && (!ready || !duration)"
        @click="cutting = !cutting"
      >
        <Sparkles :size="15" /><I18nText
          k="clipTeaching.smartCut.button"
          dense
        />
      </button>
      <button
        type="button"
        class="save-button"
        :title="`${t(saveKey)} (Ctrl+S)`"
        aria-keyshortcuts="Control+S Meta+S"
        :disabled="!canSave"
        @click="emit('save')"
      >
        <Save :size="16" /><I18nText
          :k="saveKey"
          dense
        />
      </button>
      <div
        v-if="selected"
        class="row name"
      >
        <label for="clip-slice-name">
          <I18nText k="clipTeaching.editor.sliceTitle" /> · {{ index + 1 }} / {{ slices.length }}
        </label>
        <input
          id="clip-slice-name"
          class="course-input"
          :value="selected.title"
          :placeholder="t('clipTeaching.editor.sliceN', { n: index + 1 })"
          maxlength="200"
          @focus="pause"
          @input="rename(($event.target as HTMLInputElement).value)"
          @blur="finishGroup"
          @keydown.enter.prevent="($event.target as HTMLInputElement).blur()"
        />
      </div>
    </div>
    <ClipEditorTrim
      v-if="selected"
      :key="selected.id"
      :slice="selected"
      :duration="duration"
      :source-ms="sourceMs"
      @seek="scrubSource"
      @trim="trimTo"
      @finish="finishGroup"
      @pause="pause"
    />
    <ClipAiCut
      v-model:open="cutting"
      :lesson-id="lessonId"
      :source-version="sourceVersion"
      :duration="duration"
      :slices="slices"
      :spans="spans"
      @marks="marks = $event"
      @activity="activity = $event"
      @preview="previewGap"
      @apply="applyGaps"
    />
    <div class="sequence">
      <ClipEditorTrack
        v-model:zoom="zoom"
        v-model:video-hidden="videoHidden"
        v-model:audio-muted="audioMuted"
        :lesson-id="lessonId"
        :source-version="sourceVersion"
        :slices="slices"
        :spans="spans"
        :active="index"
        :position="position"
        :marks="marks"
        :activity="activity"
        @move="move"
        @select="choose"
      />
      <details>
        <summary><I18nText k="clipTeaching.editor.shortcuts" /></summary>
        <div class="key-list">
          <span
            v-for="shortcut in shortcuts"
            :key="shortcut.keys"
          >
            <kbd>{{ shortcut.keys }}</kbd><I18nText
              :k="shortcut.labelKey"
              dense
            />
          </span>
        </div>
      </details>
    </div>
  </section>
</template>

<style scoped>
.studio {
  display: flex;
  flex-direction: column;
  flex: 1;
  min-width: 0;
  background: #111b2c;
  color: #e8f1ff;
  --muted: #a8bcd5;
  --accent: #66ccff;
  --line: #304158;
  border-radius: 14px;
  padding: 10px;
  font-size: 13px;
  gap: 8px;
  container-type: inline-size;
}
.studio :deep(:is(.legend, .activity-strip) .voice) {
  --activity: #3cce9c;
}
.studio :deep(:is(.legend, .activity-strip) .mixed) {
  --activity: #61aeff;
}
.studio :deep(:is(.legend, .activity-strip) .pause) {
  --activity: #e3ce75;
}
.studio :deep(:is(.legend, .activity-strip) .quiet) {
  --activity: #fc7878;
}
.studio :deep(:is(.legend, .activity-strip) .review) {
  --activity: #ffac52;
}
.monitors {
  flex: 1 0 auto;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}
@container (width < 660px) {
  .monitors {
    grid-template-columns: minmax(0, 1fr);
  }
}
.monitor {
  display: flex;
  flex-direction: column;
  border-radius: 9px;
  background: #1c293e;
  border: 1px solid var(--line);
  overflow: hidden;
}
.monitor.active {
  border-color: var(--accent);
}
.monitor .row {
  padding: 2px 8px;
  min-height: 34px;
  font-weight: 600;
}
.monitor :deep(.clip-player) {
  border-radius: 0;
}
.monitor :deep(.clip-player:not(:fullscreen)) {
  display: flex;
  flex-direction: column;
  flex: 1 0 auto;
}
.monitor :deep(.clip-player:not(:fullscreen) .stage) {
  flex: 1 0 auto;
  min-height: 158px;
  aspect-ratio: auto;
  max-height: none;
}
@container (width < 660px) {
  .monitor :deep(.clip-player:not(:fullscreen) .stage) {
    aspect-ratio: 16/9;
  }
}
.monitor :deep(.transport) {
  padding: 0 8px 4px;
}
.monitor :deep(.clip-player:not(:fullscreen) .timeline) {
  height: 20px;
}
.monitor :deep(.clip-player:not(:fullscreen) .controls :is(button, select)) {
  height: 29px;
}
time {
  margin-inline-start: auto;
  color: var(--muted);
  font:
    12px ui-monospace,
    monospace;
}
.active time {
  color: var(--accent);
}
.row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px;
}
.name {
  margin-inline-start: auto;
  color: var(--muted);
  min-width: 0;
}
.name .course-input {
  flex: 1 1 140px;
  width: clamp(135px, 20cqi, 240px);
  background: #1c293e;
  border-color: var(--line);
  color: inherit;
  padding: 6px 8px;
  border-radius: 6px;
}
.icon {
  display: grid;
  place-items: center;
  border: none;
  background: transparent;
  color: inherit;
  width: 32px;
  height: 32px;
  border-radius: 6px;
}
.icon:not(:disabled):hover,
.icon:focus-visible {
  background: #283f5a;
  color: var(--accent);
}
.save-button,
.ai-button {
  display: flex;
  align-items: center;
  gap: 5px;
  margin-inline-start: 6px;
  background: #213957;
  color: #92d8ff;
  font-weight: 600;
  border: 1px solid #39678f;
  border-radius: 6px;
  padding: 5px 9px;
}
.ai-button:hover:not(:disabled),
.ai-button[aria-expanded='true'] {
  background: #9bdeff;
  color: #102340;
}
.save-button {
  color: #102340;
  background: #8ed8ff;
  border-color: #8ed8ff;
}
.save-button:hover:not(:disabled) {
  background: #c5ecff;
}
.save-button:disabled {
  background: #263851;
  color: #b8cce2;
  border-color: #435773;
}
.icon:disabled,
.ai-button:disabled {
  opacity: 0.38;
}
.tool-row .icon:is(:nth-child(3), :nth-child(9)) {
  margin-inline-start: 10px;
  box-shadow: -7px 0 0 -6px var(--line);
}
.tool-row {
  border-bottom: 1px solid var(--line);
  padding-bottom: 7px;
}
details {
  color: var(--muted);
  font-size: 12px;
  margin-top: 6px;
}
summary {
  cursor: pointer;
}
.key-list {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(190px, 100%), 1fr));
  gap: 10px;
  margin-top: 10px;
}
kbd {
  background: #253954;
  padding: 3px 5px;
  border-radius: 4px;
  margin-inline-end: 6px;
}
</style>
