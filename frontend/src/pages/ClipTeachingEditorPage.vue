<script setup lang="ts">
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRoute, useRouter } from 'vue-router'

import { useEventListener } from '@vueuse/core'

import { ArrowLeft, AudioLines, Presentation, Save, Upload } from '@lucide/vue'

import ClipEditorStudio from '@/components/clipTeaching/ClipEditorStudio.vue'
import ClipTeachingSlideStrip from '@/components/clipTeaching/ClipTeachingSlideStrip.vue'
import I18nText from '@/components/common/I18nText.vue'
import { uploadVodFile } from '@/composables/admin/uploadVodFile'
import { useLanguage } from '@/composables/core/useLanguage'
import { useClipEditor } from '@/utils/clipEditor'
import {
  type ClipLessonDetail,
  fetchClipLesson,
  registerClipMedia,
  saveClipSequence,
  signClipUpload,
  startClipAnalysis,
  uploadClipDeck,
  uploadClipVideo,
  uploadClipVideoToCos,
} from '@/utils/clipTeachingApi'

const route = useRoute()
const router = useRouter()
const { t } = useLanguage()
const lessonId = computed(() => String(route.params.id))
const room = computed(() => `/clip-teaching/${lessonId.value}`)
const lesson = shallowRef<ClipLessonDetail>()
const editor = useClipEditor()
const { title, dirty, valid, slices, duration } = editor
const loading = ref(false)
const conflict = ref(false)
const failure = ref('')
const saving = ref(false)
const uploading = ref(false)
const progress = ref<number>()
const videoInput = ref<HTMLInputElement>()
const showDeck = ref(false)
const failedUpload = shallowRef<{ file: File; kind: 'deck' | 'video' }>()
const busy = computed(() => saving.value || uploading.value || loading.value)
const canSave = computed(() => dirty.value && valid.value && !busy.value && !conflict.value)
let generation = 0

function canLeave(): boolean {
  if (saving.value || uploading.value) return false
  return !dirty.value || window.confirm(t('clipTeaching.editor.leave'))
}

onBeforeRouteLeave(canLeave)
onBeforeRouteUpdate((to, from) => to.params.id === from.params.id || canLeave())
useEventListener(window, 'beforeunload', (event) => {
  if (dirty.value || saving.value || uploading.value) event.preventDefault()
})

function install(detail: ClipLessonDetail, retainPosition = false): void {
  if (!detail.can_manage) {
    lesson.value = undefined
    editor.reset('', [], 0)
    void router.replace(room.value)
    return
  }
  // Local metadata is supplied by the mounted player only once per recording.
  const sameSource =
    lesson.value?.id === detail.id && lesson.value.source_version === detail.source_version
  lesson.value = detail
  editor.reset(
    detail.title,
    detail.slices,
    (sameSource && duration.value) || detail.duration_ms || 0,
    retainPosition
  )
  conflict.value = false
  failure.value = ''
  failedUpload.value = undefined
}

async function load(): Promise<void> {
  const request = ++generation
  loading.value = true
  failure.value = ''
  try {
    const detail = await fetchClipLesson(lessonId.value)
    if (request === generation) install(detail)
  } catch {
    if (request === generation) failure.value = 'clipTeaching.loadFailed'
  } finally {
    if (request === generation) loading.value = false
  }
}

function reload(): void {
  if (canLeave()) void load()
}

watch(
  lessonId,
  () => {
    lesson.value = undefined
    editor.reset('', [], 0)
    conflict.value = false
    showDeck.value = false
    failedUpload.value = undefined
    void load()
  },
  { immediate: true }
)
onBeforeUnmount(() => {
  generation += 1
})

// A deck job runs independently of the sequence. Never replace a draft or adopt
// another admin's revision when polling for the rendered slides.
function mergeDeck(detail: ClipLessonDetail): void {
  const current = lesson.value
  if (!current || detail.id !== current.id) return
  if (
    !detail.can_manage ||
    detail.revision !== current.revision ||
    detail.source_version !== current.source_version
  ) {
    conflict.value = true
  }
  lesson.value = { ...current, preview_status: detail.preview_status, has_deck: detail.has_deck }
}

watch([lesson, busy], ([current, blocked], _, cleanup) => {
  if (blocked || current?.preview_status !== 'pending') return
  const id = current.id
  let active = true
  let timer: ReturnType<typeof setTimeout>
  async function poll(): Promise<void> {
    try {
      const detail = await fetchClipLesson(id)
      if (active) mergeDeck(detail)
    } catch {
      if (active) timer = setTimeout(poll, 4000)
    }
  }
  timer = setTimeout(poll, 2000)
  cleanup(() => {
    active = false
    clearTimeout(timer)
  })
})

