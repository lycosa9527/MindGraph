<script setup lang="ts">
/**
 * Full face-chat modal, same chrome as 录音总结.
 * Minimize hides this dialog; capture keeps running in the sidebar.
 */
import { computed, ref, toRef, watch } from 'vue'

import { storeToRefs } from 'pinia'

import { ElButton, ElDropdown, ElDropdownMenu, ElIcon } from 'element-plus'

import { DocumentCopy, Menu } from '@element-plus/icons-vue'

import { ArrowLeft, Copy, Mic, Pause, Square } from '@lucide/vue'

import AiBusyGenerateButton from '@/components/canvas/AiBusyGenerateButton.vue'
import AiGenerateGlassHero from '@/components/canvas/AiGenerateGlassHero.vue'
import '@/components/canvas/aiGenerateGlass.css'
import I18nText from '@/components/common/I18nText.vue'
import MindmateSeminarFaceChatReview from '@/components/mindmate/MindmateSeminarFaceChatReview.vue'
import VoiceNotesSpeakerEditor from '@/components/voiceNotes/VoiceNotesSpeakerEditor.vue'
import VoiceNotesTranscriptPane from '@/components/voiceNotes/VoiceNotesTranscriptPane.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import { useFaceChatLiveSummaries } from '@/composables/mindmate/useFaceChatLiveSummaries'
import { useVoiceNotesSessionChrome } from '@/composables/voiceNotes/useVoiceNotesSessionChrome'
import type { LocaleCode } from '@/i18n/locales'
import { intlLocaleForUiCode } from '@/i18n/locales'
import { useAuthStore } from '@/stores/auth'
import { useVoiceNotesStore } from '@/stores/voiceNotes'
import '@/styles/swissGlassControls.css'
import { beijingCalendarDaysBetween, formatInBeijing } from '@/utils/beijingClock'
import {
  type SeminarFaceChatSessionItem,
  listSeminarFaceChatSessions,
  readSeminarFaceChatText,
} from '@/utils/mindmateSeminarFolder'
import { parseVoiceNotesMarkdown } from '@/utils/voiceNotesMarkdown'
import type { VoiceNotesTurn } from '@/utils/voiceNotesTranscript'

const props = withDefaults(
  defineProps<{
    visible: boolean
    sessionId: string
    ready: boolean
    generating: boolean
    persisting: boolean
    topic?: string
    goals?: string[]
    memberNames?: string[]
    editorName?: string
  }>(),
  {
    topic: '',
    goals: () => [],
    memberNames: () => [],
    editorName: '',
  }
)

const emit = defineEmits<{
  minimize: []
  start: []
  requestClose: [done: (cancel?: boolean) => void]
  generate: []
}>()

const { t, currentLanguage } = useLanguage()
const notify = useNotifications()
const authStore = useAuthStore()
const voiceNotes = useVoiceNotesStore()
const { elapsedMs, turns, hasActiveCapture } = storeToRefs(voiceNotes)
const {
  notes: liveSummaryNotes,
  drafting: liveSummaryDrafting,
  failed: liveSummaryFailed,
  canSummarizeNow,
  summarizeNow,
} = useFaceChatLiveSummaries({
  sessionId: toRef(props, 'sessionId'),
  turns,
  elapsedMs,
  active: hasActiveCapture,
  topic: toRef(props, 'topic'),
  goals: toRef(props, 'goals'),
  labelForSpeakerId: (speakerId) => voiceNotes.labelForSpeakerId(speakerId),
})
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
const reviewSource = ref<'stop' | 'history' | null>(null)
const editingTranscript = ref(false)
const editorName = computed(
  () => props.editorName.trim() || authStore.user?.username?.trim() || ''
)
const dialogWidth = computed(() => (reviewTurns.value ? 'min(640px, 94vw)' : 'min(960px, 96vw)'))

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
    editingTranscript.value = false
  }
)

