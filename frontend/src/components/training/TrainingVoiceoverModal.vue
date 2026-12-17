<script setup lang="ts">
/**
 * Slide or glasses voiceover: line, voice, speed, then a DashScope reading.
 */
import { computed, onUnmounted, ref, watch } from 'vue'

import { Check, Mic, Sparkles, X } from '@lucide/vue'

import boardPlate from '@/assets/training/voice-plates/board.svg'
import duskPlate from '@/assets/training/voice-plates/dusk.svg'
import hallPlate from '@/assets/training/voice-plates/hall.svg'
import meadowPlate from '@/assets/training/voice-plates/meadow.svg'
import SwissGlassDialog from '@/components/common/SwissGlassDialog.vue'
import TrainingStoneSelect from '@/components/training/TrainingStoneSelect.vue'
import TrainingSubtitleCaption from '@/components/training/TrainingSubtitleCaption.vue'
import TrainingSubtitleFields from '@/components/training/TrainingSubtitleFields.vue'
import { useLanguage } from '@/composables'
import { useNotifications } from '@/composables/core/useNotifications'
import { uploadTrainingFile } from '@/composables/training/uploadTrainingFile'
import {
  TRAINING_SUBTITLE_DEFAULT,
  subtitlePhraseAt,
  subtitlePhrases,
} from '@/config/trainingSubtitles'
import { COURSE_VOICES, COURSE_VOICE_DEFAULT } from '@/config/trainingVoices'
import type { TrainingSubtitle } from '@/types/training'
import { apiRequest } from '@/utils/apiClient'

const props = withDefaults(
  defineProps<{
    open: boolean
    /** Slide voiceover, glasses voiceover, or glasses subtitle styling. */
    kind?: 'slide' | 'glasses-voice' | 'glasses-subtitle'
    line: string
    rate: number
    voice: string
    voiceUrl: string
    courseId: string
    subtitle: TrainingSubtitle
  }>(),
  { kind: 'glasses-voice' }
)

const emit = defineEmits<{
  close: []
  apply: [
    value: {
      line: string
      rate: number
      voice: string
      asset: { id: string; url: string } | null
      subtitle: TrainingSubtitle
      clear: boolean
    },
  ]
}>()

const { t } = useLanguage()
const notify = useNotifications()
const speaks = computed(() => props.kind !== 'glasses-subtitle')
const showsSubtitle = computed(() => props.kind === 'slide' || props.kind === 'glasses-subtitle')
const dialogWidth = computed(() => (showsSubtitle.value ? 'min(56rem, 94vw)' : 'min(440px, 92vw)'))
const titleKey = computed(() => {
  if (props.kind === 'slide') return 'training.builder.voice'
  if (props.kind === 'glasses-subtitle') return 'training.builder.glassSubtitle'
  return 'training.builder.glassVoice'
})
const ribbonKey = computed(() =>
  props.kind === 'slide' ? 'training.builder.ribbonMedia' : 'training.builder.ribbonGlass'
)
const visible = computed({
  get: () => props.open,
  set: (value: boolean) => {
    if (!value) emit('close')
  },
})
const draft = ref('')
const speed = ref(1)
const speaker = ref(COURSE_VOICE_DEFAULT)
const voiceOptions = computed(() => {
  const rows = COURSE_VOICES.map((item) => ({
    value: item.id,
    label: `${item.name} · ${item.id}`,
  }))
  const current = speaker.value
  if (current && !rows.some((item) => item.value === current)) {
    rows.unshift({ value: current, label: current })
  }
  return rows
})
const busy = ref(false)
const saving = ref(false)
const preview = ref('')
const pending = ref<Blob | null>(null)
const cleared = ref(false)
const subtitleDraft = ref<TrainingSubtitle>({ ...TRAINING_SUBTITLE_DEFAULT })
const heardAt = ref<number | null>(null)
const heardLength = ref<number | null>(null)
const plates = [
  { id: 'hall', src: hallPlate },
  { id: 'meadow', src: meadowPlate },
  { id: 'dusk', src: duskPlate },
  { id: 'board', src: boardPlate },
]
const plate = ref(0)
const currentPlate = computed(() => plates[plate.value] ?? plates[0])
const phrases = computed(() => subtitlePhrases(draft.value))
const sample = computed(() => {
  if (heardAt.value !== null && heardLength.value) {
    return subtitlePhraseAt(phrases.value, heardAt.value, heardLength.value)
  }
  return phrases.value[0] || t('training.builder.subtitleSample')
})
let ownedUrl = ''

function revoke(): void {
  if (!ownedUrl) return
  URL.revokeObjectURL(ownedUrl)
  ownedUrl = ''
}

function reset(): void {
  draft.value = props.line
  speed.value = props.rate || 1
  speaker.value = props.voice.trim() || COURSE_VOICE_DEFAULT
  subtitleDraft.value = { ...props.subtitle }
  heardAt.value = null
  pending.value = null
  cleared.value = false
  revoke()
  preview.value = props.voiceUrl
}

