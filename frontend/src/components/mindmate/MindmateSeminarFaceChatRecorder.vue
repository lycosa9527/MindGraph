<script setup lang="ts">
/**
 * Full face-chat modal, same chrome as 录音总结.
 * Minimize hides this dialog; capture keeps running in the sidebar.
 */
import { computed, ref, watch } from 'vue'

import { storeToRefs } from 'pinia'

import { ElButton } from 'element-plus'

import { ArrowLeft, Copy, Mic, Minus, Pause, Square, X } from '@lucide/vue'

import AiBusyGenerateButton from '@/components/canvas/AiBusyGenerateButton.vue'
import AiGenerateGlassHero from '@/components/canvas/AiGenerateGlassHero.vue'
import '@/components/canvas/aiGenerateGlass.css'
import I18nText from '@/components/common/I18nText.vue'
import MindmateSeminarFaceChatHistoryMenu from '@/components/mindmate/MindmateSeminarFaceChatHistoryMenu.vue'
import MindmateSeminarFaceChatLiveCard from '@/components/mindmate/MindmateSeminarFaceChatLiveCard.vue'
import MindmateSeminarFaceChatMinutesStudio from '@/components/mindmate/MindmateSeminarFaceChatMinutesStudio.vue'
import MindmateSeminarFaceChatReady from '@/components/mindmate/MindmateSeminarFaceChatReady.vue'
import VoiceNotesSpeakerEditor from '@/components/voiceNotes/VoiceNotesSpeakerEditor.vue'
import VoiceNotesTranscriptPane from '@/components/voiceNotes/VoiceNotesTranscriptPane.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import { seminarFaceChatStarting } from '@/composables/mindmate/seminarFaceChatDock'
import { useVoiceNotesSessionChrome } from '@/composables/voiceNotes/useVoiceNotesSessionChrome'
import type { LocaleCode } from '@/i18n/locales'
import { intlLocaleForUiCode } from '@/i18n/locales'
import { useVoiceNotesStore } from '@/stores/voiceNotes'
import '@/styles/swissGlassControls.css'
import { beijingCalendarDaysBetween, formatInBeijing, parseApiInstant } from '@/utils/beijingClock'
import { resolveFaceChatRecorderView } from '@/utils/faceChatRecorderView'
import type { SeminarSummaryCardModel } from '@/utils/mindmateSeminarCards'
import {
  type SeminarFaceChatSessionItem,
  listSeminarFaceChatSessions,
  readSeminarFaceChatAudio,
  readSeminarFaceChatText,
} from '@/utils/mindmateSeminarFolder'
import { faceChatTranscriptDocument } from '@/utils/seminarFaceChatDocument'
import { parseVoiceNotesMarkdown } from '@/utils/voiceNotesMarkdown'
import type { VoiceNotesTurn } from '@/utils/voiceNotesTranscript'

const props = defineProps<{
  visible: boolean
  sessionId: string
  topic: string
  startedAt: string
  ready: boolean
  generating: boolean
  persisting: boolean
  draft: SeminarSummaryCardModel | null
  playbackWav: Blob | null
  fileId: string
}>()

const emit = defineEmits<{
  minimize: []
  start: []
  requestClose: [done: (cancel?: boolean) => void]
  generate: []
  cancelGenerate: []
  sendMinutes: []
  shareMinutes: [fileId: string]
}>()

const { t, currentLanguage } = useLanguage()
const notify = useNotifications()
const voiceNotes = useVoiceNotesStore()
const { elapsedMs } = storeToRefs(voiceNotes)
const { statusLabel, saveKind, statusClickable, onStatusClick, actions } =
  useVoiceNotesSessionChrome({
    generating: computed(() => props.generating),
    persisting: computed(() => props.persisting),
  })

const elapsedLabel = computed(() => {
  const totalSec = Math.floor(elapsedMs.value / 1000)
  const mm = String(Math.floor(totalSec / 60)).padStart(2, '0')
  const ss = String(totalSec % 60).padStart(2, '0')
  return `${mm}:${ss}`
})

