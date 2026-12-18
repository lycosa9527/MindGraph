<script setup lang="ts">
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'

import { AudioLines, RotateCcw, Save, Settings2 } from '@lucide/vue'

import ClipEditorStudio from '@/components/clipTeaching/ClipEditorStudio.vue'
import I18nText from '@/components/common/I18nText.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { useAuthStore } from '@/stores/auth'
import { useClipEditor } from '@/utils/clipEditor'
import {
  clipDraftKey,
  fetchCloudDraft,
  readClipDraft,
  saveClipDraft,
  saveCloudDraft,
} from '@/utils/clipLocalDraft'
import {
  type ClipLessonDetail,
  type ClipSlice,
  fetchClipLesson,
  saveClipSequence,
  startClipAnalysis,
} from '@/utils/clipTeachingApi'
import type { ClipClock } from '@/utils/clipTeachingTimeline'

const props = defineProps<{
  lesson: ClipLessonDetail
  initialClock?: ClipClock
}>()
const emit = defineEmits<{
  saved: [detail: ClipLessonDetail]
  dirty: [value: boolean]
  busy: [value: boolean]
  finished: [detail: ClipLessonDetail]
}>()
const { t } = useLanguage()
const auth = useAuthStore()
const editor = useClipEditor()
const { dirty, valid, title, slices } = editor
const draftKey = computed(() => clipDraftKey(auth.user?.id, props.lesson))
const cloudDraft = computed(
  () => !props.lesson.can_manage && props.lesson.video_storage !== 'local'
)
const localDraft = shallowRef<ClipSlice[]>()
const remoteDraft = shallowRef<ClipSlice[]>()
const viewingDraft = ref<'local' | 'cloud'>()
const draftStatus = computed(() => {
  if (dirty.value)
    return cloudDraft.value ? 'clipTeaching.draft.unsaved' : 'clipTeaching.inline.localUnsaved'
  if (viewingDraft.value === 'local') return 'clipTeaching.inline.localSaved'
  if (viewingDraft.value === 'cloud') return 'clipTeaching.draft.saved'
  return cloudDraft.value ? 'clipTeaching.draft.hint' : 'clipTeaching.inline.localHint'
})
const busy = ref(false)
const conflict = ref(false)
const failure = ref('')
const canSave = computed(
  () =>
    (dirty.value || (cloudDraft.value && viewingDraft.value === 'local')) &&
    valid.value &&
    !busy.value &&
    !conflict.value &&
    (props.lesson.can_manage || (!!draftKey.value && slices.value.length > 0))
)
const canFinish = computed(
  () =>
    !busy.value &&
    !conflict.value &&
    !viewingDraft.value &&
    valid.value &&
    slices.value.length > 0 &&
    (!dirty.value || props.lesson.can_manage)
)
let revision: number
let recording = ''
let generation = 0
let draftRead: AbortController | undefined
let draftWrite: AbortController | undefined

// Loading only offers an Open button. It never replaces active edits or uploads a browser draft.
watch(
  [draftKey, cloudDraft, () => props.lesson.source_version, () => props.lesson.has_video],
  async ([key, cloud, , hasVideo], _previous, onCleanup) => {
    remoteDraft.value = undefined
    if (!key || !cloud || !hasVideo) return
    const controller = new AbortController()
    draftRead = controller
    onCleanup(() => controller.abort())
    try {
      const draft = await fetchCloudDraft(props.lesson, controller.signal)
      if (!controller.signal.aborted) remoteDraft.value = draft
    } catch (error) {
      if (controller.signal.aborted) return
      if (error instanceof Error && error.message === 'source_changed') conflict.value = true
      else failure.value = 'clipTeaching.draft.loadFailed'
    }
  },
  { immediate: true }
)

function install(detail: ClipLessonDetail, retainPosition = false): void {
  revision = detail.revision
  const key = `${detail.id}:${detail.source_version}`
  const sameSource = key === recording
  recording = key
  viewingDraft.value = undefined
  localDraft.value = readClipDraft(draftKey.value, detail)
  editor.reset(
    detail.title,
    detail.slices,
    (sameSource && editor.duration.value) || detail.duration_ms || 0,
    retainPosition && sameSource
  )
  failure.value = ''
  conflict.value = false
}

