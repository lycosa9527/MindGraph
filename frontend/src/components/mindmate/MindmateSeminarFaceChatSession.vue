<script setup lang="ts">
/**
 * In-seminar face-to-face recorder. Opens the same full modal as 录音总结,
 * writes the transcript to seminar COS while the mic is open, then
 * drafts a minutes card the room can post. Minimize parks the transcript
 * in the lower half of the app sidebar.
 */
import { onBeforeUnmount, ref, watch } from 'vue'

import { ElDialog } from 'element-plus'

import MindmateSeminarFaceChatRecorder from '@/components/mindmate/MindmateSeminarFaceChatRecorder.vue'
import MindmateSeminarSummaryPreview from '@/components/mindmate/MindmateSeminarSummaryPreview.vue'
import { useLanguage, useNotifications } from '@/composables'
import { upsertSeminarServerArtifact } from '@/composables/mindmate/mindmateSeminarChrome'
import {
  seminarFaceChatDocked,
  setSeminarFaceChatDocked,
  setSeminarFaceChatSessionOpen,
  setSeminarFaceChatStarting,
} from '@/composables/mindmate/seminarFaceChatDock'
import { draftFaceChatSummary } from '@/composables/mindmate/seminarFaceChatSummary'
import { confirmHideVoiceNotesWhileRecording } from '@/composables/voiceNotes/confirmVoiceNotesModalClose'
import { useVoiceNotesStore } from '@/stores/voiceNotes'
import {
  beginFaceChatAudioCapture,
  peekFaceChatAudioWav,
  takeFaceChatAudioWav,
} from '@/utils/faceChatAudioCapture'
import {
  type SeminarSummaryCardModel,
  seminarFaceChatShareMessage,
  seminarSummaryPlainText,
} from '@/utils/mindmateSeminarCards'
import {
  claimSeminarFaceChat,
  publishSeminarFaceChatLive,
  releaseSeminarFaceChat,
  saveSeminarFaceChat,
  saveSeminarFaceChatAudio,
} from '@/utils/mindmateSeminarFolder'
import {
  composeFaceChatDocument,
  faceChatFilename,
  faceChatRecordFilename,
} from '@/utils/seminarFaceChatDocument'
import { faceChatPromptTranscript } from '@/utils/seminarFaceChatReview'
import { readFaceChatStudioTitle } from '@/utils/seminarFaceChatStudioCache'

const props = withDefaults(
  defineProps<{
    open: boolean
    sessionId?: string
    topic?: string
    goals?: string[]
  }>(),
  {
    sessionId: '',
    topic: '',
    goals: () => [],
  }
)

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'send', content: string): void
}>()

const { t, isZh, promptLanguage } = useLanguage()
const notify = useNotifications()
const voiceNotes = useVoiceNotesStore()

const step = ref<'record' | 'preview'>('record')
const armed = ref(false)
const generating = ref(false)
const filename = ref('')
const fileId = ref('')
const freshFile = ref(false)
const startedAt = ref('')
const draft = ref<SeminarSummaryCardModel | null>(null)
const playbackWav = ref<Blob | null>(null)
const closed = ref(false)
let abort: AbortController | null = null
let sessionTicket = 0
let recorderToken = ''
let releaseTask: Promise<void> | null = null
let settleTask: Promise<void> | null = null
const LIVE_SHARE_MS = 2000
let beatTimer: number | null = null
let liveShareTimer: number | null = null
let lastSharedText = ''

function speakerNames(): string[] {
  const seen = new Set<string>()
  const names: string[] = []
  for (const turn of voiceNotes.turns) {
    if (!turn.text.trim()) continue
    const label = voiceNotes
      .labelForSpeakerId(turn.speakerId)
      .replace(/[：:]\s*$/, '')
      .trim()
    if (!label || seen.has(label)) continue
    seen.add(label)
    names.push(label)
  }
  return names
}

function stopBeat(): void {
  if (beatTimer === null) return
  window.clearInterval(beatTimer)
  beatTimer = null
}

function stopLiveShare(): void {
  if (liveShareTimer === null) return
  window.clearTimeout(liveShareTimer)
  liveShareTimer = null
}