const generateLabel = computed(() =>
  props.generating ? t('canvas.toolbar.aiGenerating') : t('mindmate.faceChat.generate')
)
const reviewTurns = ref<VoiceNotesTurn[] | null>(null)
const reviewNames = ref<Record<number, string>>({})
const historyLoading = ref(false)
const historyItems = ref<SeminarFaceChatSessionItem[]>([])
const historyFileId = ref('')
const historyWav = ref<Blob | null>(null)
const historyStartedAt = ref('')
const historyElapsedMs = ref(0)
const reviewSource = ref<'stop' | 'history' | null>(null)
const recorderView = computed(() =>
  resolveFaceChatRecorderView({
    reviewOpen: reviewTurns.value !== null,
    recording: voiceNotes.recording,
    paused: voiceNotes.paused,
    stopping: voiceNotes.stopping,
    connecting: voiceNotes.connecting,
    starting: seminarFaceChatStarting.value,
    hasTranscript: voiceNotes.transcriptText.trim().length > 0,
  })
)
const showReady = computed(() => recorderView.value === 'ready')
const showLive = computed(() => recorderView.value === 'live')
const showReview = computed(() => recorderView.value === 'review')

watch(showReview, (open) => {
  if (!open || reviewTurns.value) return
  const turns = voiceNotes.turns.filter((turn) => turn.text.trim() && !turn.live)
  if (!turns.length) return
  reviewTurns.value = turns.map((turn) => ({ ...turn }))
  reviewNames.value = { ...voiceNotes.speakerNames }
  reviewSource.value = reviewSource.value ?? 'stop'
})

watch(
  () => voiceNotes.stopping,
  (stopping, wasStopping) => {
    if (!wasStopping || stopping) return
    const turns = voiceNotes.turns.filter((turn) => turn.text.trim() && !turn.live)
    if (!turns.length) return
    reviewTurns.value = turns.map((turn) => ({ ...turn }))
    reviewNames.value = { ...voiceNotes.speakerNames }
    reviewSource.value = 'stop'
    historyFileId.value = ''
    historyStartedAt.value = ''
    historyElapsedMs.value = 0
  }
)

function labelForReview(speakerId: number): string {
  const named = reviewNames.value[speakerId]
  if (named && named.trim()) return named.trim()
  return voiceNotes.labelForSpeakerId(speakerId)
}

function onStudioRenameSpeaker(speakerId: number, name: string): void {
  const next = name.trim()
  if (!next) return
  reviewNames.value = { ...reviewNames.value, [speakerId]: next }
  if (reviewSource.value === 'stop') voiceNotes.renameSpeaker(speakerId, next)
}

function onStart(): void {
  if (!props.ready) return
  reviewTurns.value = null
  reviewNames.value = {}
  reviewSource.value = null
  emit('start')
}

watch(
  () => voiceNotes.sessionReady,
  (ready, wasReady) => {
    if (!ready || wasReady) return
    reviewTurns.value = null
    reviewNames.value = {}
    reviewSource.value = null
    historyFileId.value = ''
    historyWav.value = null
    historyStartedAt.value = ''
    historyElapsedMs.value = 0
  }
)

watch(
  () => voiceNotes.recording || voiceNotes.paused || voiceNotes.connecting || voiceNotes.stopping,
  (capturing) => {
    if (!capturing) return
    reviewTurns.value = null
    reviewSource.value = null
  }
)

function onBeforeClose(done: (cancel?: boolean) => void): void {
  emit('requestClose', done)
}

function onPause(): void {
  voiceNotes.pauseRecording()
}

function onResume(): void {
  voiceNotes.resumeRecording()
}

function onStop(): void {
  void voiceNotes.stopRecording('user')
}

function goBack(): void {
  if (reviewSource.value !== 'history') return
  reviewTurns.value = null
  reviewNames.value = {}
  reviewSource.value = null
  historyFileId.value = ''
  historyWav.value = null
  historyStartedAt.value = ''
  historyElapsedMs.value = 0
}

function onStudioBack(): void {
  if (reviewSource.value === 'history') {
    goBack()
    return
  }
  onBeforeClose(() => {})
}

