<script setup lang="ts">
/**
 * Live face-chat transcript in the lower half of the app sidebar.
 */
import { computed } from 'vue'

import { storeToRefs } from 'pinia'

import { Maximize2 } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import VoiceNotesTranscriptPane from '@/components/voiceNotes/VoiceNotesTranscriptPane.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { useVoiceNotesSessionChrome } from '@/composables/voiceNotes/useVoiceNotesSessionChrome'
import { useVoiceNotesStore } from '@/stores/voiceNotes'

const emit = defineEmits<{
  expand: []
}>()

const { t } = useLanguage()
const voiceNotes = useVoiceNotesStore()
const { elapsedMs, recording, paused } = storeToRefs(voiceNotes)
const { statusLabel } = useVoiceNotesSessionChrome({
  persisting: computed(() => voiceNotes.ingesting),
})

const elapsedLabel = computed(() => {
  const totalSec = Math.floor(elapsedMs.value / 1000)
  const mm = String(Math.floor(totalSec / 60)).padStart(2, '0')
  const ss = String(totalSec % 60).padStart(2, '0')
  return `${mm}:${ss}`
})
</script>

<template>
  <section
    class="seminar-face-notes"
    :aria-label="t('mindmate.faceChat.notesTitle')"
  >
    <header class="seminar-face-notes__head">
      <div class="seminar-face-notes__meta">
        <p class="seminar-face-notes__title">
          <span
            class="seminar-face-notes__dot"
            :class="{
              'is-live': recording && !paused,
              'is-paused': paused,
            }"
            aria-hidden="true"
          />
          <I18nText k="mindmate.faceChat.notesTitle" />
        </p>
        <p class="seminar-face-notes__status">
          <span class="seminar-face-notes__elapsed">{{ elapsedLabel }}</span>
          <span class="seminar-face-notes__label">{{ statusLabel }}</span>
        </p>
      </div>
      <button
        type="button"
        class="seminar-face-notes__expand"
        :aria-label="t('mindmate.faceChat.restore')"
        :title="t('mindmate.faceChat.restore')"
        @click="emit('expand')"
      >
        <Maximize2
          :size="15"
          :stroke-width="2"
        />
      </button>
    </header>
    <div class="seminar-face-notes__body">
      <VoiceNotesTranscriptPane
        variant="timeline"
        editable-speakers
      />
    </div>
  </section>
</template>

<style scoped>
.seminar-face-notes {
  display: flex;
  flex: 1 1 0;
  flex-direction: column;
  min-height: 0;
  border-top: 1px solid #e7e5e4;
  background: #fafaf9;
}

.seminar-face-notes__head {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 10px 12px 8px;
  flex-shrink: 0;
}

.seminar-face-notes__meta {
  min-width: 0;
  flex: 1;
}

.seminar-face-notes__title {
  display: flex;
  align-items: center;
  gap: 6px;
  margin: 0;
  font-size: 13px;
  font-weight: 650;
  color: #1c1917;
}

.seminar-face-notes__dot {
  width: 7px;
  height: 7px;
  border-radius: 999px;
  background: #a8a29e;
  flex-shrink: 0;
}

.seminar-face-notes__dot.is-live {
  background: #dc2626;
  box-shadow: 0 0 0 3px rgba(220, 38, 38, 0.15);
}

.seminar-face-notes__dot.is-paused {
  background: #d97706;
}

.seminar-face-notes__status {
  display: flex;
  gap: 6px;
  margin: 2px 0 0;
  min-width: 0;
  font-size: 11px;
  color: #78716c;
}

.seminar-face-notes__elapsed {
  font-variant-numeric: tabular-nums;
  font-weight: 650;
  color: #1c1917;
}

.seminar-face-notes__label {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.seminar-face-notes__expand {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  border: none;
  border-radius: 8px;
  background: transparent;
  color: #57534e;
  cursor: pointer;
  flex-shrink: 0;
}

.seminar-face-notes__expand:hover {
  background: #f5f5f4;
  color: #1c1917;
}

.seminar-face-notes__body {
  display: flex;
  flex: 1 1 0;
  flex-direction: column;
  min-height: 0;
  overflow: hidden;
  margin: 0 8px 8px;
  border: 1px solid #e7e5e4;
  border-radius: 10px;
  background: #fff;
}
</style>