function scheduleLiveShare(text: string): void {
  stopLiveShare()
  liveShareTimer = window.setTimeout(() => {
    liveShareTimer = null
    void pushLiveShare(text)
  }, LIVE_SHARE_MS)
}

async function pushLiveShare(text: string): Promise<void> {
  const sessionId = props.sessionId
  const token = recorderToken
  const trimmed = text.trim()
  if (!sessionId || !token || !trimmed || trimmed === lastSharedText) return
  lastSharedText = trimmed
  try {
    await publishSeminarFaceChatLive(sessionId, { content: trimmed, token })
  } catch {
    lastSharedText = ''
  }
}

function startBeat(): void {
  stopBeat()
  beatTimer = window.setInterval(() => {
    const sessionId = props.sessionId
    if (!sessionId || !recorderToken) return
    void claimSeminarFaceChat(sessionId, recorderToken, true).catch(() => {
      /* the next beat retries */
    })
  }, 25_000)
}

async function dropHold(): Promise<void> {
  stopBeat()
  const token = recorderToken
  const sessionId = props.sessionId
  recorderToken = ''
  if (!token || !sessionId) return
  try {
    await releaseSeminarFaceChat(sessionId, token)
  } catch {
    /* the lock expires on its own */
  }
}

async function sink(markdown: string): Promise<void> {
  const sessionId = props.sessionId
  if (!sessionId) {
    throw new Error(t('mindmate.faceChat.saveFailed'))
  }
  try {
    const saved = await saveSeminarFaceChat(sessionId, {
      content: markdown,
      filename: filename.value,
      fileId: fileId.value,
      token: recorderToken,
      fresh: freshFile.value && !fileId.value,
    })
    freshFile.value = false
    fileId.value = saved.id
    upsertSeminarServerArtifact(saved)
  } catch {
    throw new Error(t('mindmate.faceChat.saveFailed'))
  }
}

function recordTitle(fileIdValue: string, fallback: string): string {
  return (
    readFaceChatStudioTitle({ sessionId: props.sessionId, fileId: fileIdValue })?.title || fallback
  )
}

async function persistSummary(model: SeminarSummaryCardModel): Promise<boolean> {
  const sessionId = props.sessionId
  if (!sessionId || !voiceNotes.transcriptText.trim()) return false
  const title = recordTitle(fileId.value, model.topic.trim() || props.topic)
  if (title) {
    model.topic = title
    filename.value = faceChatRecordFilename(title)
  }
  model.fileId = fileId.value
  model.startedAt = model.startedAt || startedAt.value
  model.elapsedMs = voiceNotes.elapsedMs
  const content = composeFaceChatDocument({
    transcript: voiceNotes.transcriptMarkdown,
    summary: seminarSummaryPlainText(model),
    summaryHeading: t('mindmate.faceChat.summaryTitle'),
    notesHeading: t('mindmate.faceChat.notesTitle'),
  })
  if (!content.trim()) return false
  try {
    const saved = await saveSeminarFaceChat(sessionId, {
      content,
      filename: filename.value,
      fileId: fileId.value,
      token: recorderToken,
    })
    fileId.value = saved.id
    model.fileId = saved.id
    upsertSeminarServerArtifact(saved)
    return true
  } catch {
    notify.warningKey('mindmate.faceChat.saveFailed')
    return false
  }
}

async function begin(): Promise<void> {
  armed.value = false
  if (settleTask) await settleTask
  if (!props.open || closed.value) return
  const mine = ++sessionTicket
  const sessionId = props.sessionId
  if (!sessionId) {
    notify.warningKey('mindmate.collabNotConnected')
    emit('close')
    return
  }
  if (voiceNotes.hasActiveCapture) {
    notify.warningKey('auth.voiceNotes.sessionBusy')
    emit('close')
    return
  }
  if (voiceNotes.enabled) {
    await voiceNotes.exit()
  }
  if (mine !== sessionTicket) {
    await dropHold()
    return
  }
  setSeminarFaceChatDocked(false)
  step.value = 'record'
  draft.value = null
  playbackWav.value = null
  fileId.value = ''
  freshFile.value = false
  startedAt.value = new Date().toISOString()
  filename.value = faceChatFilename(new Date(), t('mindmate.faceChat.notesTitle'))
  voiceNotes.setTranscriptSink(sink)
  await voiceNotes.enableAndOpen()
  const stillMine = mine === sessionTicket && !closed.value
  if (!stillMine || !voiceNotes.enabled) {
    voiceNotes.setTranscriptSink(null)
    await dropHold()
    if (stillMine) emit('close')
    return
  }
  armed.value = true
}

