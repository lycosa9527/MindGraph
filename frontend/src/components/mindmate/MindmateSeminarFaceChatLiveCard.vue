<script setup lang="ts">
/**
 * Live face-chat recording card: status bar, waveform, and timeline transcript.
 */
import { computed, ref } from 'vue'

import { storeToRefs } from 'pinia'

import { Minus, Pause, Play, Square, X } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import MindmateSeminarFaceChatHistoryMenu from '@/components/mindmate/MindmateSeminarFaceChatHistoryMenu.vue'
import MindmateSeminarFaceChatSpeakerEditor from '@/components/mindmate/MindmateSeminarFaceChatSpeakerEditor.vue'
import VoiceNotesTranscriptPane from '@/components/voiceNotes/VoiceNotesTranscriptPane.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { useVoiceNotesStore } from '@/stores/voiceNotes'
import type { SeminarFaceChatSessionItem } from '@/utils/mindmateSeminarFolder'
import { formatFaceChatStamp } from '@/utils/seminarFaceChatReview'

defineProps<{
  historyLoading: boolean
  historyItems: SeminarFaceChatSessionItem[]
  historyFileId: string
  historyLabel: (item: SeminarFaceChatSessionItem) => string
  historyDate: (item: SeminarFaceChatSessionItem) => string
}>()

const emit = defineEmits<{
  minimize: []
  close: []
  historyVisible: [open: boolean]
  historyOpen: [item: SeminarFaceChatSessionItem]
}>()

const WAVE_BARS = 42
const { t } = useLanguage()
const voiceNotes = useVoiceNotesStore()
const { elapsedMs, inputLevel, recording, paused, connecting, stopping } = storeToRefs(voiceNotes)
const autoScroll = ref(true)

const live = computed(() => recording.value && !paused.value && !stopping.value)
const statusKey = computed(() => {
  if (stopping.value) return 'auth.voiceNotes.stopping'
  if (paused.value) return 'auth.voiceNotes.paused'
  if (connecting.value || !voiceNotes.sessionReady) return 'auth.voiceNotes.connecting'
  return 'auth.voiceNotes.recording'
})
const elapsedLabel = computed(() => formatFaceChatStamp(elapsedMs.value))
const waveHeights = computed(() => {
  const level = live.value ? Math.min(1, Math.max(0, inputLevel.value)) : 0
  return Array.from({ length: WAVE_BARS }, (_, index) => {
    const swing = 0.28 + 0.72 * Math.abs(Math.sin(index * 0.62 + level * 9))
    const height = live.value ? 16 + level * 74 * swing : 14 + (index % 5) * 4
    return `${Math.round(height)}%`
  })
})

function onPauseToggle(): void {
  if (paused.value) {
    voiceNotes.resumeRecording()
    return
  }
  if (recording.value && voiceNotes.sessionReady) voiceNotes.pauseRecording()
}

function onStop(): void {
  void voiceNotes.stopRecording('user')
}
</script>

<template>
  <div class="mm-face-live">
    <div class="mm-face-live__chrome">
      <MindmateSeminarFaceChatHistoryMenu
        ready
        :loading="historyLoading"
        :items="historyItems"
        :active-id="historyFileId"
        :label-for="historyLabel"
        :date-for="historyDate"
        @visible="emit('historyVisible', $event)"
        @open="emit('historyOpen', $event)"
      />
      <div class="mm-face-live__chrome-actions">
        <button
          type="button"
          class="mm-face-live__icon-btn"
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
          class="mm-face-live__icon-btn"
          :aria-label="t('common.close')"
          :title="t('common.close')"
          @click="emit('close')"
        >
          <X
            :size="16"
            :stroke-width="2"
          />
        </button>
      </div>
    </div>

    <div class="mm-face-live__bar">
      <div class="mm-face-live__status">
        <span
          class="mm-face-live__dot"
          :class="{ 'is-live': live, 'is-paused': paused }"
          aria-hidden="true"
        />
        <I18nText :k="statusKey" />
      </div>
      <span class="mm-face-live__clock">{{ elapsedLabel }}</span>
      <div
        class="mm-face-live__wave"
        :class="{ 'is-idle': !live }"
        aria-hidden="true"
      >
        <span
          v-for="(height, index) in waveHeights"
          :key="index"
          class="mm-face-live__bar-col"
          :style="{ height }"
        />
      </div>
      <button
        type="button"
        class="mm-face-live__pause"
        :disabled="stopping || connecting || !voiceNotes.sessionReady"
        :aria-label="paused ? t('auth.voiceNotes.resume') : t('auth.voiceNotes.pause')"
        :title="paused ? t('auth.voiceNotes.resume') : t('auth.voiceNotes.pause')"
        @click="onPauseToggle"
      >
        <Play
          v-if="paused"
          :size="16"
          :stroke-width="2.2"
        />
        <Pause
          v-else
          :size="16"
          :stroke-width="2.2"
        />
      </button>
      <button
        type="button"
        class="mm-face-live__stop"
        :disabled="stopping"
        @click="onStop"
      >
        <Square
          :size="11"
          :stroke-width="2.6"
        />
        <I18nText k="mindmate.faceChat.endRecording" />
      </button>
    </div>

    <section class="mm-face-live__panel">
      <header class="mm-face-live__panel-head">
        <div class="mm-face-live__panel-title">
          <strong><I18nText k="mindmate.faceChat.liveTranscript" /></strong>
          <span class="mm-face-live__badge"><I18nText k="mindmate.faceChat.aiLive" /></span>
        </div>
        <div class="mm-face-live__panel-tools">
          <button
            type="button"
            class="mm-face-live__scroll"
            :title="t('mindmate.faceChat.autoScrollHint')"
            :aria-pressed="autoScroll"
            @click="autoScroll = !autoScroll"
          >
            <I18nText k="mindmate.faceChat.autoScroll" />
            <span
              class="mm-face-live__switch"
              :class="{ 'is-on': autoScroll }"
              role="switch"
              :aria-checked="autoScroll"
              aria-hidden="true"
            />
          </button>
          <MindmateSeminarFaceChatSpeakerEditor />
        </div>
      </header>
      <div class="mm-face-live__panel-body">
        <VoiceNotesTranscriptPane
          variant="timeline"
          editable-speakers
          :auto-scroll="autoScroll"
          @auto-scroll-change="autoScroll = $event"
        />
      </div>
    </section>
  </div>
