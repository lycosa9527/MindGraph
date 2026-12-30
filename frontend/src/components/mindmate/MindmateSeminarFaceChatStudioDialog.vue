<script setup lang="ts">
/**
 * Opens a shared face-chat recording in the split minutes studio.
 */
import { computed, ref, watch } from 'vue'

import { ElDialog } from 'element-plus'

import MindmateSeminarFaceChatMinutesStudio from '@/components/mindmate/MindmateSeminarFaceChatMinutesStudio.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import { seminarSpectator } from '@/composables/mindmate/mindmateSeminarChrome'
import { readSeminarFaceChatAudio, readSeminarFaceChatText } from '@/utils/mindmateSeminarFolder'
import { faceChatTranscriptDocument } from '@/utils/seminarFaceChatDocument'
import { parseVoiceNotesMarkdown } from '@/utils/voiceNotesMarkdown'
import type { VoiceNotesTurn } from '@/utils/voiceNotesTranscript'

const props = defineProps<{
  open: boolean
  sessionId: string
  fileId: string
  topic: string
  startedAt: string
  elapsedMs: number
}>()

const emit = defineEmits<{
  close: []
}>()

const { t } = useLanguage()
const notify = useNotifications()
const loading = ref(false)
const turns = ref<VoiceNotesTurn[]>([])
const names = ref<Record<number, string>>({})
const playbackWav = ref<Blob | null>(null)
const loadedElapsed = ref(0)

const studioElapsed = computed(() => props.elapsedMs || loadedElapsed.value)

function labelForSpeakerId(speakerId: number): string {
  const named = names.value[speakerId]
  if (named && named.trim()) return named.trim()
  return t('auth.voiceNotes.speakerLabel', { n: speakerId + 1 })
}

function onRenameSpeaker(speakerId: number, name: string): void {
  const next = name.trim()
  if (!next) return
  names.value = { ...names.value, [speakerId]: next }
}

async function load(): Promise<void> {
  const sessionId = props.sessionId.trim()
  const fileId = props.fileId.trim()
  turns.value = []
  names.value = {}
  playbackWav.value = null
  loadedElapsed.value = 0
  if (!props.open || !sessionId || !fileId) return
  loading.value = true
  try {
    const markdown = await readSeminarFaceChatText(sessionId, fileId)
    const parsed = parseVoiceNotesMarkdown(
      faceChatTranscriptDocument(markdown),
      t('auth.voiceNotes.speakerLabel', { n: '{n}' })
    )
    turns.value = parsed.turns
    names.value = parsed.speakerNames
    loadedElapsed.value = parsed.elapsedMs
    if (!turns.value.length) {
      notify.warningKey('mindmate.faceChat.cardOpenFailed')
      emit('close')
      return
    }
    try {
      playbackWav.value = await readSeminarFaceChatAudio(sessionId, fileId)
    } catch {
      playbackWav.value = null
    }
  } catch {
    notify.warningKey('mindmate.faceChat.cardOpenFailed')
    emit('close')
  } finally {
    loading.value = false
  }
}

watch(
  () => [props.open, props.sessionId, props.fileId] as const,
  () => {
    void load()
  },
  { immediate: true }
)

function ignoreStudioAction(): void {
  /* Shared viewing regenerates minutes from the transcript on its own. */
}
</script>

<template>
  <ElDialog
    :model-value="open"
    width="min(1180px, 96vw)"
    align-center
    append-to-body
    class="mm-face-share-studio mm-seminar-swiss"
    :show-close="false"
    :close-on-click-modal="false"
    @close="emit('close')"
  >
    <p
      v-if="loading || !turns.length"
      class="mm-face-share-studio__wait"
    >
      <I18nText :k="loading ? 'mindmate.faceChat.cardOpening' : 'mindmate.faceChat.cardOpenFailed'" />
    </p>
    <MindmateSeminarFaceChatMinutesStudio
      v-else
      :turns="turns"
      :session-id="sessionId"
      :file-id="fileId"
      :topic="topic"
      :started-at="startedAt"
      :elapsed-ms="studioElapsed"
      :generating="false"
      :draft="null"
      :playback-wav="playbackWav"
      :label-for-speaker-id="labelForSpeakerId"
      :can-share="false"
      :can-rename="!seminarSpectator"
      @back="emit('close')"
      @close="emit('close')"
      @generate="ignoreStudioAction"
      @cancel="ignoreStudioAction"
      @rename-speaker="onRenameSpeaker"
    />
  </ElDialog>
</template>

<style>
.mm-face-share-studio.el-dialog {
  display: flex;
  flex-direction: column;
  height: min(860px, 92vh);
  border-radius: 20px;
  overflow: hidden;
  background: #f4f6fb;
  padding: 0;
}

.mm-face-share-studio .el-dialog__header {
  display: none;
}

.mm-face-share-studio .el-dialog__body {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 0;
  padding: 0;
}

.mm-face-share-studio__wait {
  margin: auto;
  color: #6b7280;
  font-size: 14px;
}
</style>
