<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'

import { Clock3, Link2, ListFilter, MessageSquare, PenLine, Play, Trash2 } from '@lucide/vue'

import ClipObservationComposer from '@/components/clipTeaching/ClipObservationComposer.vue'
import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import { formatInBeijing } from '@/utils/beijingClock'
import { isPlayableObservation, observationStamp } from '@/utils/clipObservation'
import { addClipComment, deleteClipComment } from '@/utils/clipTeachingApi'
import type { ClipAnchor, ClipComment, ClipLessonDetail, ClipMark } from '@/utils/clipTeachingApi'
import { type ClipClock, clipSequence, sequencePosition } from '@/utils/clipTeachingTimeline'
import { copyTextToClipboard } from '@/utils/copyTextToClipboard'

const props = defineProps<{
  lesson: ClipLessonDetail
  comments: ClipComment[]
  clock: ClipClock
  duration: number
  selectedId: number | null
}>()
const emit = defineEmits<{
  select: [comment: ClipComment]
  pause: []
  posted: []
  updated: [comments: ClipComment[]]
  drawing: [state: { tool: ClipMark['kind'] | null; marks: ClipMark[] } | null]
  filter: [tag: string]
}>()

const { t } = useLanguage()
const notify = useNotifications()
const root = ref<HTMLElement>()
const composer = ref<InstanceType<typeof ClipObservationComposer>>()
const filter = ref('')
const busy = ref(false)
const replies = ref<Record<number, string>>({})
const replyTo = ref<number | null>(null)
let generation = 0

const spans = computed(() =>
  clipSequence(props.lesson.slices, props.duration || props.lesson.duration_ms || 0)
)
const allLabel = computed(() => `${t('clipTeaching.note.all')} (${props.comments.length})`)
const tags = computed(() => [...new Set(props.comments.flatMap((item) => item.tags))])
const threads = computed(() =>
  props.comments
    .filter((item) => !filter.value || item.tags.includes(filter.value))
    .map((comment) => {
      const { start_ms: start, end_ms: end, slice_id: id } = comment
      const playable = isPlayableObservation(comment, props.lesson, props.duration)
      const position =
        playable && id && start != null ? sequencePosition(spans.value, id, start) : null
      const ms = position ?? start ?? 0
      const range = start != null && end != null ? ` – ${observationStamp(ms + end - start)}` : ''
      return { comment, playable, timestamp: observationStamp(ms) + range }
    })
)

watch(filter, (tag) => emit('filter', tag))
watch(tags, (values) => {
  if (!values.includes(filter.value)) filter.value = ''
})
watch(
  () => props.comments.find((item) => item.id === props.selectedId)?.id,
  async (id) => {
    if (id == null) return
    composer.value?.hideDrawing()
    if (!threads.value.some(({ comment }) => comment.id === id)) filter.value = ''
    await nextTick()
    root.value?.querySelector(`[data-thread="${id}"]`)?.scrollIntoView?.({ block: 'nearest' })
  },
  { immediate: true }
)

watch(
  () => props.lesson.id,
  () => {
    generation++
    busy.value = false
    filter.value = ''
    replies.value = {}
    replyTo.value = null
    composer.value?.clear()
  }
)
onBeforeUnmount(() => {
  generation++
  emit('drawing', null)
})

async function mutate(task: () => Promise<ClipComment[]>): Promise<boolean> {
  if (busy.value) return false
  const request = generation
  busy.value = true
  try {
    const items = await task()
    if (request !== generation) return false
    emit('updated', items)
    return true
  } catch {
    if (request === generation) notify.errorKey('clipTeaching.saveFailed')
    return false
  } finally {
    if (request === generation) busy.value = false
  }
}

async function send(body: string, anchor?: ClipAnchor): Promise<void> {
  if (await mutate(() => addClipComment(props.lesson.id, body, null, anchor))) {
    composer.value?.clear()
    if (anchor) emit('posted')
    if (filter.value && !anchor?.tags.includes(filter.value)) filter.value = ''
  }
}

function toggleReply(id: number): void {
  if (replyTo.value === id) {
    replyTo.value = null
    return
  }
  emit('pause')
  replyTo.value = id
  void nextTick(() =>
    root.value?.querySelector<HTMLTextAreaElement>('.reply-box textarea')?.focus()
  )
}

async function sendReply(id: number): Promise<void> {
  const body = replies.value[id]?.trim()
  if (body && (await mutate(() => addClipComment(props.lesson.id, body, id)))) {
    delete replies.value[id]
    replyTo.value = null
  }
}