function historyDate(iso: string): string {
  const date = parseApiInstant(iso)
  if (!date) return ''
  const diffDays = beijingCalendarDaysBetween(date, new Date())
  if (diffDays === 0) return t('common.date.today')
  if (diffDays === 1) return t('common.date.yesterday')
  if (diffDays < 7) return t('common.date.daysAgo', { n: diffDays })
  return formatInBeijing(date, intlLocaleForUiCode(currentLanguage.value as LocaleCode), {
    month: 'short',
    day: 'numeric',
  })
}

async function onHistoryVisible(open: boolean): Promise<void> {
  if (!open || !props.sessionId) return
  historyLoading.value = true
  try {
    historyItems.value = await listSeminarFaceChatSessions(props.sessionId)
  } catch {
    historyItems.value = []
    notify.warningKey('mindmate.faceChat.historyFailed')
  } finally {
    historyLoading.value = false
  }
}

async function openHistoryItem(item: SeminarFaceChatSessionItem): Promise<void> {
  if (!props.sessionId) return
  try {
    const markdown = await readSeminarFaceChatText(props.sessionId, item.id)
    const parsed = parseVoiceNotesMarkdown(
      faceChatTranscriptDocument(markdown),
      t('auth.voiceNotes.speakerLabel', { n: '{n}' })
    )
    reviewTurns.value = parsed.turns
    reviewNames.value = Object.fromEntries(
      Object.entries(parsed.speakerNames).map(([id, name]) => [Number(id), name])
    )
    reviewSource.value = 'history'
    historyFileId.value = item.id
    historyStartedAt.value = item.createdAt
    historyElapsedMs.value = parsed.elapsedMs
    try {
      historyWav.value = await readSeminarFaceChatAudio(props.sessionId, item.id)
    } catch {
      historyWav.value = null
    }
  } catch {
    notify.warningKey('mindmate.faceChat.historyFailed')
  }
}

function historyLabel(item: SeminarFaceChatSessionItem): string {
  return item.filename.replace(/\.md$/i, '')
}

function historyItemDate(item: SeminarFaceChatSessionItem): string {
  return historyDate(item.createdAt)
}

async function onCopy(): Promise<void> {
  const reviewed = reviewTurns.value
  const text = reviewed
    ? reviewed
        .filter((turn) => turn.text.trim())
        .map((turn) => {
          const speaker = labelForReview(turn.speakerId)
          return speaker ? `${speaker}${turn.text.trim()}` : turn.text.trim()
        })
        .join('\n')
    : voiceNotes.transcriptText.trim()
  if (!text) return
  try {
    await navigator.clipboard.writeText(text)
    notify.successKey('auth.voiceNotes.copied')
  } catch {
    notify.warningKey('auth.voiceNotes.genericError')
  }
}
</script>