async function beginRecording(): Promise<void> {
  if (!armed.value || closed.value) return
  setSeminarFaceChatStarting(true)
  try {
    if (releaseTask) await releaseTask
    if (!armed.value || closed.value) return
    const sessionId = props.sessionId
    if (!sessionId) {
      notify.warningKey('mindmate.collabNotConnected')
      return
    }
    if (!recorderToken) {
      const token = crypto.randomUUID()
      try {
        await claimSeminarFaceChat(sessionId, token)
      } catch (error) {
        const busy = error instanceof Error && error.message.includes('face_chat_busy')
        notify.warningKey(busy ? 'mindmate.faceChat.busy' : 'mindmate.faceChat.saveFailed')
        return
      }
      if (closed.value) {
        try {
          await releaseSeminarFaceChat(sessionId, token)
        } catch {
          /* the lock expires on its own */
        }
        return
      }
      recorderToken = token
      startBeat()
    }
    beginFaceChatAudioCapture()
    await voiceNotes.startRecording()
    setSeminarFaceChatStarting(false)
    if (closed.value || !captureLive()) {
      await endHold()
      return
    }
    prepareNextTake()
  } finally {
    if (!captureLive()) setSeminarFaceChatStarting(false)
  }
}

function captureLive(): boolean {
  return voiceNotes.recording || voiceNotes.paused || voiceNotes.stopping || voiceNotes.connecting
}

function holdBusy(): boolean {
  return captureLive() || voiceNotes.ingesting
}

async function storeRecording(wav: Blob | null, parentId: string, token: string): Promise<void> {
  const sessionId = props.sessionId
  if (!wav || !parentId || !token || !sessionId) return
  try {
    await saveSeminarFaceChatAudio(sessionId, { fileId: parentId, token, wav })
  } catch {
    notify.warningKey('mindmate.faceChat.saveFailed')
  }
}

function endHold(): Promise<void> {
  if (releaseTask) return releaseTask
  const wav = takeFaceChatAudioWav()
  const parentId = fileId.value
  const token = recorderToken
  const task = (async () => {
    try {
      await storeRecording(wav, parentId, token)
    } finally {
      await dropHold()
    }
  })()
  releaseTask = task
  void task.finally(() => {
    if (releaseTask === task) releaseTask = null
  })
  return task
}

async function generateSummary(): Promise<void> {
  if (generating.value) return
  if (!voiceNotes.transcriptText.trim()) {
    notify.warningKey('mindmate.faceChat.empty')
    return
  }
  if (!props.sessionId.trim()) {
    notify.warningKey('mindmate.summary.failed')
    return
  }
  generating.value = true
  abort?.abort()
  abort = new AbortController()
  try {
    if (voiceNotes.hasActiveCapture) {
      await voiceNotes.stopRecording('user')
    }
    await voiceNotes.flushTranscriptIfEdited()
    const transcript = faceChatPromptTranscript(voiceNotes.turns, (speakerId) =>
      voiceNotes.labelForSpeakerId(speakerId)
    ).trim()
    if (!transcript) {
      notify.warningKey('mindmate.faceChat.empty')
      return
    }
    const model = await draftFaceChatSummary({
      sessionId: props.sessionId,
      transcript,
      topic: props.topic,
      goals: props.goals,
      speakers: speakerNames(),
      scope: t('mindmate.faceChat.scope'),
      author: t('mindmate.summary.author'),
      zh: isZh.value,
      language: promptLanguage.value,
      startedAt: startedAt.value,
      signal: abort.signal,
    })
    if (!model) {
      notify.warningKey('mindmate.summary.failed')
      return
    }
    const saved = await persistSummary(model)
    if (!saved) return
    draft.value = model
    setSeminarFaceChatDocked(false)
  } catch (error) {
    if (error instanceof Error && error.name === 'AbortError') return
    notify.warningKey('mindmate.summary.failed')
  } finally {
    generating.value = false
  }
}