// Metadata, player ticks and tab changes must not overwrite local edits or undo history.
watch(
  [
    () => props.lesson.id,
    () => props.lesson.source_version,
    () => props.lesson.revision,
    draftKey,
    cloudDraft,
  ],
  ([id, version, next, key, cloud], [oldId, oldVersion, , oldKey, oldCloud]) => {
    const sameRecording =
      id === oldId && version === oldVersion && key === oldKey && cloud === oldCloud
    if (sameRecording && next === revision) return
    generation++
    draftWrite?.abort()
    busy.value = false
    if (sameRecording && dirty.value) {
      conflict.value = true
      return
    }
    install(props.lesson)
    const clock = props.initialClock
    if (oldId == null && clock?.sliceId) {
      const slice = slices.value.find((item) => item.id === clock.sliceId)
      if (slice) editor.select(slice, clock.sourceMs)
    }
  },
  { immediate: true }
)
watch(busy, (value) => emit('busy', value), { flush: 'sync' })
watch(dirty, (value) => emit('dirty', value))
watch(slices, () => {
  failure.value = ''
})
onBeforeUnmount(() => {
  generation++
  draftWrite?.abort()
})

function openDraft(location: 'local' | 'cloud'): void {
  const draft = location === 'cloud' ? remoteDraft.value : localDraft.value
  if (!draft || dirty.value || busy.value || conflict.value) return
  editor.reset(props.lesson.title, draft, editor.duration.value)
  viewingDraft.value = location
  failure.value = ''
}

async function savePrivateDraft(): Promise<void> {
  const next = slices.value
  if (!cloudDraft.value) {
    if (!saveClipDraft(draftKey.value, props.lesson.source_version, next)) {
      failure.value = 'clipTeaching.inline.localFailed'
      return
    }
    localDraft.value = next
    viewingDraft.value = 'local'
    editor.reset(props.lesson.title, next, editor.duration.value, true)
    failure.value = ''
    return
  }
  const request = ++generation
  draftWrite = new AbortController()
  busy.value = true
  failure.value = ''
  try {
    const saved = await saveCloudDraft(props.lesson, next, draftWrite.signal)
    if (request !== generation) return
    draftRead?.abort()
    remoteDraft.value = saved
    if (slices.value !== next) return
    viewingDraft.value = 'cloud'
    editor.reset(props.lesson.title, saved, editor.duration.value, true)
    failure.value = ''
  } catch (error) {
    if (request !== generation) return
    if (error instanceof Error && error.message === 'source_changed') conflict.value = true
    else failure.value = 'clipTeaching.draft.failed'
  } finally {
    if (request === generation) busy.value = false
  }
}

async function save(finish = false): Promise<void> {
  if (finish ? !canFinish.value : !canSave.value) return
  if (!props.lesson.can_manage && !finish) return savePrivateDraft()
  const request = ++generation
  busy.value = true
  failure.value = ''
  let starting = false
  try {
    let detail = props.lesson
    if (dirty.value && props.lesson.can_manage) {
      detail = await saveClipSequence(props.lesson.id, title.value.trim(), revision, slices.value)
      if (request !== generation) return
      install(detail, true)
      emit('saved', detail)
    }
    if (finish) {
      starting = true
      await startClipAnalysis(detail.id, detail.source_version, detail.revision)
      if (request === generation) emit('finished', { ...detail, editing_finished: true })
    }
  } catch (error) {
    if (request !== generation) return
    const code = error instanceof Error ? error.message : ''
    if (code === 'revision_conflict' || code === 'source_changed') conflict.value = true
    else
      failure.value =
        code === 'slice_invalid'
          ? 'clipTeaching.editor.invalid'
          : starting
            ? 'clipTeaching.editor.finishFailed'
            : 'clipTeaching.saveFailed'
  } finally {
    if (request === generation) busy.value = false
  }
}

async function reset(): Promise<void> {
  if (busy.value || (dirty.value && !window.confirm(t('clipTeaching.editor.leave')))) return
  if (!conflict.value) {
    install(props.lesson)
    return
  }
  const request = ++generation
  busy.value = true
  try {
    const detail = await fetchClipLesson(props.lesson.id)
    if (request !== generation) return
    install(detail)
    // The room's published track must also adopt the latest server revision.
    emit('saved', detail)
  } catch {
    if (request === generation) failure.value = 'clipTeaching.loadFailed'
  } finally {
    if (request === generation) busy.value = false
  }
}
</script>