<template>
  <el-dialog
    :model-value="visible"
    :width="showLive ? 'min(760px, 94vw)' : showReview ? 'min(1180px, 96vw)' : 'min(640px, 94vw)'"
    top="8vh"
    append-to-body
    :close-on-click-modal="false"
    :trap-focus="false"
    :show-close="false"
    :class="[
      'mm-face-recorder-dialog',
      'ai-gen-shell',
      'ai-gen-shell--voice',
      { 'is-ready': showReady, 'is-live': showLive, 'is-review': showReview },
    ]"
    :before-close="onBeforeClose"
  >
    <template #header>
      <div
        v-if="showReady"
        class="mm-face-ready-bar"
      >
        <MindmateSeminarFaceChatHistoryMenu
          ready
          :loading="historyLoading"
          :items="historyItems"
          :active-id="historyFileId"
          :label-for="historyLabel"
          :date-for="historyItemDate"
          @visible="onHistoryVisible"
          @open="openHistoryItem"
        />
        <div class="mm-face-ready-bar__actions">
          <button
            type="button"
            class="mm-face-ready-bar__btn"
            :aria-label="t('mindmate.faceChat.minimize')"
            :title="t('mindmate.faceChat.minimize')"
            @click="emit('minimize')"
          >
            <Minus
              :size="16"
              :stroke-width="2"
            />
          </button>
          <button
            type="button"
            class="mm-face-ready-bar__btn"
            :aria-label="t('common.close')"
            :title="t('common.close')"
            @click="onBeforeClose(() => {})"
          >
            <X
              :size="16"
              :stroke-width="2"
            />
          </button>
        </div>
      </div>
      <div
        v-else-if="showLive || showReview"
        class="mm-face-live-header-spacer"
      />
      <AiGenerateGlassHero
        v-else
        show-minimize
        :icon="Mic"
        :minimize-label="t('mindmate.faceChat.minimize')"
        ribbon-key="mindmate.composer.voice"
        title-key="mindmate.faceChat.title"
        line1-key="mindmate.faceChat.subtitle"
        line2-key="mindmate.faceChat.scenes"
        @minimize="emit('minimize')"
        @close="onBeforeClose(() => {})"
      >
        <template #leading>
          <MindmateSeminarFaceChatHistoryMenu
            :loading="historyLoading"
            :items="historyItems"
            :active-id="historyFileId"
            :label-for="historyLabel"
            :date-for="historyItemDate"
            @visible="onHistoryVisible"
            @open="openHistoryItem"
          />
        </template>
      </AiGenerateGlassHero>
      <div
        v-if="!showReady && !showLive"
        class="vn-swiss__note vn-swiss__note--glass"
      >
        <span
          class="vn-swiss__status"
          :class="{
            'vn-swiss__status--dirty': saveKind === 'unsaved',
            'vn-swiss__status--saving': saveKind === 'saving',
            'vn-swiss__status--click': statusClickable,
          }"
          @click="onStatusClick"
          >{{ statusLabel }}</span
        >
        <span class="vn-swiss__elapsed">{{ elapsedLabel }}</span>
      </div>
    </template>

    <MindmateSeminarFaceChatReady
      v-if="showReady"
      :start-disabled="!ready"
      @start="onStart"
    />
    <MindmateSeminarFaceChatMinutesStudio
      v-else-if="showReview && reviewTurns"
      :turns="reviewTurns"
      :session-id="sessionId"
      :file-id="historyFileId || fileId"
      :topic="topic"
      :started-at="reviewSource === 'history' ? historyStartedAt : startedAt"
      :elapsed-ms="reviewSource === 'history' ? historyElapsedMs : elapsedMs"
      :generating="generating"
      :draft="draft"
      :playback-wav="reviewSource === 'history' ? historyWav : playbackWav"
      :label-for-speaker-id="labelForReview"
      @back="onStudioBack"
      @generate="emit('generate')"
      @cancel="emit('cancelGenerate')"
      @send="emit('sendMinutes')"
      @share="emit('shareMinutes', historyFileId || fileId)"
      @close="onBeforeClose(() => {})"
      @rename-speaker="onStudioRenameSpeaker"
    />
    <MindmateSeminarFaceChatLiveCard
      v-else-if="showLive"
      :history-loading="historyLoading"
      :history-items="historyItems"
      :history-file-id="historyFileId"
      :history-label="historyLabel"
      :history-date="historyItemDate"
      @minimize="emit('minimize')"
      @close="onBeforeClose(() => {})"
      @history-visible="onHistoryVisible"
      @history-open="openHistoryItem"
    />
    <div
      v-else
      class="vn-swiss__stack"
    >
      <div class="vn-swiss__kicker">
        <span class="vn-swiss__kicker-label"><I18nText k="auth.voiceNotes.viewTranscript" /></span>
        <span class="vn-swiss__kicker-actions">
          <VoiceNotesSpeakerEditor
            v-if="!reviewTurns"
            variant="pill"
          />
          <ElButton
            v-if="reviewSource === 'history'"
            text
            circle
            size="small"
            class="vn-face-back"
            :aria-label="t('mindmate.faceChat.backLive')"
            :title="t('mindmate.faceChat.backLive')"
            @click="goBack"
          >
            <ArrowLeft
              :size="16"
              :stroke-width="2"
            />
          </ElButton>
        </span>
      </div>
      <div
        class="vn-swiss__body"
        :class="{ 'is-plain': reviewTurns }"
      >
        <VoiceNotesTranscriptPane />
      </div>
    </div>

    <template
      v-if="!showReady && !showLive && !showReview"
      #footer
    >
      <div class="vn-swiss__footer">
        <div class="vn-swiss__footer-left">
          <button
            v-if="actions.canStart"
            type="button"
            class="vn-pill vn-pill--solid"
            :disabled="!ready"
            @click="onStart"
          >
            <Mic
              class="vn-pill__icon"
              :size="14"
              :stroke-width="2"
            />
            <I18nText k="auth.voiceNotes.start" />
          </button>
          <button
            v-if="actions.canPause"
            type="button"
            class="vn-pill vn-pill--ghost"
            @click="onPause"
          >
            <Pause
              class="vn-pill__icon"
              :size="14"
              :stroke-width="2"
            />
            <I18nText k="auth.voiceNotes.pause" />
          </button>
          <button
            v-if="actions.canResume"
            type="button"
            class="vn-pill vn-pill--solid"
            @click="onResume"
          >
            <Mic
              class="vn-pill__icon"
              :size="14"
              :stroke-width="2"
            />
            <I18nText k="auth.voiceNotes.resume" />
          </button>
          <button
            v-if="actions.canStop"
            type="button"
            class="vn-pill vn-pill--danger"
            @click="onStop"
          >
            <Square
              class="vn-pill__icon"
              :size="12"
              :stroke-width="2.5"
            />
            <I18nText k="auth.voiceNotes.stop" />
          </button>
          <button
            type="button"
            class="vn-pill vn-pill--ghost"
            :disabled="!actions.canCopy && !reviewTurns"
            @click="onCopy"
          >
            <Copy
              class="vn-pill__icon"
              :size="14"
              :stroke-width="2"
            />
            <I18nText k="auth.voiceNotes.copy" />
          </button>
        </div>
        <AiBusyGenerateButton
          :busy="generating"
          :disabled="!actions.canGenerate"
          :label="generateLabel"
          :block="false"
          @click="emit('generate')"
        />
      </div>
    </template>
  </el-dialog>