async function remove(comment: ClipComment): Promise<void> {
  const key = comment.replies.length ? 'clipTeaching.note.removeThread' : 'clipTeaching.note.remove'
  if (!comment.can_delete || !window.confirm(t(key))) return
  if (await mutate(() => deleteClipComment(props.lesson.id, comment.id))) {
    delete replies.value[comment.id]
    if (replyTo.value === comment.id) replyTo.value = null
  }
}

async function copyLink(id: number): Promise<void> {
  try {
    const url = new URL(
      `/clip-teaching/${encodeURIComponent(props.lesson.id)}`,
      window.location.origin
    )
    url.searchParams.set('observation', String(id))
    await copyTextToClipboard(url.href)
    notify.successKey('clipTeaching.note.copied')
  } catch {
    notify.errorKey('clipTeaching.note.copyFailed')
  }
}

function select(comment: ClipComment): void {
  composer.value?.hideDrawing()
  emit('select', comment)
}

defineExpose({
  start: () => composer.value?.start(),
  startAt: (anchor: ClipAnchor) => composer.value?.startAt(anchor),
  hideDrawing: () => composer.value?.hideDrawing(),
  addMark: (mark: ClipMark) => composer.value?.addMark(mark),
})
</script>

<template>
  <section
    ref="root"
    class="clip-comments"
    :aria-busy="busy"
  >
    <ClipObservationComposer
      ref="composer"
      :lesson="lesson"
      :clock="clock"
      :spans="spans"
      :busy="busy"
      @pause="emit('pause')"
      @drawing="emit('drawing', $event)"
      @send="send"
    />
    <label
      v-if="tags.length"
      class="note-row filter"
    >
      <ListFilter :size="16" />
      <select
        v-model="filter"
        :aria-label="t('clipTeaching.note.filter')"
      >
        <option value="">{{ allLabel }}</option>
        <option
          v-for="tag in tags"
          :key="tag"
          :value="tag"
        >
          {{ tag }}
        </option>
      </select>
    </label>
    <p
      v-if="!comments.length"
      class="empty"
    >
      <I18nText k="clipTeaching.commentsEmpty" />
    </p>
    <article
      v-for="{ comment, playable, timestamp } in threads"
      :key="comment.id"
      :data-thread="comment.id"
      :aria-current="selectedId === comment.id ? 'true' : undefined"
      class="thread"
    >
      <header class="note-row">
        <strong
          ><template v-if="comment.author_name">{{ comment.author_name }}</template
          ><I18nText
            v-else
            k="clipTeaching.anonymous"
        /></strong>
        <time v-if="comment.created_at">{{ formatInBeijing(comment.created_at) }}</time>
      </header>
      <div
        v-if="comment.start_ms != null"
        class="note-row"
      >
        <button
          v-if="playable"
          class="timestamp"
          type="button"
          :title="t(comment.end_ms == null ? 'clipTeaching.note.seek' : 'clipTeaching.note.replay')"
          @click="select(comment)"
        >
          <Clock3
            v-if="comment.end_ms == null"
            :size="15"
          />
          <Play
            v-else
            :size="15"
          />
          <bdi dir="ltr">{{ timestamp }}</bdi>
        </button>
        <span
          v-else
          class="stale"
        >
          <bdi dir="ltr">{{ timestamp }}</bdi>
          <I18nText k="clipTeaching.note.stale" />
        </span>
        <span
          v-if="comment.marks.length"
          class="note-row mark-count"
        >
          <PenLine :size="13" />
          <I18nText
            k="clipTeaching.note.marks"
            :params="{ count: comment.marks.length }"
          />
        </span>
        <span
          v-for="tag in comment.tags"
          :key="tag"
          class="tag"
          >{{ tag }}</span
        >
      </div>
      <p v-if="comment.body">{{ comment.body }}</p>
      <div class="note-row thread-actions">
        <button
          type="button"
          :disabled="busy"
          :aria-expanded="replyTo === comment.id"
          @click="toggleReply(comment.id)"
        >
          <MessageSquare :size="15" />
          <I18nText k="clipTeaching.reply" />
          <span v-if="comment.replies.length">{{ comment.replies.length }}</span>
        </button>
        <button
          type="button"
          :title="t('clipTeaching.note.copy')"
          :aria-label="t('clipTeaching.note.copy')"
          @click="copyLink(comment.id)"
        >
          <Link2 :size="16" />
        </button>
        <button
          v-if="comment.can_delete"
          type="button"
          :disabled="busy"
          :title="t('clipTeaching.deleteComment')"
          :aria-label="t('clipTeaching.deleteComment')"
          @click="remove(comment)"
        >
          <Trash2 :size="15" />
        </button>
      </div>
      <article
        v-for="reply in comment.replies"
        :key="reply.id"
        class="reply"
      >
        <header class="note-row">
          <strong
            ><template v-if="reply.author_name">{{ reply.author_name }}</template
            ><I18nText
              v-else
              k="clipTeaching.anonymous"
          /></strong>
          <time v-if="reply.created_at">{{ formatInBeijing(reply.created_at) }}</time>
          <button
            v-if="reply.can_delete"
            type="button"
            :disabled="busy"
            :title="t('clipTeaching.deleteComment')"
            :aria-label="t('clipTeaching.deleteComment')"
            @click="remove(reply)"
          >
            <Trash2 :size="14" />
          </button>
        </header>
        <p>{{ reply.body }}</p>
      </article>
      <div
        v-if="replyTo === comment.id"
        class="note-row reply-box"
      >
        <textarea
          v-model="replies[comment.id]"
          rows="2"
          maxlength="2000"
          :disabled="busy"
          :aria-label="t('clipTeaching.replyPlaceholder')"
          :placeholder="t('clipTeaching.replyPlaceholder')"
        />
        <button
          type="button"
          class="note-primary"
          :disabled="busy || !replies[comment.id]?.trim()"
          @click="sendReply(comment.id)"
        >
          <I18nText k="clipTeaching.commentSend" />
        </button>
      </div>
    </article>
  </section>