function labelForReview(speakerId: number): string {
  if (reviewSource.value !== 'history') return voiceNotes.labelForSpeakerId(speakerId)
  const named = reviewNames.value[speakerId]
  if (named && named.trim()) return named.trim()
  return voiceNotes.labelForSpeakerId(speakerId)
}

function onStart(): void {
  if (!props.ready) return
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
    editingTranscript.value = false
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
  editingTranscript.value = false
}

function historyDate(iso: string): string {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return ''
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
      markdown,
      t('auth.voiceNotes.speakerLabel', { n: '{n}' })
    )
    reviewTurns.value = parsed.turns
    reviewNames.value = Object.fromEntries(
      Object.entries(parsed.speakerNames).map(([id, name]) => [Number(id), name])
    )
    reviewSource.value = 'history'
    historyFileId.value = item.id
    editingTranscript.value = false
  } catch {
    notify.warningKey('mindmate.faceChat.historyFailed')
  }
}

function historyLabel(item: SeminarFaceChatSessionItem): string {
  return item.filename.replace(/\.md$/i, '')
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

function toggleTranscriptEdit(): void {
  if (reviewSource.value !== 'stop') return
  editingTranscript.value = !editingTranscript.value
}

function onEditReviewTurn(turnIndex: number, text: string): void {
  const reviewed = reviewTurns.value
  if (!reviewed || reviewSource.value !== 'stop' || !editingTranscript.value) return
  const turn = reviewed[turnIndex]
  if (!turn) return
  const speaker = labelForReview(turn.speakerId)
    .replace(/[：:]\s*$/, '')
    .trim()
  if (!editorName.value || speaker !== editorName.value) return
  const previous = turn.text.trim()
  const nextText = text.trim()
  if (!nextText || nextText === previous) return
  reviewTurns.value = reviewed.map((item, index) =>
    index === turnIndex ? { ...item, text: nextText } : item
  )
  const storeIndex = voiceNotes.turns.findIndex(
    (item) =>
      item.sentenceId === turn.sentenceId &&
      item.startTime === turn.startTime &&
      item.speakerId === turn.speakerId
  )
  const fallback = voiceNotes.turns.findIndex(
    (item, index) =>
      index === turnIndex && item.speakerId === turn.speakerId && item.text.trim() === previous
  )
  const index = storeIndex >= 0 ? storeIndex : fallback
  if (index >= 0) voiceNotes.applyEditedTurn(index, nextText)
}

watch(
  () => voiceNotes.turns,
  (nextTurns) => {
    if (reviewSource.value !== 'stop' || editingTranscript.value || !reviewTurns.value) return
    reviewTurns.value = nextTurns
      .filter((turn) => turn.text.trim() && !turn.live)
      .map((turn) => ({ ...turn }))
  },
  { deep: true }
)
</script>

<template>
  <el-dialog
    :model-value="visible"
    :width="dialogWidth"
    top="8vh"
    append-to-body
    :close-on-click-modal="false"
    :show-close="false"
    class="mm-face-recorder-dialog ai-gen-shell ai-gen-shell--voice"
    :before-close="onBeforeClose"
  >
    <template #header>
      <AiGenerateGlassHero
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
          <ElDropdown
            trigger="click"
            placement="bottom-end"
            :hide-on-click="false"
            teleported
            popper-class="mindmate-history-dropdown-popper"
            @visible-change="onHistoryVisible"
          >
            <ElButton
              text
              circle
              size="small"
              class="history-dropdown-trigger"
              :aria-label="t('mindmate.faceChat.history')"
              :title="t('mindmate.faceChat.history')"
            >
              <ElIcon><Menu /></ElIcon>
            </ElButton>
            <template #dropdown>
              <ElDropdownMenu class="history-dropdown-menu">
                <div class="history-dropdown-content">
                  <div
                    v-if="historyLoading"
                    class="history-dropdown-loading"
                  >
                    <div
                      class="animate-spin w-5 h-5 border-2 border-primary-500 border-t-transparent rounded-full"
                    />
                    <span class="text-xs text-gray-500"><I18nText k="common.loading" /></span>
                  </div>
                  <div
                    v-else-if="!historyItems.length"
                    class="history-dropdown-empty"
                  >
                    <ElIcon class="text-2xl text-gray-300"><DocumentCopy /></ElIcon>
                    <p class="text-xs text-gray-500">
                      <I18nText k="mindmate.faceChat.historyEmpty" />
                    </p>
                  </div>
                  <div
                    v-else
                    class="history-dropdown-list"
                  >
                    <div
                      v-for="item in historyItems"
                      :key="item.id"
                      class="history-dropdown-item"
                      :class="{ 'is-active': historyFileId === item.id }"
                      @click="openHistoryItem(item)"
                    >
                      <div class="history-item-content">
                        <p class="history-item-title">
                          <span class="history-item-title-text">{{ historyLabel(item) }}</span>
                        </p>
                        <p
                          v-if="historyDate(item.createdAt)"
                          class="history-item-date"
                        >
                          {{ historyDate(item.createdAt) }}
                        </p>
                      </div>
                    </div>
                  </div>
                </div>
              </ElDropdownMenu>
            </template>
          </ElDropdown>
        </template>
      </AiGenerateGlassHero>
      <div class="vn-swiss__note vn-swiss__note--glass">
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

    <div class="vn-swiss__stack">
      <div class="vn-swiss__kicker">
        <span class="vn-swiss__kicker-actions">
          <button
            v-if="reviewSource === 'stop'"
            type="button"
            class="vn-face-edit"
            @click="toggleTranscriptEdit"
          >
            <I18nText k="mindmate.faceChat.editTranscript" />
          </button>
          <VoiceNotesSpeakerEditor
            v-if="reviewSource !== 'history'"
            variant="pill"
            :name-choices="memberNames"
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
      <p
        v-if="editingTranscript"
        class="vn-face-edit-hint"
      >
        <I18nText k="mindmate.faceChat.editOwnOnly" />
      </p>
      <div
        class="vn-swiss__body"
        :class="{ 'is-plain': reviewTurns, 'is-split': !reviewTurns }"
      >
        <MindmateSeminarFaceChatReview
          v-if="reviewTurns"
          :turns="reviewTurns"
          :session-id="sessionId"
          :topic="topic"
          :goals="goals"
          :label-for-speaker-id="labelForReview"
          :editing="editingTranscript && reviewSource === 'stop'"
          :editor-name="editorName"
          @edit-turn="onEditReviewTurn"
        />
        <template v-else>
          <section class="vn-face-col">
            <h3 class="vn-face-col__title">
              <I18nText k="mindmate.faceChat.liveTranscript" />
            </h3>
            <VoiceNotesTranscriptPane />
          </section>
          <section class="vn-face-col vn-face-col--notes">
            <div class="vn-face-col__head">
              <h3 class="vn-face-col__title">
                <I18nText k="mindmate.faceChat.liveSummary" />
              </h3>
              <button
                type="button"
                class="vn-face-edit"
                :disabled="!canSummarizeNow"
                @click="summarizeNow"
              >
                <I18nText k="mindmate.faceChat.liveSummaryNow" />
              </button>
            </div>
            <div class="vn-face-notes">
              <p class="vn-face-notes__empty">
                <I18nText k="mindmate.faceChat.liveSummaryEmpty" />
              </p>
              <p
                v-if="liveSummaryDrafting"
                class="vn-face-notes__empty"
              >
                <I18nText k="mindmate.faceChat.liveSummaryWorking" />
              </p>
              <p
                v-else-if="liveSummaryFailed"
                class="vn-face-notes__empty"
              >
                <I18nText k="mindmate.faceChat.liveSummaryFailed" />
              </p>
              <article
                v-for="note in liveSummaryNotes"
                :key="`${note.stamp}-${note.text}`"
                class="vn-face-notes__card"
              >
                <p class="vn-face-notes__stamp">{{ note.stamp }}</p>
                <p>{{ note.text }}</p>
              </article>
            </div>
          </section>
        </template>
      </div>
    </div>

    <template #footer>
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
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 0;
  padding: 0.25rem 1.25rem 1rem;
  overflow: hidden;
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
  flex: 1;
  flex-direction: column;
  gap: 0.55rem;
  min-height: 0;
}

