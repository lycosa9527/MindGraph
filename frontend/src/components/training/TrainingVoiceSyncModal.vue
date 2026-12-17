<script setup lang="ts">
/**
 * Voiceover sync: entrances stay in the order set on the animation tab.
 * Match lines them up, in that order, with the slide voiceover.
 */
import { computed, onUnmounted, ref, watch } from 'vue'

import { AudioLines, Check, Play, Square } from '@lucide/vue'

import SwissGlassDialog from '@/components/common/SwissGlassDialog.vue'
import TrainingStoneSelect from '@/components/training/TrainingStoneSelect.vue'
import { useLanguage } from '@/composables'
import { voiceRecordingSeconds } from '@/composables/training/voiceSubtitleClock'
import {
  type VoicePhrase,
  matchAnimsToVoice,
  retimeAnimSync,
  syncAnimToPhrase,
  voicePhrases,
} from '@/config/trainingAnimSync'
import {
  type TrainingAnimNode,
  animEffectLabelKey,
  animEntries,
  elementMotionMap,
  nodeIdOfAnimKey,
  overlayAnimCaption,
} from '@/config/trainingElementAnims'
import { estimateSpeechSeconds } from '@/config/trainingSubtitles'
import type { TrainingCourseStep } from '@/types/training'

const props = defineProps<{
  open: boolean
  step: TrainingCourseStep | null
  nodes: readonly TrainingAnimNode[]
}>()

const emit = defineEmits<{
  close: []
  changed: []
}>()

const { t } = useLanguage()
const visible = computed({
  get: () => props.open,
  set: (value: boolean) => {
    if (!value) emit('close')
  },
})

const totalSeconds = ref(0)
const elapsed = ref<number | null>(null)
const audioRef = ref<HTMLAudioElement | null>(null)
let clockStart = 0
let clockTimer = 0

const line = computed(() => (props.step?.voice_line || '').trim())
const phrases = computed<VoicePhrase[]>(() =>
  totalSeconds.value > 0 ? voicePhrases(line.value, totalSeconds.value) : []
)
const motions = computed(() => (props.step ? elementMotionMap(props.step) : {}))
const cueOptions = computed(() => [
  {
    value: '',
    label: t('training.builder.voiceSyncAfter'),
    labelKey: 'training.builder.voiceSyncAfter',
  },
  ...phrases.value.map((phrase) => ({
    value: String(phrase.index),
    label: `${phrase.index + 1} · ${phrase.text.slice(0, 14)}`,
  })),
])

function entryLabel(step: TrainingCourseStep, id: string): string {
  const nodeId = nodeIdOfAnimKey(id)
  if (nodeId) {
    const node = props.nodes.find((row) => row.id === nodeId)
    return `${t('training.builder.animNode')} · ${node?.text || nodeId}`
  }
  const overlay = (step.overlays || []).find((row) => row.id === id)
  if (!overlay) return ''
  const caption = overlayAnimCaption(overlay)
  return [t(caption.labelKey), caption.detail].filter(Boolean).join(' · ')
}

const rows = computed(() => {
  const step = props.step
  if (!step) return []
  return animEntries(step).map((entry) => {
    const label = entryLabel(step, entry.id)
    const motion = motions.value[entry.id]
    return {
      id: entry.id,
      label,
      effect: t(animEffectLabelKey(entry.anim.effect)),
      cue: typeof entry.anim.cue === 'number' ? entry.anim.cue : null,
      start: motion?.delay ?? 0,
      end: (motion?.delay ?? 0) + entry.anim.duration,
    }
  })
})

const nowMs = computed(() => (elapsed.value === null ? null : elapsed.value * 1000))
const livePhrase = computed(() => {
  const now = nowMs.value
  if (now === null) return -1
  let index = -1
  for (const phrase of phrases.value) if (now >= phrase.start) index = phrase.index
  return index
})

function rowsForPhrase(index: number): string[] {
  return rows.value.filter((row) => row.cue === index).map((row) => row.label)
}

function isLive(row: { start: number; end: number }): boolean {
  const now = nowMs.value
  return now !== null && now >= row.start && now < row.end
}

function clock(ms: number): string {
  const seconds = ms / 1000
  const minutes = Math.floor(seconds / 60)
  return `${minutes}:${(seconds % 60).toFixed(1).padStart(4, '0')}`
}