watch(
  () => props.open,
  (on) => {
    if (on) reset()
  }
)

function onDraft(event: Event): void {
  const target = event.target
  if (!(target instanceof HTMLTextAreaElement)) return
  draft.value = target.value
  pending.value = null
  revoke()
  preview.value = cleared.value ? '' : props.voiceUrl
}

function forgetRecording(): void {
  pending.value = null
  revoke()
  preview.value = cleared.value ? '' : props.voiceUrl
}

function onSpeed(event: Event): void {
  const target = event.target
  if (!(target instanceof HTMLInputElement)) return
  const number = Number(target.value)
  if (!Number.isFinite(number)) return
  speed.value = number
  forgetRecording()
}

function onSpeedBlur(): void {
  const clamped = Math.round(Math.min(1.6, Math.max(0.6, speed.value)) * 10) / 10
  if (clamped === speed.value) return
  speed.value = clamped
  forgetRecording()
}

function onVoice(value: string): void {
  speaker.value = value
  forgetRecording()
}

async function generate(): Promise<void> {
  const text = draft.value.trim()
  if (!text || busy.value) return
  busy.value = true
  try {
    const response = await apiRequest('/api/training/voiceover', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text, rate: speed.value, voice: speaker.value }),
    })
    if (!response.ok) throw new Error('tts')
    const blob = await response.blob()
    pending.value = blob
    cleared.value = false
    revoke()
    ownedUrl = URL.createObjectURL(blob)
    preview.value = ownedUrl
  } catch {
    notify.errorKey('training.builder.glassVoiceFailed')
  } finally {
    busy.value = false
  }
}

async function apply(): Promise<void> {
  if (saving.value) return
  saving.value = true
  try {
    let asset: { id: string; url: string } | null = null
    if (pending.value) {
      const file = new File([pending.value], 'voiceover.mp3', { type: 'audio/mpeg' })
      asset = await uploadTrainingFile(props.courseId, 'voice', file)
    }
    emit('apply', {
      line: draft.value.trim(),
      rate: speed.value,
      voice: speaker.value,
      asset,
      subtitle: { ...subtitleDraft.value },
      clear: cleared.value,
    })
    emit('close')
  } catch {
    notify.errorKey('training.builder.uploadFailed')
  } finally {
    saving.value = false
  }
}

function onFile(event: Event): void {
  const input = event.target
  if (!(input instanceof HTMLInputElement)) return
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  pending.value = file
  cleared.value = false
  revoke()
  ownedUrl = URL.createObjectURL(file)
  preview.value = ownedUrl
}

function removeRecording(): void {
  pending.value = null
  cleared.value = true
  revoke()
  preview.value = ''
  heardAt.value = null
}

function onHeard(event: Event): void {
  const target = event.target
  if (!(target instanceof HTMLAudioElement)) return
  heardLength.value = Number.isFinite(target.duration) ? target.duration : null
  heardAt.value = target.paused || target.ended ? null : target.currentTime
}

onUnmounted(revoke)
</script>