async function save(finish = false): Promise<void> {
  const current = lesson.value
  if (!current?.can_manage || busy.value || !valid.value || conflict.value) return
  if (finish ? !current.has_video || !slices.value.length : !dirty.value) return
  let starting = false
  saving.value = true
  failure.value = ''
  try {
    let result = current
    if (dirty.value) {
      result = await saveClipSequence(
        current.id,
        title.value.trim(),
        current.revision,
        slices.value
      )
      install(result, true)
    }
    if (finish) {
      starting = true
      await startClipAnalysis(result.id, result.source_version, result.revision)
    }
  } catch (error) {
    const code = error instanceof Error ? error.message : ''
    if (code === 'revision_conflict' || code === 'source_changed') conflict.value = true
    else
      failure.value =
        code === 'slice_invalid'
          ? 'clipTeaching.editor.invalid'
          : starting
            ? 'clipTeaching.editor.finishFailed'
            : 'clipTeaching.saveFailed'
    return
  } finally {
    saving.value = false
  }
  if (finish) await router.push(room.value)
}

async function uploadVideo(current: ClipLessonDetail, file: File): Promise<void> {
  const { id, revision } = current
  if (current.video_storage === 'cos') {
    progress.value = 0
    install(
      await uploadClipVideoToCos(id, file, revision, (percent) => {
        progress.value = percent
      })
    )
    return
  }
  if (current.video_storage === 'local') {
    install(await uploadClipVideo(id, file, revision))
    return
  }
  progress.value = 0
  await uploadVodFile({
    file,
    title: current.title,
    signUpload: () => signClipUpload(id),
    onProgress: ({ percent }) => {
      progress.value = Math.round(percent * 100)
    },
    registerMedia: async (payload) => {
      const result = await registerClipMedia(id, payload, revision)
      install(result)
      return { id: result.vod_media_id || result.id }
    },
  })
}

async function upload(kind: 'deck' | 'video', file: File): Promise<void> {
  const current = lesson.value
  if (!current?.can_manage || busy.value || conflict.value) return
  if (kind === 'video') {
    if (dirty.value) return
    if (current.has_video && !window.confirm(t('clipTeaching.editor.replaceConfirm'))) return
  }
  uploading.value = true
  progress.value = undefined
  failedUpload.value = undefined
  failure.value = ''
  try {
    if (kind === 'deck') mergeDeck(await uploadClipDeck(current.id, file))
    else await uploadVideo(current, file)
  } catch (error) {
    const code = error instanceof Error ? error.message : ''
    if (code === 'revision_conflict') conflict.value = true
    else {
      failedUpload.value = { kind, file }
      failure.value =
        code === 'deck_invalid' || code === 'deck_too_large'
          ? 'clipTeaching.deckInvalid'
          : 'clipTeaching.editor.uploadFailed'
    }
  } finally {
    uploading.value = false
  }
}

function chooseVideo(): void {
  const input = videoInput.value
  const file = input?.files?.[0]
  if (!file || !input) return
  input.value = ''
  void upload('video', file)
}
</script>