function minimize(): void {
  setSeminarFaceChatDocked(true)
}

function cancelGenerate(): void {
  abort?.abort()
  generating.value = false
}

watch(
  () => voiceNotes.stopping,
  (stopping, wasStopping) => {
    if (!wasStopping || stopping) return
    playbackWav.value = peekFaceChatAudioWav()
    if (voiceNotes.transcriptText.trim()) void generateSummary()
  }
)

function prepareNextTake(): void {
  if (!fileId.value) return
  fileId.value = ''
  freshFile.value = true
  filename.value = faceChatFilename(new Date(), t('mindmate.faceChat.notesTitle'))
}

async function shutdown(): Promise<void> {
  if (settleTask) {
    closed.value = true
    armed.value = false
    await settleTask
    return
  }
  if (closed.value) return
  closed.value = true
  armed.value = false
  stopLiveShare()
  lastSharedText = ''
  setSeminarFaceChatDocked(false)
  setSeminarFaceChatSessionOpen(false)
  setSeminarFaceChatStarting(false)
  sessionTicket += 1
  abort?.abort()
  const task = (async () => {
    try {
      if (voiceNotes.enabled) {
        if (step.value === 'record' && !voiceNotes.hasActiveCapture) {
          await voiceNotes.flushTranscriptIfEdited()
        }
        await voiceNotes.exit()
      }
    } finally {
      await endHold()
    }
  })()
  settleTask = task
  void task.finally(() => {
    if (settleTask === task) settleTask = null
  })
  await task
}

async function persistTranscript(): Promise<boolean> {
  const sessionId = props.sessionId
  if (!sessionId) return false
  const content = voiceNotes.transcriptMarkdown.trim()
  if (!voiceNotes.transcriptText.trim()) return false
  try {
    const saved = await saveSeminarFaceChat(sessionId, {
      content,
      filename: filename.value,
      fileId: fileId.value,
      token: recorderToken,
    })
    fileId.value = saved.id
    upsertSeminarServerArtifact(saved)
    return true
  } catch {
    notify.warningKey('mindmate.faceChat.saveFailed')
    return false
  }
}

async function shareMinutes(sharedFileId: string): Promise<void> {
  const historyId = sharedFileId.trim()
  const currentId = fileId.value.trim()
  const sharingHistory = Boolean(historyId && historyId !== currentId)
  if (!sharingHistory) {
    if (draft.value) {
      const saved = await persistSummary(draft.value)
      if (!saved) return
    } else if (!currentId) {
      const saved = await persistTranscript()
      if (!saved) return
    }
  }
  const fileIdToShare = sharingHistory ? historyId : fileId.value.trim() || historyId
  if (!fileIdToShare) {
    notify.warningKey('mindmate.faceChat.shareFailed')
    return
  }
  const model = sharingHistory ? null : draft.value
  const speakers = (
    model?.speakers.length ? model.speakers : speakerNames().map((name) => ({ name, role: '' }))
  ).filter((row) => row.name.trim())
  emit(
    'send',
    seminarFaceChatShareMessage({
      fileId: fileIdToShare,
      topic: recordTitle(
        fileIdToShare,
        (model?.topic || props.topic || t('mindmate.faceChat.notesTitle')).trim()
      ),
      scope: t('mindmate.faceChat.scope'),
      body: (model?.body || '').trim(),
      timeRange: (model?.timeRange || '').trim(),
      speakers,
      startedAt: startedAt.value,
      elapsedMs: voiceNotes.elapsedMs,
      author: t('mindmate.summary.author'),
    })
  )
  notify.successKey('mindmate.faceChat.shareSent')
}

async function finish(send: boolean): Promise<void> {
  const model = draft.value
  if (model) {
    const saved = await persistSummary(model)
    if (!saved) return
    if (send) {
      await shareMinutes(fileId.value)
    }
  }
  await shutdown()
  emit('close')
}

function onBeforeClose(done: () => void): void {
  void (async () => {
    if (closed.value) {
      done()
      return
    }
    if (voiceNotes.hasActiveCapture) {
      const ok = await confirmHideVoiceNotesWhileRecording((key) => t(key))
      if (!ok) return
    }
    if (draft.value) {
      const saved = await persistSummary(draft.value)
      if (!saved) return
    }
    await shutdown()
    done()
    emit('close')
  })()
}