.vn-swiss__kicker {
  display: flex;
  align-items: center;
  justify-content: flex-end;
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

.vn-face-edit {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 2.15rem;
  padding: 0 1rem;
  border: 1px solid #1c1917;
  border-radius: 9999px;
  background: transparent;
  color: #1c1917;
  font-size: 0.8125rem;
  font-weight: 600;
  cursor: pointer;
}

.vn-face-edit:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.vn-face-edit-hint {
  margin: 0;
  color: #78716c;
  font-size: 0.75rem;
}

.history-dropdown-trigger {
  display: inline-flex;
  cursor: pointer;
  --el-button-text-color: rgb(255 255 255 / 0.92);
  --el-button-hover-text-color: #fff;
  --el-button-hover-bg-color: rgb(255 255 255 / 0.18);
}

.history-dropdown-menu {
  padding: 0;
  width: max-content;
  min-width: 9rem;
  max-width: 100%;
  background: #fff;
  border-radius: 8px;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15);
  border: 1px solid #e5e7eb;
}

.history-dropdown-content {
  padding: 8px;
  max-width: 100%;
}

.history-dropdown-loading,
.history-dropdown-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 24px 16px;
}

.history-dropdown-list {
  max-width: 100%;
  max-height: min(280px, 50vh);
  overflow-x: hidden;
  overflow-y: auto;
  overscroll-behavior: contain;
}

