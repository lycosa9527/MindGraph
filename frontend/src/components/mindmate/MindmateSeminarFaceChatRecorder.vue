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
import '@/components/mindmate/MindmateSeminarFaceChatRecorder.css'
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