</template>

<style scoped>
.mm-face-live {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 0;
  height: 100%;
  padding: 0.35rem 0.9rem 1rem;
  background: #f5f7fb;
}

.mm-face-live__chrome {
  display: flex;
  align-items: center;
  justify-content: space-between;
  min-height: 2rem;
}

.mm-face-live__chrome-actions {
  display: flex;
  align-items: center;
  gap: 0.15rem;
}

.mm-face-live__icon-btn {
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

.mm-face-live__icon-btn:hover {
  background: #e5e7eb;
  color: #111827;
}

.mm-face-live__bar {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  margin-top: 0.25rem;
  padding: 0.7rem 0.85rem;
  border-radius: 1rem;
  background: #fff;
  box-shadow: 0 8px 24px rgb(15 23 42 / 0.06);
}

.mm-face-live__status {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  flex-shrink: 0;
  color: #ef4444;
  font-size: 0.8125rem;
  font-weight: 650;
}

.mm-face-live__dot {
  width: 0.5rem;
  height: 0.5rem;
  border-radius: 9999px;
  background: #fca5a5;
}

.mm-face-live__dot.is-live {
  background: #ef4444;
  box-shadow: 0 0 0 4px rgb(239 68 68 / 0.14);
}

.mm-face-live__dot.is-paused {
  background: #d97706;
}

.mm-face-live__clock {
  flex-shrink: 0;
  color: #111827;
  font-size: 1.35rem;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  letter-spacing: 0.02em;
}

.mm-face-live__wave {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 2px;
  flex: 1;
  min-width: 0;
  height: 2.4rem;
}

.mm-face-live__bar-col {
  width: 3px;
  min-height: 4px;
  border-radius: 9999px;
  background: #3b82f6;
}

.mm-face-live__wave.is-idle .mm-face-live__bar-col {
  background: #bfdbfe;
}

.mm-face-live__pause {
  display: grid;
  place-items: center;
  width: 2.35rem;
  height: 2.35rem;
  flex-shrink: 0;
  border: 0;
  border-radius: 9999px;
  background: #f3f4f6;
  color: #111827;
  cursor: pointer;
}

.mm-face-live__pause:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.mm-face-live__stop {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  flex-shrink: 0;
  height: 2.35rem;
  padding: 0 0.95rem;
  border: 0;
  border-radius: 9999px;
  background: #ef4444;
  color: #fff;
  font-size: 0.8125rem;
  font-weight: 650;
  cursor: pointer;
}

.mm-face-live__stop:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.mm-face-live__panel {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 0;
  margin-top: 0.75rem;
  border-radius: 1rem;
  background: #fff;
  box-shadow: 0 8px 24px rgb(15 23 42 / 0.05);
  overflow: hidden;
}

.mm-face-live__panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  padding: 0.85rem 1rem 0.7rem;
  border-bottom: 1px solid #f3f4f6;
}

.mm-face-live__panel-title {
  display: flex;
  align-items: center;
  gap: 0.45rem;
  min-width: 0;
  color: #111827;
  font-size: 0.95rem;
}

.mm-face-live__badge {
  padding: 0.12rem 0.45rem;
  border-radius: 9999px;
  background: #eff6ff;
  color: #2563eb;
  font-size: 0.7rem;
  font-weight: 650;
}

.mm-face-live__panel-tools {
  display: flex;
  align-items: center;
  gap: 0.45rem;
}

.mm-face-live__scroll {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  padding: 0;
  border: 0;
  background: transparent;
  color: #6b7280;
  font-size: 0.75rem;
  cursor: pointer;
}

.mm-face-live__switch {
  position: relative;
  display: inline-block;
  width: 2.15rem;
  height: 1.2rem;
  border-radius: 9999px;
  background: #d1d5db;
}

.mm-face-live__switch::after {
  content: '';
  position: absolute;
  top: 0.14rem;
  left: 0.14rem;
  width: 0.92rem;
  height: 0.92rem;
  border-radius: 9999px;
  background: #fff;
  transition: transform 0.15s ease;
}

.mm-face-live__switch.is-on {
  background: #3b82f6;
}

.mm-face-live__switch.is-on::after {
  transform: translateX(0.95rem);
}

.mm-face-live__panel-body {
  display: flex;
  flex: 1;
  min-height: 0;
  overflow: hidden;
}
</style>
