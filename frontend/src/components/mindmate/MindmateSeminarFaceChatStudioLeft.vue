<script setup lang="ts">
/**
 * Left studio pane: playback, speaker chips, and the synced transcript.
 */
import { onBeforeUnmount, onMounted, ref } from 'vue'

import { Copy, Download, Pause, Play, Volume2 } from '@lucide/vue'

import I18nText from '@/components/common/I18nText.vue'
import MindmateSeminarFaceChatStudioSpeakers from '@/components/mindmate/MindmateSeminarFaceChatStudioSpeakers.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { formatFaceChatLiveStamp } from '@/utils/seminarFaceChatReview'
import type { VoiceNotesTurn } from '@/utils/voiceNotesTranscript'

defineProps<{
  playerCollapsed: boolean
  playing: boolean
  objectUrl: string
  waveBars: number[]
  playedRatio: number
  currentLabel: string
  durationLabel: string
  rate: number
  speakers: Array<{ speakerId: number; label: string }>
  speakerFilter: number | null
  visibleTurns: VoiceNotesTurn[]
  activeIndex: number
  lastStamp: string
  speakerLabel: (speakerId: number) => string
  toneFor: (speakerId: number) => string
}>()

const emit = defineEmits<{
  togglePlay: []
  cycleRate: []
  downloadAudio: []
  seekTurn: [turn: VoiceNotesTurn]
  filter: [speakerId: number | null]
  rename: [speakerId: number, name: string]
  copyTranscript: [markdown: boolean]
  loaded: []
  time: []
  ended: []
  scroll: [scrollTop: number]
  bindAudio: [el: HTMLAudioElement | null]
}>()

const { t } = useLanguage()
const copyOpen = ref(false)
const copyRoot = ref<HTMLElement | null>(null)
const transcriptEl = ref<HTMLElement | null>(null)
const speakersBar = ref<{ openEditor: (speakerId: number) => void } | null>(null)
const audioEl = ref<HTMLAudioElement | null>(null)

function onDocPointer(event: PointerEvent): void {
  const target = event.target
  if (!(target instanceof Node)) return
  if (copyOpen.value && copyRoot.value && !copyRoot.value.contains(target)) copyOpen.value = false
}

function onTranscriptScroll(): void {
  emit('scroll', transcriptEl.value?.scrollTop ?? 0)
}

function setAudioEl(el: unknown): void {
  audioEl.value = el instanceof HTMLAudioElement ? el : null
  emit('bindAudio', audioEl.value)
}

function copyTranscript(markdown: boolean): void {
  copyOpen.value = false
  emit('copyTranscript', markdown)
}

onMounted(() => {
  document.addEventListener('pointerdown', onDocPointer)
})

onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', onDocPointer)
  emit('bindAudio', null)
})
</script>

<template>
  <section
    class="mm-face-studio__left"
    :class="{ 'is-reading': playerCollapsed }"
  >
    <div class="mm-face-studio__pane-head">
      <div>
        <strong><I18nText k="mindmate.faceChat.recordingTranscript" /></strong>
        <span class="mm-face-studio__badge"><I18nText k="mindmate.faceChat.aiLive" /></span>
      </div>
      <div
        ref="copyRoot"
        class="mm-face-studio__pane-tools"
      >
        <button
          type="button"
          class="mm-face-studio__icon"
          :aria-label="t('mindmate.faceChat.copyTranscript')"
          :aria-expanded="copyOpen"
          @click="copyOpen = !copyOpen"
        >
          <Copy
            :size="16"
            :stroke-width="2"
          />
        </button>
        <div
          v-if="copyOpen"
          class="mm-face-studio__menu"
        >
          <button
            type="button"
            @click="copyTranscript(false)"
          >
            <I18nText k="mindmate.faceChat.copyPlain" />
          </button>
          <button
            type="button"
            @click="copyTranscript(true)"
          >
            <I18nText k="mindmate.faceChat.copyMarkdown" />
          </button>
        </div>
      </div>
    </div>

    <div
      class="mm-face-studio__player"
      :class="{ 'is-collapsed': playerCollapsed }"
      :aria-hidden="playerCollapsed"
    >
      <button
        type="button"
        class="mm-face-studio__play"
        :aria-label="playing ? t('trainingCenter.player.pause') : t('trainingCenter.player.play')"
        @click="emit('togglePlay')"
      >
        <Pause
          v-if="playing"
          :size="16"
          :stroke-width="2.2"
        />
        <Play
          v-else
          :size="16"
          :stroke-width="2.2"
        />
      </button>
      <div class="mm-face-studio__wave">
        <span
          v-for="(height, index) in waveBars"
          :key="index"
          class="mm-face-studio__bar"
          :class="{ 'is-played': index / waveBars.length <= playedRatio }"
          :style="{ height: `${height}%` }"
        />
      </div>
      <span class="mm-face-studio__clock">{{ currentLabel }} / {{ durationLabel }}</span>
      <button
        type="button"
        class="mm-face-studio__rate"
        @click="emit('cycleRate')"
      >
        {{ rate.toFixed(1) }}x
      </button>
      <Volume2
        class="mm-face-studio__volume"
        :size="15"
        :stroke-width="2"
        aria-hidden="true"
      />
      <button
        type="button"
        class="mm-face-studio__icon"
        :aria-label="t('mindmate.faceChat.downloadAudio')"
        @click="emit('downloadAudio')"
      >
        <Download
          :size="15"
          :stroke-width="2"
        />
      </button>
    </div>
    <audio
      v-if="objectUrl"
      :ref="setAudioEl"
      :src="objectUrl"
      @loadedmetadata="emit('loaded')"
      @timeupdate="emit('time')"
      @ended="emit('ended')"
    />

    <MindmateSeminarFaceChatStudioSpeakers
      ref="speakersBar"
      :speakers="speakers"
      :speaker-filter="speakerFilter"
      :utterance-total="visibleTurns.length"
      @filter="emit('filter', $event)"
      @rename="(speakerId, name) => emit('rename', speakerId, name)"
    />

    <div
      ref="transcriptEl"
      class="mm-face-studio__transcript"
      @scroll.passive="onTranscriptScroll"
    >
      <article
        v-for="(turn, index) in visibleTurns"
        :key="`${turn.sentenceId}-${turn.startTime}`"
        class="mm-face-studio__line"
        :class="{ 'is-active': index === activeIndex && playing }"
        @click="emit('seekTurn', turn)"
      >
        <time>{{ formatFaceChatLiveStamp(turn.startTime) }}</time>
        <div>
          <p class="mm-face-studio__who">
            <button
              v-if="speakerLabel(turn.speakerId)"
              type="button"
              class="mm-face-studio__speaker"
              :data-tone="toneFor(turn.speakerId)"
              :aria-label="t('mindmate.faceChat.renameSpeaker')"
              @click.stop="speakersBar?.openEditor(turn.speakerId)"
            >
              {{ speakerLabel(turn.speakerId) }}
            </button>
            <span
              v-if="index === activeIndex && playing"
              class="mm-face-studio__playing"
            >
              <I18nText k="mindmate.faceChat.nowPlaying" />
            </span>
          </p>
          <p>{{ turn.text }}</p>
        </div>
      </article>
    </div>
    <p class="mm-face-studio__scroll-hint">
      <I18nText
        k="mindmate.faceChat.scrollHint"
        :params="{ stamp: lastStamp }"
      />
    </p>
  </section>
</template>
