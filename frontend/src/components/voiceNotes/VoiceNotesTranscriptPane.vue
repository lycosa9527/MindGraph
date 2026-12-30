<script setup lang="ts">
/**
 * Transcript pane. Chat layout is the default; timeline is the live face-chat view.
 */
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'

import I18nText from '@/components/common/I18nText.vue'
import MindmateFaceChatSpeakerRenamePopover from '@/components/mindmate/MindmateFaceChatSpeakerRenamePopover.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { useVoiceNotesStore } from '@/stores/voiceNotes'
import { formatFaceChatLiveStamp } from '@/utils/seminarFaceChatReview'
import type { VoiceNotesRectBox } from '@/utils/voiceNotesPopoverFit'
import {
  fitVoiceNotesTextarea,
  speakerAvatarGlyph,
  speakerDisplayName,
} from '@/utils/voiceNotesTranscript'

const props = withDefaults(
  defineProps<{
    variant?: 'chat' | 'timeline'
    autoScroll?: boolean
    editableSpeakers?: boolean
  }>(),
  { variant: 'chat', autoScroll: true, editableSpeakers: false }
)

const emit = defineEmits<{
  autoScrollChange: [enabled: boolean]
}>()

const { t } = useLanguage()
const voiceNotes = useVoiceNotesStore()
const paneRef = ref<HTMLElement | null>(null)
const editingSpeakerId = ref<number | null>(null)
const editingStartTime = ref<number | null>(null)
const editingAnchor = ref<HTMLElement | null>(null)
const editingAnchorRect = ref<VoiceNotesRectBox | null>(null)
let resizeObserver: ResizeObserver | null = null
let programmaticScroll = false
const isTimeline = computed(() => props.variant === 'timeline')
const editingTurnIndex = computed(() => {
  if (editingStartTime.value === null) return null
  const index = voiceNotes.turns.findIndex((turn) => turn.startTime === editingStartTime.value)
  return index >= 0 ? index : null
})

function isNearBottom(pane: HTMLElement): boolean {
  return pane.scrollHeight - pane.scrollTop - pane.clientHeight < 48
}

function scrollToLatest(): void {
  const pane = paneRef.value
  if (!pane) return
  programmaticScroll = true
  pane.scrollTop = pane.scrollHeight
  requestAnimationFrame(() => {
    programmaticScroll = false
  })
}

function onPaneScroll(): void {
  if (programmaticScroll || !isTimeline.value) return
  const pane = paneRef.value
  if (!pane) return
  const pinned = isNearBottom(pane)
  if (pinned !== props.autoScroll) emit('autoScrollChange', pinned)
}

function editorsInPane(): HTMLTextAreaElement[] {
  const pane = paneRef.value
  if (!pane) return []
  return [...pane.querySelectorAll('textarea')].filter((el) =>
    el.classList.contains('vn-chat__bubble--edit')
  )
}

function fitEditors(): void {
  for (const editor of editorsInPane()) {
    fitVoiceNotesTextarea(editor)
  }
}

watch(
  () =>
    [
      voiceNotes.turns.length,
      voiceNotes.transcriptText,
      voiceNotes.canEditTranscript,
      props.autoScroll,
    ] as const,
  async () => {
    await nextTick()
    const pane = paneRef.value
    if (!pane) return
    if (voiceNotes.canEditTranscript) {
      fitEditors()
      return
    }
    if (props.autoScroll) scrollToLatest()
  }
)

onMounted(() => {
  const pane = paneRef.value
  if (!pane) return
  if (props.autoScroll && !voiceNotes.canEditTranscript) scrollToLatest()
  if (typeof ResizeObserver === 'undefined') return
  resizeObserver = new ResizeObserver(() => {
    if (voiceNotes.canEditTranscript) fitEditors()
    else if (props.autoScroll) scrollToLatest()
  })
  resizeObserver.observe(pane)
})

onUnmounted(() => {
  resizeObserver?.disconnect()
  resizeObserver = null
})

function nameFor(speakerId: number): string {
  if (speakerId < 0) return ''
  return speakerDisplayName(voiceNotes.labelForSpeakerId(speakerId))
}

function avatarFor(speakerId: number): string {
  if (speakerId < 0) return '·'
  return speakerAvatarGlyph(voiceNotes.speakerNames[speakerId] ?? '', speakerId + 1)
}

function toneFor(speakerId: number): string {
  const tones = ['blue', 'green', 'violet', 'amber']
  const index = Number.isInteger(speakerId) && speakerId >= 0 ? speakerId % tones.length : 0
  return tones[index] ?? 'blue'
}

function onEdit(index: number, event: Event): void {
  const target = event.target
  if (!(target instanceof HTMLTextAreaElement)) return
  voiceNotes.applyEditedTurn(index, target.value)
  fitVoiceNotesTextarea(target)
}