<template>
  <SwissGlassDialog
    v-model="visible"
    :ribbon="t(ribbonKey)"
    :ribbon-key="ribbonKey"
    :title="t(titleKey)"
    :title-key="titleKey"
    :line1="t('training.builder.voiceHint')"
    line1-key="training.builder.voiceHint"
    :icon="Mic"
    :width="dialogWidth"
  >
    <div
      class="voice-modal"
      :class="{ 'voice-modal--split': showsSubtitle }"
    >
      <div class="voice-modal__main swiss-glass-stack">
        <label class="swiss-glass-field">
          <span class="swiss-glass-field__kicker">
            <I18nText k="training.builder.glassLine" />
          </span>
          <textarea
            class="swiss-glass-field__input"
            maxlength="400"
            rows="4"
            :value="draft"
            @input="onDraft"
          />
        </label>
        <div
          v-if="speaks"
          class="voice-modal__pair"
        >
          <label class="swiss-glass-field">
            <span class="swiss-glass-field__kicker">
              <I18nText k="training.builder.voicePick" />
            </span>
            <TrainingStoneSelect
              :model-value="speaker"
              :options="voiceOptions"
              :aria-label="t('training.builder.voicePick')"
              @update:model-value="onVoice"
            />
          </label>
          <label class="swiss-glass-field">
            <span class="swiss-glass-field__kicker">
              <I18nText k="training.builder.glassSpeed" />
            </span>
            <input
              class="voice-modal__number"
              type="number"
              min="0.6"
              max="1.6"
              step="0.1"
              :value="speed"
              :aria-label="t('training.builder.glassSpeed')"
              @input="onSpeed"
              @blur="onSpeedBlur"
            />
          </label>
        </div>
        <div
          v-if="speaks"
          class="voice-modal__actions"
        >
          <button
            type="button"
            class="mind-map-side-rail-btn mind-map-side-rail-btn--secondary"
            :disabled="busy || !draft.trim() || !courseId"
            @click="generate"
          >
            <Sparkles
              :size="15"
              aria-hidden="true"
            />
            <I18nText k="training.builder.glassGenerate" />
          </button>
          <label
            v-if="kind === 'slide'"
            class="mind-map-side-rail-btn mind-map-side-rail-btn--secondary voice-modal__file"
          >
            <I18nText k="training.builder.upload" />
            <input
              type="file"
              accept="audio/mpeg,audio/mp4,audio/wav,audio/webm,.mp3,.m4a,.wav,.webm"
              :disabled="!courseId"
              @change="onFile"
            />
          </label>
          <button
            v-if="kind === 'slide' && preview"
            type="button"
            class="mind-map-side-rail-btn mind-map-side-rail-btn--secondary"
            @click="removeRecording"
          >
            <I18nText k="training.builder.voiceRemove" />
          </button>
        </div>
        <audio
          v-if="speaks && preview"
          class="voice-modal__play"
          :src="preview"
          controls
          preload="none"
          @timeupdate="onHeard"
          @pause="onHeard"
          @ended="onHeard"
        />
        <div
          v-if="showsSubtitle"
          class="swiss-glass-field"
        >
          <span class="swiss-glass-field__kicker">
            <I18nText k="training.builder.subtitle" />
          </span>
          <TrainingSubtitleFields v-model="subtitleDraft" />
        </div>
        <p
          v-if="speaks && !courseId"
          class="swiss-glass-error"
        >
          <I18nText k="training.builder.glassNeedSave" />
        </p>
      </div>
      <figure
        v-if="showsSubtitle"
        class="voice-modal__preview"
      >
        <div class="voice-modal__stage">
          <img
            class="voice-modal__photo"
            :src="currentPlate.src"
            alt=""
          />
          <TrainingSubtitleCaption
            v-if="subtitleDraft.show"
            :text="sample"
            :subtitle="subtitleDraft"
          />
        </div>
        <div
          class="voice-modal__plates"
          role="radiogroup"
          :aria-label="t('training.builder.subtitlePlate')"
        >
          <button
            v-for="(item, index) in plates"
            :key="item.id"
            type="button"
            class="voice-modal__pick"
            :class="{ 'is-on': plate === index }"
            role="radio"
            :aria-checked="plate === index"
            :aria-label="`${t('training.builder.subtitlePlate')} ${index + 1}`"
            @click="plate = index"
          >
            <img
              :src="item.src"
              alt=""
            />
          </button>
        </div>
      </figure>
    </div>
    <template #footer>
      <div class="swiss-glass-footer">
        <button
          type="button"
          class="mind-map-side-rail-btn mind-map-side-rail-btn--secondary min-w-22"
          @click="emit('close')"
        >
          <X
            :size="15"
            aria-hidden="true"
          />
          <I18nText k="common.cancel" />
        </button>
        <button
          type="button"
          class="mind-map-side-rail-btn mind-map-side-rail-btn--primary min-w-22"
          :disabled="
            saving || (Boolean(pending) && !courseId) || (kind !== 'slide' && speaks && !courseId)
          "
          @click="apply"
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
.voice-modal--split {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(18rem, 24rem);
  gap: 1.15rem;
  align-items: start;
}
.voice-modal__preview {
  margin: 0;
}
.voice-modal__stage {
  position: relative;
  aspect-ratio: 16 / 9;
  overflow: hidden;
  border: 1px solid #e7e5e4;
  border-radius: 10px;
  background: #1c1917;
}
.voice-modal__photo {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.voice-modal__plates {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 0.4rem;
  margin-top: 0.5rem;
}
.voice-modal__pick {
  aspect-ratio: 16 / 9;
  overflow: hidden;
  padding: 0;
  border: 2px solid transparent;
  border-radius: 6px;
  background: #fff;
  cursor: pointer;
}
.voice-modal__pick img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.voice-modal__pick.is-on {
  border-color: #1c1917;
}
.voice-modal__pair {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 5.5rem;
  gap: 0.75rem;
  align-items: end;
}
.voice-modal__number {
  width: 100%;
  height: 1.85rem;
  box-sizing: border-box;
  border: 0;
  border-radius: 6px;
  padding: 0 0.45rem;
  background: #fff;
  box-shadow: 0 0 0 1px #e7e5e4 inset;
  color: #1c1917;
  font-size: 12px;
}
.voice-modal__number:hover {
  box-shadow: 0 0 0 1px #d6d3d1 inset;
}
.voice-modal__number:focus {
  outline: none;
  box-shadow: 0 0 0 1px #78716c inset;
}
.voice-modal__actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.5rem;
}
.voice-modal__play {
  width: 100%;
  height: 2rem;
}
@media (max-width: 720px) {
  .voice-modal--split {
    grid-template-columns: minmax(0, 1fr);
  }
  .voice-modal__preview {
    order: 2;
  }
}
.voice-modal__file {
  position: relative;
  cursor: pointer;
}
.voice-modal__file input {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}
</style>
