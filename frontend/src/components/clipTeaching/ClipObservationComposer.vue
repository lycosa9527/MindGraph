<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'

import {
  ArrowUpRight,
  CircleDot,
  MessageSquarePlus,
  Plus,
  ScanEye,
  Square,
  Undo2,
  X,
} from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { observationStamp, teachingTags } from '@/utils/clipObservation'
import type { ClipAnchor, ClipLessonDetail, ClipMark } from '@/utils/clipTeachingApi'
import type { ClipClock, ClipSpan } from '@/utils/clipTeachingTimeline'

const props = defineProps<{
  lesson: ClipLessonDetail
  clock: ClipClock
  spans: ClipSpan[]
  busy: boolean
}>()
const emit = defineEmits<{
  pause: []
  send: [body: string, anchor?: ClipAnchor]
  drawing: [state: { tool: ClipMark['kind'] | null; marks: ClipMark[] } | null]
}>()
const { t } = useLanguage()
const tools = [
  { kind: 'pin', icon: CircleDot, key: 'clipTeaching.note.pin' },
  { kind: 'arrow', icon: ArrowUpRight, key: 'clipTeaching.note.arrow' },
  { kind: 'box', icon: Square, key: 'clipTeaching.note.box' },
] as const
const presets = computed(() => teachingTags.map((key) => t(`clipTeaching.note.${key}`)))
const maxTags = 32
const maxMarks = 100
const text = ref<HTMLTextAreaElement>()
const body = ref('')
const composing = ref(false)
const anchor = ref<ClipAnchor | null>(null)
const custom = ref('')
const ranged = ref(false)
const seconds = ref<number | ''>('')
const tool = ref<ClipMark['kind'] | null>(null)
const editingFrame = ref(false)

function frameSpan(id: string, ms: number): ClipSpan | undefined {
  return props.spans.find((span) => span.id === id && span.start <= ms && ms < span.end)
}

const current = computed(
  () => props.lesson.has_video && frameSpan(props.clock.sliceId, props.clock.sourceMs)
)
const captured = computed(() => {
  const frame = anchor.value
  if (!frame || frame.source_version !== props.lesson.source_version || !props.lesson.has_video)
    return
  return frameSpan(frame.slice_id, frame.start_ms)
})
const onFrame = computed(() =>
  Boolean(
    captured.value &&
    anchor.value?.slice_id === props.clock.sliceId &&
    anchor.value.start_ms === props.clock.sourceMs
  )
)
const remaining = computed(() =>
  captured.value && anchor.value ? captured.value.end - anchor.value.start_ms : 0
)
const lengthMs = computed(() => Math.round(Number(seconds.value) * 1000))
const validRange = computed(
  () => !ranged.value || (lengthMs.value > 0 && lengthMs.value <= remaining.value)
)
const startMs = computed(() => {
  if (!captured.value || !anchor.value) return anchor.value?.start_ms ?? 0
  return captured.value.offset + anchor.value.start_ms - captured.value.start
})
const tagOptions = computed(() => [...new Set([...presets.value, ...(anchor.value?.tags ?? [])])])
const canSubmit = computed(() => {
  const frame = anchor.value
  if (props.busy || !composing.value) return false
  if (!frame) return Boolean(body.value.trim())
  return Boolean(
    captured.value &&
    validRange.value &&
    (body.value.trim() || frame.marks.length || frame.tags.length || custom.value.trim())
  )
})

watch(onFrame, (same) => {
  if (!same) hideDrawing()
})
watch(
  () => {
    if (!editingFrame.value || !onFrame.value || !anchor.value) return null
    return { tool: props.busy ? null : tool.value, marks: [...anchor.value.marks] }
  },
  (state) => emit('drawing', state),
  // The player checks its drawing lock synchronously when a thread is selected.
  { flush: 'sync' }
)

function hideDrawing(): void {
  editingFrame.value = false
  tool.value = null
}

function clear(): void {
  hideDrawing()
  composing.value = false
  anchor.value = null
  body.value = ''
  custom.value = ''
  ranged.value = false
  seconds.value = ''
}

function capture(): void {
  if (!current.value || props.busy) return
  if (anchor.value?.marks.length && !window.confirm(t('clipTeaching.note.replaceMarks'))) return
  emit('pause')
  anchor.value = {
    slice_id: props.clock.sliceId,
    source_version: props.lesson.source_version,
    start_ms: props.clock.sourceMs,
    end_ms: null,
    tags: anchor.value?.tags ?? [],
    marks: [],
  }
  seconds.value = Math.min(5, remaining.value / 1000)
  editingFrame.value = true
  // Native pause can publish a final timeupdate between the last clock tick and paint.
  const initial = anchor.value
  requestAnimationFrame(() => {
    if (
      anchor.value !== initial ||
      initial.marks.length ||
      initial.slice_id !== props.clock.sliceId ||
      initial.source_version !== props.lesson.source_version ||
      !current.value
    )
      return
    const delta = props.clock.sourceMs - initial.start_ms
    if (delta <= 0 || delta > 80) return
    initial.start_ms = props.clock.sourceMs
    seconds.value = Math.min(5, remaining.value / 1000)
    editingFrame.value = true
  })
}