<template>
  <section
    class="inline-editor"
    :aria-busy="busy"
  >
    <div class="actions">
      <span role="status">
        <I18nText
          v-if="!lesson.can_manage"
          :k="draftStatus"
        />
        <I18nText
          v-else
          :k="dirty ? 'clipTeaching.editor.unsaved' : 'clipTeaching.editor.saved'"
        />
      </span>
      <RouterLink
        v-if="lesson.can_manage"
        class="editor-tool"
        :to="`/clip-teaching/${lesson.id}/edit`"
      >
        <Settings2 :size="15" /><I18nText k="clipTeaching.inline.manage" />
      </RouterLink>
      <button
        v-if="remoteDraft && !viewingDraft && !dirty && !conflict"
        type="button"
        class="editor-tool open-draft"
        :disabled="busy"
        @click="openDraft('cloud')"
      >
        <I18nText k="clipTeaching.draft.open" />
      </button>
      <button
        v-if="localDraft && !viewingDraft && !dirty && !conflict"
        type="button"
        class="editor-tool open-draft"
        :disabled="busy"
        @click="openDraft('local')"
      >
        <I18nText k="clipTeaching.inline.openDraft" />
      </button>
      <button
        v-if="!conflict"
        type="button"
        class="editor-tool"
        :disabled="(!dirty && !viewingDraft) || busy"
        @click="reset"
      >
        <RotateCcw :size="15" /><I18nText
          :k="viewingDraft ? 'clipTeaching.inline.shared' : 'clipTeaching.inline.reset'"
        />
      </button>
      <button
        v-if="lesson.can_manage"
        type="button"
        class="course-action"
        :disabled="!canSave"
        @click="save()"
      >
        <Save :size="15" />
        <I18nText
          :k="busy && !conflict ? 'clipTeaching.editor.saving' : 'clipTeaching.editor.save'"
        />
      </button>
      <button
        v-if="!lesson.editing_finished || (dirty && lesson.can_manage)"
        type="button"
        class="course-action finish"
        :disabled="!canFinish"
        @click="save(true)"
      >
        <AudioLines :size="15" /><I18nText
          :k="lesson.can_manage ? 'clipTeaching.editor.finish' : 'clipTeaching.editor.finishSaved'"
        />
      </button>
    </div>
    <div
      v-if="conflict"
      role="alert"
    >
      <I18nText k="clipTeaching.editor.conflict" />
      <button
        type="button"
        class="editor-tool"
        :disabled="busy"
        @click="reset"
      >
        <I18nText k="clipTeaching.editor.reload" />
      </button>
    </div>
    <div
      v-if="failure || (dirty && !valid)"
      role="alert"
    >
      <I18nText :k="failure || 'clipTeaching.editor.invalid'" />
    </div>
    <ClipEditorStudio
      :key="`${lesson.id}:${lesson.source_version}`"
      :editor="editor"
      :lesson-id="lesson.id"
      :source-version="lesson.source_version"
      :local="!lesson.can_manage"
      :cloud-draft="cloudDraft"
      :can-save="canSave"
      :busy="busy"
      :inert="busy"
      @save="save()"
    />
  </section>
</template>

<style scoped>
.inline-editor {
  display: flex;
  flex-direction: column;
  flex: 1;
  gap: 8px;
  font-size: 13px;
}
.actions,
[role='alert'] {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}
[role='status'] {
  flex: 1 1 130px;
  color: var(--muted);
}
[role='alert'] {
  color: #933b18;
  background: #fff2e9;
  padding: 8px 10px;
  border-radius: 8px;
}
.editor-tool,
.inline-editor .course-action {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  min-height: 34px;
  padding: 6px 9px;
  border-radius: 8px;
  font-size: 13px;
  text-decoration: none;
}
.editor-tool {
  color: #23406b;
  background: white;
  border: 1px solid var(--line);
}
.inline-editor .course-action:not(.finish, :disabled),
.editor-tool:not(:disabled):hover {
  background: #ebf2ff;
  color: var(--accent);
}
.editor-tool:disabled {
  color: #7d8ba4;
  background: #f7f9fc;
}
</style>