function rectFromAnchor(anchor: HTMLElement | null): VoiceNotesRectBox | null {
  if (!anchor) return null
  const rect = anchor.getBoundingClientRect()
  if (rect.width <= 0 && rect.height <= 0) return editingAnchorRect.value
  return { left: rect.left, top: rect.top, right: rect.right, bottom: rect.bottom }
}

function findSpeakerTag(startTime: number): HTMLElement | null {
  const pane = paneRef.value
  if (!pane) return null
  const node = pane.querySelector(`[data-face-speaker-start="${startTime}"]`)
  return node instanceof HTMLElement ? node : null
}

function syncSpeakerAnchor(): void {
  if (editingStartTime.value === null) return
  const live = findSpeakerTag(editingStartTime.value)
  if (live) editingAnchor.value = live
  editingAnchorRect.value = rectFromAnchor(editingAnchor.value)
}

function onSpeakerTagClick(index: number, event: MouseEvent): void {
  if (!props.editableSpeakers) return
  const turn = voiceNotes.turns[index]
  if (!turn || turn.speakerId < 0) return
  const target = event.currentTarget
  editingSpeakerId.value = turn.speakerId
  editingStartTime.value = turn.startTime
  editingAnchor.value = target instanceof HTMLElement ? target : null
  editingAnchorRect.value = rectFromAnchor(editingAnchor.value)
}

function closeSpeakerEditor(): void {
  editingSpeakerId.value = null
  editingStartTime.value = null
  editingAnchor.value = null
  editingAnchorRect.value = null
}

watch(
  () => voiceNotes.turns,
  async () => {
    if (editingSpeakerId.value === null) return
    await nextTick()
    syncSpeakerAnchor()
  }
)
</script>

<template>
  <div
    ref="paneRef"
    class="vn-chat"
    :class="{ 'vn-chat--timeline': isTimeline }"
    :aria-label="t('auth.voiceNotes.viewTranscript')"
    :aria-live="voiceNotes.canEditTranscript ? 'off' : 'polite'"
    @scroll.passive="onPaneScroll"
  >
    <p
      v-if="voiceNotes.turns.length === 0"
      class="vn-chat__empty"
    >
      <I18nText k="auth.voiceNotes.empty" />
    </p>
    <article
      v-for="(turn, index) in voiceNotes.turns"
      :key="`${index}-${turn.sentenceId}-${turn.startTime}`"
      class="vn-chat__row"
      :class="{
        'vn-chat__row--live': turn.live,
        'vn-chat__row--editing': editingStartTime === turn.startTime,
      }"
    >
      <template v-if="isTimeline">
        <time class="vn-tl__time">{{ formatFaceChatLiveStamp(turn.startTime) }}</time>
        <div class="vn-tl__body">
          <div class="vn-tl__meta">
            <button
              v-if="nameFor(turn.speakerId) && editableSpeakers"
              type="button"
              class="vn-tl__speaker vn-tl__speaker--btn"
              :data-tone="toneFor(turn.speakerId)"
              :data-face-speaker-start="String(turn.startTime)"
              @click.stop="onSpeakerTagClick(index, $event)"
            >
              {{ nameFor(turn.speakerId) }}
            </button>
            <span
              v-else-if="nameFor(turn.speakerId)"
              class="vn-tl__speaker"
              :data-tone="toneFor(turn.speakerId)"
            >
              {{ nameFor(turn.speakerId) }}
            </span>
            <span
              v-if="editingStartTime === turn.startTime"
              class="vn-tl__editing"
            >
              <I18nText k="mindmate.faceChat.editingSpeaker" />
            </span>
            <span
              v-else-if="turn.live"
              class="vn-tl__speaking"
            >
              <I18nText k="mindmate.faceChat.speaking" />
            </span>
          </div>
          <p class="vn-tl__text">{{ turn.text }}</p>
          <p
            v-if="turn.live"
            class="vn-tl__hint"
          >
            <I18nText k="mindmate.faceChat.transcribing" />
          </p>
        </div>
      </template>
      <template v-else>
        <div
          class="vn-chat__avatar"
          aria-hidden="true"
        >
          {{ avatarFor(turn.speakerId) }}
        </div>
        <div class="vn-chat__msg">
          <div
            v-if="nameFor(turn.speakerId)"
            class="vn-chat__name"
          >
            {{ nameFor(turn.speakerId) }}
          </div>
          <textarea
            v-if="voiceNotes.canEditTranscript && !turn.live"
            class="vn-chat__bubble vn-chat__bubble--edit"
            rows="1"
            :value="turn.text"
            spellcheck="true"
            @input="onEdit(index, $event)"
          />
          <p
            v-else
            class="vn-chat__bubble"
          >
            {{ turn.text }}
          </p>
        </div>
      </template>
    </article>
    <MindmateFaceChatSpeakerRenamePopover
      v-if="editingSpeakerId !== null && editingStartTime !== null"
      :speaker-id="editingSpeakerId"
      :turn-index="editingTurnIndex ?? 0"
      :start-time="editingStartTime"
      :anchor="editingAnchor"
      :anchor-rect="editingAnchorRect"
      @close="closeSpeakerEditor"
    />
  </div>