</template>

<style scoped>
.clip-comments {
  --accent: #2055cf;
  --muted: #556783;
  --line: #dfe6f0;
  min-width: 0;
  min-height: 0;
  overflow: auto;
  padding: 12px;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-content: start;
  gap: 12px;
  font-size: 13px;
  line-height: 1.5;
  color: #152440;
  overflow-wrap: anywhere;
}
.clip-comments :deep(.note-row) {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}
.clip-comments :deep(:is(button, textarea, select, input)) {
  box-sizing: border-box;
  max-width: 100%;
  background: white;
  color: inherit;
  font: inherit;
  border: 1px solid #c8d3e2;
  border-radius: 9px;
  padding: 6px 9px;
}
.clip-comments :deep(textarea) {
  resize: vertical;
  width: 100%;
  font-size: 14px;
}
.clip-comments :deep(button) {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  padding: 5px 8px;
  min-height: 32px;
  border-color: var(--line);
  cursor: pointer;
  color: var(--muted);
}
.clip-comments :deep(button:disabled) {
  cursor: not-allowed;
  opacity: 0.55;
}
.clip-comments :deep(button:not(:disabled):hover),
.clip-comments :deep(button[aria-pressed='true']) {
  background: #e7efff;
  color: var(--accent);
  border-color: #8eaff4;
}
.clip-comments :deep(button.note-primary) {
  background: var(--accent);
  color: white;
  border-color: transparent;
  font-weight: 600;
  padding: 7px 12px;
}
.clip-comments :deep(button.note-primary:not(:disabled):hover) {
  background: #1642ad;
  color: white;
}
.clip-comments :deep(:focus-visible) {
  outline: 2px solid #4796fa;
  outline-offset: 2px;
}
.filter select {
  flex: 1;
  min-width: 0;
}
.empty,
.filter,
.mark-count,
time {
  color: var(--muted);
}
.empty {
  margin: 18px 0;
  text-align: center;
}
.thread {
  background: white;
  border: 1px solid var(--line);
  border-radius: 14px;
  padding: 12px;
  display: grid;
  gap: 8px;
  scroll-margin: 12px;
}
.thread[aria-current] {
  border-color: #6e99ee;
  box-shadow: inset 3px 0 var(--accent);
  background: #f5f8ff;
}
time {
  font-size: 12px;
  margin-inline-start: auto;
}
.thread p {
  margin: 0;
  white-space: pre-wrap;
  font-size: 14px;
}
.clip-comments .thread .timestamp {
  color: var(--accent);
  background: #edf3ff;
  border: 0;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}
.stale {
  color: #8b4e0a;
}
.stale bdi {
  margin-inline-end: 6px;
}
.tag {
  background: #edf6f6;
  color: #17665f;
  border-radius: 7px;
  padding: 3px 7px;
}
.thread-actions button,
.reply button {
  border-color: transparent;
  background: transparent;
}
.reply {
  padding-inline-start: 10px;
  border-inline-start: 2px solid var(--line);
}
.reply-box {
  justify-content: flex-end;
}
</style>