function start(general = false): void {
  if (props.busy) return
  if (!composing.value && !general && current.value) capture()
  else emit('pause')
  composing.value = true
  editingFrame.value = onFrame.value
  void nextTick(() => text.value?.focus())
}

function startAt(frame: ClipAnchor): void {
  if (props.busy || !frameSpan(frame.slice_id, frame.start_ms)) return
  const previous = anchor.value
  const same =
    previous?.slice_id === frame.slice_id &&
    previous.start_ms === frame.start_ms &&
    previous.source_version === frame.source_version
  if (
    composing.value &&
    !same &&
    (previous || body.value.trim()) &&
    !window.confirm(t('clipTeaching.note.changeAnchor'))
  )
    return
  emit('pause')
  hideDrawing()
  if (!same) {
    anchor.value = { ...frame, tags: [], marks: [] }
    ranged.value = false
    seconds.value = Math.min(5, remaining.value / 1000)
  }
  if (frame.end_ms != null) {
    ranged.value = true
    seconds.value = (frame.end_ms - frame.start_ms) / 1000
  }
  for (const tag of frame.tags) {
    if (!anchor.value?.tags.includes(tag)) toggleTag(tag)
  }
  composing.value = true
  editingFrame.value = onFrame.value
  void nextTick(() => text.value?.focus())
}

function toggleTag(tag: string): void {
  if (!anchor.value) return
  const tags = anchor.value.tags
  if (tags.includes(tag)) tags.splice(tags.indexOf(tag), 1)
  else if (tags.length < maxTags) tags.push(tag)
}

function addTag(): void {
  const tag = custom.value.trim()
  if (!tag || !anchor.value) return
  if (!anchor.value.tags.includes(tag)) toggleTag(tag)
  if (anchor.value.tags.includes(tag)) custom.value = ''
}

function toggleTool(kind: ClipMark['kind']): void {
  if (!composing.value) start()
  if (!onFrame.value) return
  emit('pause')
  editingFrame.value = true
  tool.value = tool.value === kind ? null : kind
}

function addMark(mark: ClipMark): void {
  if (!onFrame.value || props.busy || !anchor.value || tool.value !== mark.kind) return
  if (anchor.value.marks.length >= maxMarks) return
  anchor.value.marks.push(mark)
  if (anchor.value.marks.length === maxMarks) tool.value = null
}

function send(): void {
  if (!canSubmit.value) return
  const frame = anchor.value
  if (!frame) {
    emit('send', body.value.trim())
    return
  }
  addTag()
  emit('send', body.value.trim(), {
    ...frame,
    end_ms: ranged.value ? frame.start_ms + lengthMs.value : null,
  })
}

defineExpose({ start, startAt, addMark, clear, hideDrawing })
</script>