</template>

<style scoped>
.vn-chat {
  box-sizing: border-box;
  width: 100%;
  flex: 1;
  height: 100%;
  min-height: 0;
  overflow-x: hidden;
  overflow-y: auto;
  padding: 0.75rem 0.85rem;
}

.vn-chat__empty {
  margin: 0;
  color: #a8a29e;
  line-height: 1.55;
}

.vn-chat__row {
  display: flex;
  align-items: flex-start;
  gap: 0.5rem;
  margin: 0 0 0.7rem;
  width: 100%;
}

.vn-chat__row--live .vn-chat__bubble {
  color: #78716c;
}

.vn-chat__avatar {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 1.55rem;
  height: 1.55rem;
  flex-shrink: 0;
  border-radius: 9999px;
  background: #1c1917;
  color: #fafaf9;
  font-size: 0.7rem;
  font-weight: 700;
}

.vn-chat__msg {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  min-width: 0;
  flex: 1;
}

.vn-chat__name {
  margin-bottom: 0.2rem;
  font-size: 0.7rem;
  font-weight: 650;
  letter-spacing: 0.02em;
  color: #78716c;
}

.vn-chat__bubble {
  display: block;
  box-sizing: border-box;
  margin: 0;
  max-width: 100%;
  padding: 0.45rem 0.7rem;
  border-radius: 0.85rem;
  background: #f5f5f4;
  color: #1c1917;
  font-size: 0.9375rem;
  line-height: 1.55;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  word-break: break-word;
}

.vn-chat__bubble--edit {
  width: 100%;
  min-height: calc(1.55em + 0.9rem);
  border: 1px solid #d6d3d1;
  resize: none;
  overflow: hidden;
  field-sizing: content;
  font: inherit;
  font-size: 0.9375rem;
  line-height: 1.55;
  outline: none;
}

.vn-chat__bubble--edit:focus {
  border-color: #1c1917;
  background: #ffffff;
}

.vn-chat--timeline {
  padding: 0.35rem 0.15rem 0.85rem;
}

.vn-chat--timeline .vn-chat__row {
  gap: 0.7rem;
  margin: 0;
  padding: 0.7rem 0.85rem;
}

.vn-chat--timeline .vn-chat__row--live,
.vn-chat--timeline .vn-chat__row--editing {
  margin: 0.2rem 0.55rem 0.55rem;
  padding: 0.7rem 0.75rem;
  border-radius: 0.7rem;
  background: #eef4ff;
}

.vn-chat--timeline .vn-chat__row--editing {
  outline: 1px solid #93c5fd;
}

.vn-tl__time {
  flex-shrink: 0;
  width: 2.6rem;
  padding-top: 0.12rem;
  color: #9ca3af;
  font-size: 0.75rem;
  font-variant-numeric: tabular-nums;
}

.vn-chat__row--live .vn-tl__time {
  color: #3b82f6;
}

.vn-tl__body {
  min-width: 0;
  flex: 1;
}

.vn-tl__meta {
  display: flex;
  align-items: center;
  gap: 0.4rem;
  margin-bottom: 0.28rem;
}

.vn-tl__speaker {
  font-size: 0.75rem;
  font-weight: 650;
}

.vn-tl__speaker--btn {
  padding: 0.08rem 0.4rem;
  border: 0;
  border-radius: 9999px;
  background: #f3f4f6;
  font: inherit;
  font-size: 0.75rem;
  font-weight: 650;
  cursor: pointer;
}

.vn-tl__speaker--btn[data-tone='blue'] {
  background: #eff6ff;
}

.vn-tl__speaker--btn[data-tone='green'] {
  background: #f0fdf4;
}

.vn-tl__speaker--btn[data-tone='violet'] {
  background: #f5f3ff;
}

.vn-tl__speaker--btn[data-tone='amber'] {
  background: #fffbeb;
}

.vn-tl__editing {
  color: #16a34a;
  font-size: 0.72rem;
  font-weight: 600;
}

.vn-tl__speaker[data-tone='blue'] {
  color: #2563eb;
}

.vn-tl__speaker[data-tone='green'] {
  color: #16a34a;
}

.vn-tl__speaker[data-tone='violet'] {
  color: #7c3aed;
}

.vn-tl__speaker[data-tone='amber'] {
  color: #d97706;
}

.vn-tl__speaking {
  color: #3b82f6;
  font-size: 0.72rem;
  font-weight: 600;
}

.vn-tl__text {
  margin: 0;
  color: #111827;
  font-size: 0.9375rem;
  line-height: 1.6;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.vn-tl__hint {
  margin: 0.28rem 0 0;
  color: #60a5fa;
  font-size: 0.75rem;
}
</style>