.history-dropdown-item {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
  max-width: 100%;
  padding: 10px 12px;
  border-radius: 8px;
  cursor: pointer;
  transition: background-color 0.15s;
}

.history-dropdown-item:hover {
  background-color: #f3f4f6;
}

.history-dropdown-item.is-active {
  background-color: #dbeafe;
}

.history-item-content {
  flex: 1 1 auto;
  min-width: 0;
}

.history-item-title {
  font-size: 13px;
  font-weight: 500;
  color: #1f2937;
  margin: 0;
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.history-item-title-text {
  flex: 1 1 auto;
  min-width: 0;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.history-item-date {
  font-size: 11px;
  color: #6b7280;
  margin: 2px 0 0;
}

.vn-swiss__body.is-plain {
  background: var(--vn-surface, #ffffff);
  padding: 0.65rem 0.75rem 0.4rem;
}

.vn-swiss__body.is-split {
  flex-direction: row;
  gap: 0;
  background: var(--vn-surface, #ffffff);
}

.vn-face-col {
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  flex: 1 1 58%;
}

.vn-face-col--notes {
  flex-basis: 42%;
  border-left: 1px solid var(--vn-border, #e7e5e4);
  background: var(--vn-inset, #fafaf9);
}

.vn-face-col__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  padding: 0.45rem 0.75rem 0.15rem;
}

.vn-face-col__title {
  margin: 0;
  padding: 0.55rem 0.85rem 0.2rem;
  font-size: 0.75rem;
  font-weight: 650;
  color: var(--vn-muted, #78716c);
}

.vn-face-col__head .vn-face-col__title {
  padding: 0;
}

.vn-face-notes {
  flex: 1;
  min-height: 0;
  overflow: auto;
  padding: 0.35rem 0.85rem 0.75rem;
}

.vn-face-notes__empty {
  margin: 0.4rem 0 0;
  color: #a8a29e;
  font-size: 0.8125rem;
  line-height: 1.5;
}

.vn-face-notes__card {
  margin: 0 0 0.65rem;
  padding: 0.55rem 0.65rem;
  border: 1px solid #e7e5e4;
  border-radius: 10px;
  background: #fff;
}

.vn-face-notes__card p {
  margin: 0;
  line-height: 1.5;
  font-size: 0.8125rem;
}

.vn-face-notes__stamp {
  margin-bottom: 0.2rem !important;
  color: #2563eb;
  font-variant-numeric: tabular-nums;
  font-weight: 650;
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