function onEdit(model: SeminarSummaryCardModel): void {
  draft.value = model
}

watch(holdBusy, (busy, wasBusy) => {
  if (!wasBusy || busy || !recorderToken) return
  void endHold()
})

watch(
  () => voiceNotes.transcriptText,
  (text) => {
    if (!recorderToken || closed.value) return
    scheduleLiveShare(text)
  }
)

watch(
  () => props.open,
  (isOpen, wasOpen) => {
    if (isOpen && !wasOpen) {
      closed.value = false
      setSeminarFaceChatSessionOpen(true)
      void begin()
    } else if (!isOpen && wasOpen) {
      setSeminarFaceChatSessionOpen(false)
      setSeminarFaceChatStarting(false)
      void shutdown()
    }
  }
)

onBeforeUnmount(() => {
  setSeminarFaceChatSessionOpen(false)
  setSeminarFaceChatStarting(false)
  void shutdown()
})
</script>

<template>
  <MindmateSeminarFaceChatRecorder
    v-if="open && step === 'record'"
    :visible="!seminarFaceChatDocked"
    :session-id="sessionId"
    :topic="topic ?? ''"
    :started-at="startedAt"
    :ready="armed"
    :generating="generating"
    :persisting="voiceNotes.ingesting"
    :draft="draft"
    :playback-wav="playbackWav"
    :file-id="fileId"
    @minimize="minimize"
    @start="beginRecording"
    @request-close="onBeforeClose"
    @generate="generateSummary"
    @cancel-generate="cancelGenerate"
    @send-minutes="finish(true)"
    @share-minutes="shareMinutes"
  />
  <ElDialog
    :model-value="open && step === 'preview'"
    width="min(480px, 96vw)"
    align-center
    append-to-body
    class="mm-face-session-dialog mm-seminar-swiss is-preview"
    :before-close="onBeforeClose"
    :close-on-click-modal="false"
  >
    <template #header>
      <h2 class="mm-face-session__title">
        <I18nText k="mindmate.faceChat.title" />
      </h2>
    </template>
    <MindmateSeminarSummaryPreview
      v-if="draft"
      :model="draft"
      @update="onEdit"
    />
    <template
      v-if="step === 'preview'"
      #footer
    >
      <div class="mm-face-session__foot">
        <button
          type="button"
          class="mm-face-session__outline"
          @click="finish(false)"
        >
          <I18nText k="mindmate.summary.keep" />
        </button>
        <button
          type="button"
          class="mm-face-session__primary"
          @click="finish(true)"
        >
          <I18nText k="mindmate.summary.send" />
        </button>
      </div>
    </template>
  </ElDialog>
</template>

<style>
.mm-face-session-dialog.el-dialog {
  display: flex;
  flex-direction: column;
  height: min(760px, 92vh);
  border-radius: 12px;
  overflow: hidden;
  padding: 0;
}

.mm-face-session-dialog.is-preview.el-dialog {
  height: auto;
  max-height: 92vh;
}

.mm-face-session-dialog .el-dialog__header {
  margin: 0;
  padding: 16px 20px 8px;
}

.mm-face-session-dialog .el-dialog__body {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 0;
  padding: 0;
  overflow: hidden;
}

.mm-face-session-dialog.is-preview .el-dialog__body {
  overflow: auto;
  padding: 4px 16px 8px;
  background: #fafaf9;
}

.mm-face-session-dialog .el-dialog__footer {
  padding: 8px 16px 16px;
}

.mm-face-session__title {
  margin: 0;
  font-size: 18px;
  font-weight: 650;
  color: #1c1917;
}

.mm-face-session__foot {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}

.mm-face-session__outline,
.mm-face-session__primary {
  min-height: 36px;
  padding: 8px 16px;
  border-radius: 9999px;
  font-size: 14px;
  cursor: pointer;
}

.mm-face-session__outline {
  border: 1px solid #d6d3d1;
  background: #fff;
  color: #1c1917;
}

.mm-face-session__primary {
  border: 1px solid #6d5efc;
  background: #6d5efc;
  color: #fafaf9;
}
</style>