</template>

<style>
.mm-face-recorder-dialog.el-dialog {
  --vn-ink: #1c1917;
  --vn-muted: #78716c;
  --vn-border: #e7e5e4;
  --vn-surface: #ffffff;
  --vn-inset: #fafaf9;
  --vn-hover: #f5f5f4;
  --vn-danger: #b91c1c;
  display: flex;
  flex-direction: column;
  max-height: min(860px, 92vh);
  margin-bottom: 0;
}

.mm-face-recorder-dialog .el-dialog__header {
  margin: 0;
  padding: 0;
}

.mm-face-recorder-dialog .el-dialog__body {
  padding: 0.25rem 1.25rem 1rem;
  overflow: hidden;
}

.mm-face-recorder-dialog.is-ready.el-dialog {
  border-radius: 20px;
  overflow: hidden;
  background: #fff;
}

.mm-face-recorder-dialog.is-ready .el-dialog__body {
  padding: 0;
}

.mm-face-recorder-dialog.is-ready .el-dialog__footer {
  display: none;
}

.mm-face-recorder-dialog.is-live.el-dialog {
  height: min(760px, 88vh);
  border-radius: 20px;
  overflow: hidden;
  background: #f5f7fb;
}

.mm-face-recorder-dialog.is-live .el-dialog__header,
.mm-face-recorder-dialog.is-live .el-dialog__body {
  padding: 0;
}

.mm-face-recorder-dialog.is-live .el-dialog__body {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 0;
}

.mm-face-recorder-dialog.is-live .el-dialog__footer {
  display: none;
}

.mm-face-recorder-dialog.is-review.el-dialog {
  height: min(860px, 92vh);
  border-radius: 20px;
  overflow: hidden;
  background: #f4f6fb;
}

.mm-face-recorder-dialog.is-review .el-dialog__header,
.mm-face-recorder-dialog.is-review .el-dialog__body {
  padding: 0;
}

.mm-face-recorder-dialog.is-review .el-dialog__body {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 0;
}

.mm-face-recorder-dialog.is-review .el-dialog__footer {
  display: none;
}

.mm-face-live-header-spacer {
  display: none;
}

.mm-face-recorder-dialog .el-dialog__footer {
  padding: 0.75rem 1.25rem 1.15rem;
  border-top: 1px solid var(--vn-border);
}