<template>
  <div
    v-if="!composing"
    class="note-row"
  >
    <button
      v-if="lesson.has_video"
      class="note-primary"
      type="button"
      :disabled="busy || !current"
      @click="start()"
    >
      <ScanEye :size="16" />
      <I18nText k="clipTeaching.note.observe" />
    </button>
    <button
      type="button"
      :disabled="busy"
      @click="start(true)"
    >
      <MessageSquarePlus :size="16" />
      <I18nText k="clipTeaching.note.general" />
    </button>
    <template v-if="lesson.has_video">
      <button
        v-for="item in tools"
        :key="item.kind"
        type="button"
        :disabled="busy || !current"
        @click="toggleTool(item.kind)"
      >
        <component
          :is="item.icon"
          :size="15"
        />
        <I18nText :k="item.key" />
      </button>
    </template>
  </div>
  <fieldset
    v-else
    class="observation-compose"
    :disabled="busy"
  >
    <template v-if="anchor">
      <div class="note-row">
        <strong dir="ltr">
          {{ observationStamp(startMs)
          }}<template v-if="ranged && validRange">
            – {{ observationStamp(startMs + lengthMs) }}</template
          >
        </strong>
        <span v-if="captured?.title">{{ captured.title }}</span>
      </div>
      <div class="note-row">
        <button
          type="button"
          :aria-pressed="!ranged"
          @click="ranged = false"
        >
          <I18nText k="clipTeaching.note.point" />
        </button>
        <button
          type="button"
          :aria-pressed="ranged"
          @click="ranged = true"
        >
          <I18nText k="clipTeaching.note.range" />
        </button>
        <label
          v-if="ranged"
          class="note-row"
        >
          <I18nText k="clipTeaching.note.length" />
          <input
            v-model="seconds"
            type="number"
            min="0.001"
            :max="remaining / 1000"
            step="0.001"
            :aria-invalid="!validRange"
          />
        </label>
      </div>
      <p
        v-if="!onFrame"
        class="hint"
      >
        <I18nText :k="captured ? 'clipTeaching.note.moved' : 'clipTeaching.note.stale'" />
        <button
          type="button"
          :disabled="!current"
          @click="capture"
        >
          <I18nText k="clipTeaching.note.recapture" />
        </button>
      </p>
      <p
        v-if="captured && !validRange"
        class="hint"
        role="alert"
      >
        <I18nText
          k="clipTeaching.note.rangeLimit"
          :params="{ max: remaining / 1000 }"
        />
      </p>
      <div class="note-row">
        <button
          v-for="tag in tagOptions"
          :key="tag"
          type="button"
          :aria-pressed="anchor.tags.includes(tag)"
          :disabled="anchor.tags.length >= maxTags && !anchor.tags.includes(tag)"
          @click="toggleTag(tag)"
        >
          {{ tag }}
          <X
            v-if="anchor.tags.includes(tag)"
            :size="12"
          />
        </button>
      </div>
      <div
        v-if="anchor.tags.length < maxTags"
        class="note-row"
      >
        <input
          v-model="custom"
          maxlength="80"
          :placeholder="t('clipTeaching.note.custom')"
          :aria-label="t('clipTeaching.note.custom')"
          @keydown.enter="!$event.isComposing && addTag()"
        />
        <button
          type="button"
          :disabled="!custom.trim()"
          :aria-label="t('clipTeaching.note.addTag')"
          @click="addTag"
        >
          <Plus :size="16" />
        </button>
      </div>
      <div class="note-row">
        <button
          v-for="item in tools"
          :key="item.kind"
          type="button"
          :aria-pressed="tool === item.kind"
          :disabled="!onFrame || anchor.marks.length >= maxMarks"
          @click="toggleTool(item.kind)"
        >
          <component
            :is="item.icon"
            :size="15"
          />
          <I18nText :k="item.key" />
        </button>
        <button
          type="button"
          :disabled="!anchor.marks.length"
          :aria-label="t('clipTeaching.note.undo')"
          :title="t('clipTeaching.note.undo')"
          @click="anchor.marks.pop()"
        >
          <Undo2 :size="15" />
          <span v-if="anchor.marks.length">{{ anchor.marks.length }}</span>
        </button>
      </div>
      <p
        v-if="tool"
        class="hint"
      >
        <I18nText :k="tool === 'pin' ? 'clipTeaching.note.tap' : 'clipTeaching.note.drag'" />
      </p>
      <p
        v-else-if="anchor.marks.length >= maxMarks"
        class="hint"
      >
        <I18nText
          k="clipTeaching.note.limit"
          :params="{ count: maxMarks }"
        />
      </p>
    </template>
    <strong v-else><I18nText k="clipTeaching.note.general" /></strong>
    <textarea
      ref="text"
      v-model="body"
      rows="3"
      maxlength="2000"
      :aria-label="t(anchor ? 'clipTeaching.note.placeholder' : 'clipTeaching.commentPlaceholder')"
      :placeholder="t(anchor ? 'clipTeaching.note.placeholder' : 'clipTeaching.commentPlaceholder')"
      @focus="editingFrame = onFrame"
    />
    <div class="note-row actions">
      <button
        type="button"
        @click="clear"
      >
        <I18nText k="clipTeaching.note.cancel" />
      </button>
      <button
        type="button"
        class="note-primary"
        :disabled="!canSubmit"
        @click="send"
      >
        <I18nText k="clipTeaching.commentSend" />
      </button>
    </div>
  </fieldset>
</template>

<style scoped>
.observation-compose {
  min-width: 0;
  margin: 0;
  padding: 12px;
  border: 1px solid #c9d8f2;
  border-radius: 14px;
  background: #f5f8ff;
  display: grid;
  gap: 9px;
}
strong {
  color: var(--accent);
  font-variant-numeric: tabular-nums;
}
.hint {
  color: var(--muted);
  margin: 0;
}
input {
  flex: 1;
  min-width: 0;
}
input[type='number'] {
  flex: none;
  width: 94px;
}
.actions {
  justify-content: flex-end;
}
</style>