async function measure(): Promise<void> {
  const step = props.step
  if (!step) return
  const recorded = await voiceRecordingSeconds(step.voice_url)
  totalSeconds.value = recorded ?? estimateSpeechSeconds(line.value, step.voice_rate || 1)
  if (props.step && retimeAnimSync(props.step, phrases.value)) emit('changed')
}

function stop(): void {
  window.clearInterval(clockTimer)
  clockTimer = 0
  elapsed.value = null
  const audio = audioRef.value
  if (audio) {
    audio.pause()
    audio.currentTime = 0
  }
}

async function play(): Promise<void> {
  if (clockTimer) {
    stop()
    return
  }
  const audio = audioRef.value
  if (audio) {
    try {
      await audio.play()
    } catch {
      audio.pause()
    }
  }
  clockStart = performance.now()
  elapsed.value = 0
  clockTimer = window.setInterval(() => {
    const playing = audioRef.value && !audioRef.value.paused
    elapsed.value = playing
      ? (audioRef.value?.currentTime ?? 0)
      : (performance.now() - clockStart) / 1000
    const lastEnd = Math.max(0, ...rows.value.map((row) => row.end)) / 1000
    if (elapsed.value >= Math.max(totalSeconds.value, lastEnd)) stop()
  }, 100)
}

function match(): void {
  if (!props.step) return
  if (matchAnimsToVoice(props.step, phrases.value)) emit('changed')
}

function onCue(id: string, value: string): void {
  if (!props.step) return
  const index = value === '' ? -1 : Number(value)
  const phrase = phrases.value[index] ?? null
  if (syncAnimToPhrase(props.step, id, phrase)) emit('changed')
}

watch(
  () => [props.open, props.step?.voice_line, props.step?.voice_url] as const,
  ([open]) => {
    stop()
    if (open) void measure()
  },
  { immediate: true }
)

onUnmounted(stop)
</script>

<template>
  <SwissGlassDialog
    v-model="visible"
    :ribbon="t('training.builder.ribbonAnim')"
    ribbon-key="training.builder.ribbonAnim"
    :title="t('training.builder.voiceSync')"
    title-key="training.builder.voiceSync"
    :line1="t('training.builder.voiceSyncHint')"
    line1-key="training.builder.voiceSyncHint"
    :icon="AudioLines"
    width="min(880px, 94vw)"
  >
    <div class="voice-sync">
      <div class="voice-sync__bar">
        <button
          type="button"
          class="mind-map-side-rail-btn mind-map-side-rail-btn--secondary"
          :disabled="!phrases.length"
          @click="play"
        >
          <Square
            v-if="elapsed !== null"
            :size="14"
            aria-hidden="true"
          />
          <Play
            v-else
            :size="14"
            aria-hidden="true"
          />
          <I18nText
            v-if="elapsed !== null"
            k="training.stop"
          />
          <I18nText
            v-else
            k="training.builder.voiceSyncPlay"
          />
        </button>
        <button
          type="button"
          class="mind-map-side-rail-btn mind-map-side-rail-btn--primary"
          :disabled="!phrases.length || !rows.length"
          @click="match"
        >
          <I18nText k="training.builder.voiceSyncMatch" />
        </button>
        <span class="voice-sync__clock">
          {{ clock((elapsed ?? 0) * 1000) }} / {{ clock(totalSeconds * 1000) }}
        </span>
        <audio
          v-if="step?.voice_url"
          ref="audioRef"
          :src="step.voice_url"
          preload="auto"
        />
      </div>
      <div class="voice-sync__cols">
        <section class="voice-sync__col">
          <h4 class="voice-sync__head"><I18nText k="training.builder.ribbonAnim" /></h4>
          <p
            v-if="!rows.length"
            class="voice-sync__empty"
          >
            <I18nText k="training.builder.voiceSyncNoAnim" />
          </p>
          <ol
            v-else
            class="voice-sync__list"
          >
            <li
              v-for="(row, order) in rows"
              :key="row.id"
              class="voice-sync__anim"
              :class="{ 'is-live': isLive(row), 'is-synced': row.cue !== null }"
            >
              <span class="voice-sync__order">{{ order + 1 }}</span>
              <span class="voice-sync__what">
                <span class="voice-sync__text">{{ row.label }}</span>
                <span class="voice-sync__meta">{{ row.effect }} · {{ clock(row.start) }}</span>
              </span>
              <TrainingStoneSelect
                class="voice-sync__select"
                :model-value="row.cue === null ? '' : String(row.cue)"
                :options="cueOptions"
                :aria-label="t('training.builder.voiceSyncWith')"
                :disabled="!phrases.length"
                @change="onCue(row.id, $event)"
              />
            </li>
          </ol>
        </section>
        <section class="voice-sync__col">
          <h4 class="voice-sync__head"><I18nText k="training.builder.voice" /></h4>
          <p
            v-if="!phrases.length"
            class="voice-sync__empty"
          >
            <I18nText k="training.builder.voiceSyncNoLine" />
          </p>
          <ol
            v-else
            class="voice-sync__list"
          >
            <li
              v-for="phrase in phrases"
              :key="phrase.index"
              class="voice-sync__phrase"
              :class="{ 'is-live': phrase.index === livePhrase }"
            >
              <span class="voice-sync__order">{{ phrase.index + 1 }}</span>
              <span class="voice-sync__time">{{ clock(phrase.start) }}</span>
              <span class="voice-sync__text">{{ phrase.text }}</span>
              <span
                v-for="label in rowsForPhrase(phrase.index)"
                :key="label"
                class="voice-sync__chip"
                >{{ label }}</span
              >
            </li>
          </ol>
        </section>
      </div>
    </div>
    <template #footer>
      <div class="swiss-glass-footer">
        <button
          type="button"
          class="mind-map-side-rail-btn mind-map-side-rail-btn--primary min-w-22"
          @click="emit('close')"
        >
          <Check
            :size="15"
            aria-hidden="true"
          />
          <I18nText k="training.builder.glassDone" />
        </button>
      </div>
    </template>
  </SwissGlassDialog>