.mindmate-history-dropdown-popper.el-popper {
  z-index: 9999 !important;
  width: max-content;
  max-width: min(24rem, calc(100dvw - 1rem));
}

.mindmate-history-dropdown-popper .el-scrollbar,
.mindmate-history-dropdown-popper .el-scrollbar__wrap {
  height: auto;
  max-width: 100%;
  overflow: visible;
}
</style>

<style scoped>
.vn-swiss__note--glass {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 0.55rem;
  padding: 0 18px 10px;
  font-size: 0.75rem;
  color: var(--vn-muted, #78716c);
}

.vn-swiss__status {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  letter-spacing: 0.02em;
  font-weight: 600;
}

.vn-swiss__status--dirty {
  color: #d97706;
}

.vn-swiss__status--saving {
  color: #2563eb;
}

.vn-swiss__status--click {
  cursor: pointer;
}

.vn-swiss__elapsed {
  font-variant-numeric: tabular-nums;
  color: var(--vn-ink, #1c1917);
  font-weight: 650;
}

.vn-swiss__stack {
  display: flex;
  flex-direction: column;
  gap: 0.55rem;
}

.vn-swiss__kicker {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.4rem;
  font-size: 0.7rem;
  font-weight: 650;
  color: var(--vn-muted, #78716c);
  position: relative;
  z-index: 2;
}

.vn-swiss__kicker-label {
  letter-spacing: 0.1em;
  text-transform: uppercase;
}

.vn-swiss__kicker-actions {
  display: flex;
  align-items: center;
  gap: 0.45rem;
}

.vn-face-back {
  --el-button-text-color: #5b21b6;
  --el-button-hover-text-color: #4c1d95;
  --el-button-hover-bg-color: #ede9fe;
}

.mm-face-ready-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0.55rem 0.7rem 0;
}

.mm-face-ready-bar__actions {
  display: flex;
  align-items: center;
  gap: 0.15rem;
}

.mm-face-ready-bar__btn {
  display: grid;
  place-items: center;
  width: 1.85rem;
  height: 1.85rem;
  border: 0;
  border-radius: 9999px;
  background: transparent;
  color: #6b7280;
  cursor: pointer;
}

.mm-face-ready-bar__btn:hover {
  background: #f3f4f6;
  color: #111827;
}

.vn-swiss__body.is-plain {
  background: var(--vn-surface, #ffffff);
  padding: 0.65rem 0.75rem 0.4rem;
}

.vn-swiss__kicker::before {
  content: '';
  width: 0.35rem;
  height: 0.35rem;
  border-radius: 9999px;
  background: var(--vn-ink, #1c1917);
}

.vn-swiss__body {
  display: flex;
  flex-direction: column;
  height: min(52vh, 32rem);
  min-height: 12rem;
  overflow: hidden;
  border: 1px solid var(--vn-border, #e7e5e4);
  border-radius: 10px;
  background: var(--vn-inset, #fafaf9);
  color: var(--vn-ink, #1c1917);
}

.vn-swiss__footer {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 0.75rem;
  flex-wrap: wrap;
}

.vn-swiss__footer-left {
  display: flex;
  flex-wrap: wrap;
  gap: 0.45rem;
  align-items: center;
}

.vn-pill {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 0.35rem;
  min-height: 2.15rem;
  padding: 0 1rem;
  border-radius: 9999px;
  border: 1px solid var(--vn-ink, #1c1917);
  font-size: 0.8125rem;
  font-weight: 600;
  letter-spacing: 0.01em;
  cursor: pointer;
}

.vn-pill:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.vn-pill__icon {
  flex-shrink: 0;
}

.vn-pill--ghost {
  background: transparent;
  color: var(--vn-ink, #1c1917);
}

.vn-pill--ghost:hover:not(:disabled) {
  background: var(--vn-hover, #f5f5f4);
}

.vn-pill--solid {
  background: var(--vn-ink, #1c1917);
  color: var(--vn-surface, #ffffff);
}

.vn-pill--danger {
  background: transparent;
  color: var(--vn-danger, #b91c1c);
  border-color: var(--vn-danger, #b91c1c);
}
</style>