<template>
  <div class="min-h-0 flex-1">
    <div
      class="course-space clip-editor"
      data-theme="Udacity"
    >
      <div class="course-shell">
        <header>
          <button
            type="button"
            class="editor-tool"
            :disabled="busy"
            @click="router.push(room)"
          >
            <ArrowLeft :size="16" /><I18nText k="clipTeaching.editor.room" />
          </button>
          <h1><I18nText k="clipTeaching.editor.heading" /></h1>
          <template v-if="lesson">
            <span role="status">
              <I18nText
                v-if="dirty"
                k="clipTeaching.editor.unsaved"
              /><I18nText
                v-else
                k="clipTeaching.editor.saved"
              />
            </span>
            <button
              type="button"
              class="course-action"
              :disabled="!canSave"
              @click="save()"
            >
              <Save :size="16" />
              <I18nText
                v-if="saving"
                k="clipTeaching.editor.saving"
              /><I18nText
                v-else
                k="clipTeaching.editor.save"
              />
            </button>
            <button
              v-if="lesson.has_video && (!lesson.editing_finished || dirty)"
              class="course-action finish"
              type="button"
              :disabled="busy || conflict || !valid || !slices.length"
              @click="save(true)"
            >
              <AudioLines :size="16" /><I18nText k="clipTeaching.editor.finish" />
            </button>
          </template>
        </header>
        <div
          v-if="loading"
          role="status"
        >
          <I18nText k="clipTeaching.loading" />
        </div>
        <div
          v-if="conflict"
          role="alert"
        >
          <I18nText k="clipTeaching.editor.conflict" />
          <button
            class="editor-tool"
            type="button"
            :disabled="busy"
            @click="reload"
          >
            <I18nText k="clipTeaching.editor.reload" />
          </button>
        </div>
        <div
          v-if="failure"
          role="alert"
        >
          <I18nText :k="failure" />
          <button
            v-if="failedUpload"
            type="button"
            class="editor-tool"
            :disabled="busy || conflict || (failedUpload.kind === 'video' && dirty)"
            @click="upload(failedUpload.kind, failedUpload.file)"
          >
            <I18nText k="clipTeaching.editor.retry" />
          </button>
          <button
            v-else-if="!lesson"
            type="button"
            class="editor-tool"
            @click="load"
          >
            <I18nText k="clipTeaching.editor.retry" />
          </button>
        </div>
        <template v-if="lesson">
          <div
            v-if="uploading"
            class="progress"
            role="status"
          >
            <I18nText k="clipTeaching.editor.uploading" />
            <progress
              :value="progress"
              max="100"
            />
            <span v-if="progress != null">{{ progress }}%</span>
          </div>
          <div class="title">
            <input
              v-model="title"
              class="course-input"
              :aria-label="t('clipTeaching.editor.lessonTitle')"
              :placeholder="t('clipTeaching.editor.lessonTitle')"
              maxlength="200"
              :disabled="busy"
              @blur="editor.finishGroup"
            />
            <input
              ref="videoInput"
              type="file"
              hidden
              accept="video/mp4,video/webm,video/quicktime,.mp4,.webm,.mov"
              @change="chooseVideo"
            />
            <button
              v-if="lesson.has_video"
              type="button"
              class="editor-tool"
              :disabled="busy || conflict || dirty"
              :title="dirty ? t('clipTeaching.editor.saveFirst') : undefined"
              @click="videoInput?.click()"
            >
              <Upload :size="16" /><I18nText k="clipTeaching.replaceVideo" />
            </button>
            <button
              type="button"
              class="editor-tool"
              :aria-expanded="showDeck"
              @click="showDeck = !showDeck"
            >
              <Presentation :size="16" /><I18nText
                :k="lesson.has_deck ? 'clipTeaching.slides' : 'clipTeaching.uploadDeck'"
              />
            </button>
          </div>
          <div
            v-if="!valid && dirty"
            role="alert"
          >
            <I18nText k="clipTeaching.editor.invalid" />
          </div>
          <div
            class="workspace"
            :class="{ 'with-deck': showDeck }"
          >
            <ClipEditorStudio
              v-if="lesson.has_video"
              :key="`${lesson.id}:${lesson.source_version}`"
              :editor="editor"
              :lesson-id="lesson.id"
              :source-version="lesson.source_version"
              :can-save="canSave"
              :busy="busy"
              :inert="busy"
              @save="save()"
            />
            <div
              v-else
              class="course-panel course-notice"
            >
              <button
                type="button"
                class="course-action"
                :disabled="busy || conflict || dirty"
                @click="videoInput?.click()"
              >
                <Upload :size="18" /><I18nText k="clipTeaching.uploadVideo" />
              </button>
              <span v-if="dirty"><I18nText k="clipTeaching.editor.saveFirst" /></span>
            </div>
            <div
              v-show="showDeck"
              class="course-panel deck"
            >
              <ClipTeachingSlideStrip
                :lesson-id="lesson.id"
                :status="lesson.preview_status"
                :can-edit="lesson.can_manage"
                :busy="busy || conflict"
                @upload="upload('deck', $event)"
              />
            </div>
          </div>
        </template>
      </div>
    </div>
  </div>
</template>

<style src="@/components/trainingCenter/courseSpace.css"></style>
<style scoped>
.clip-editor .course-shell {
  display: flex;
  flex-direction: column;
  min-height: 100%;
  max-width: none;
  padding: 8px clamp(8px, 1cqi, 16px);
  gap: 8px;
}
header,
.title,
.progress,
[role='alert'] {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
}
h1 {
  margin: 0 auto 0 0;
  font-size: 20px;
}
header span {
  font-size: 13px;
  color: var(--muted);
}
.title .course-input {
  flex: 1 1 230px;
  font-size: 16px;
  font-weight: 600;
}
.workspace {
  flex: 1;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 14px;
}
.workspace.with-deck {
  grid-template-columns: minmax(0, 1fr) clamp(220px, 22cqi, 280px);
}
.deck {
  padding: 14px;
}
.deck :deep(.clip-slides) {
  max-height: 75vh;
}
.deck :deep(.clip-slides-upload) {
  color: var(--accent);
}
.course-notice {
  align-content: center;
  min-height: 300px;
}
[role='alert'] {
  color: #933b18;
  background: #fff2e9;
  border-radius: 12px;
  padding: 12px;
}
.clip-editor :deep(.editor-tool) {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  min-height: 34px;
  padding: 6px 9px;
  border: 1px solid var(--line);
  border-radius: 8px;
  color: #23406b;
  background: white;
  font-size: 13px;
  font-weight: 500;
}
.clip-editor :deep(.editor-tool:not(:disabled):hover) {
  background: #ebf2ff;
  color: var(--accent);
}
.clip-editor :deep(.editor-tool:disabled) {
  color: #7d8ba4;
  background: #f7f9fc;
}
@container (max-width: 850px) {
  .workspace.with-deck {
    grid-template-columns: minmax(0, 1fr);
  }
  .deck :deep(.clip-slides) {
    max-height: 380px;
  }
}
</style>