</template>

<style scoped>
.voice-sync {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
}
.voice-sync__bar {
  display: flex;
  align-items: center;
  gap: 0.75rem;
}
.voice-sync__clock {
  color: #57534e;
  font-size: 0.8rem;
  font-variant-numeric: tabular-nums;
}
.voice-sync__cols {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 0.75rem;
}
.voice-sync__col {
  display: flex;
  min-width: 0;
  max-height: min(52vh, 28rem);
  flex-direction: column;
  border: 1px solid #e7e5e4;
  border-radius: 0.6rem;
  background: #fafaf9;
}
.voice-sync__head {
  margin: 0;
  padding: 0.5rem 0.75rem;
  border-bottom: 1px solid #e7e5e4;
  color: #44403c;
  font-size: 0.78rem;
  font-weight: 650;
}
.voice-sync__empty {
  margin: 0;
  padding: 1rem 0.75rem;
  color: #a8a29e;
  font-size: 0.78rem;
}
.voice-sync__list {
  margin: 0;
  padding: 0.35rem;
  overflow: auto;
  list-style: none;
}
.voice-sync__phrase,
.voice-sync__anim {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 0.4rem;
  padding: 0.4rem 0.5rem;
  border: 1px solid transparent;
  border-radius: 0.45rem;
  font-size: 0.8rem;
}
.voice-sync__anim {
  flex-wrap: nowrap;
}
.voice-sync__phrase.is-live,
.voice-sync__anim.is-live {
  border-color: #ca8a04;
  background: #fefce8;
}
.voice-sync__anim.is-synced .voice-sync__order {
  background: #1c1917;
  color: #fff;
}
.voice-sync__time {
  color: #78716c;
  font-size: 0.72rem;
  font-variant-numeric: tabular-nums;
}
.voice-sync__text {
  min-width: 0;
  flex: 1;
  color: #1c1917;
}
.voice-sync__chip {
  padding: 0.05rem 0.4rem;
  border-radius: 999px;
  background: #1c1917;
  color: #fff;
  font-size: 0.68rem;
}
.voice-sync__order {
  display: inline-grid;
  width: 1.3rem;
  height: 1.3rem;
  flex-shrink: 0;
  place-items: center;
  border-radius: 999px;
  background: #e7e5e4;
  color: #44403c;
  font-size: 0.7rem;
  font-weight: 650;
}
.voice-sync__what {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
}
.voice-sync__what .voice-sync__text {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.voice-sync__meta {
  color: #78716c;
  font-size: 0.7rem;
}
.voice-sync__select {
  width: 11rem;
  flex-shrink: 0;
}
</style>
