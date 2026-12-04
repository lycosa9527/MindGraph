<script setup lang="ts">
/**
 * Media tab: one button opens the slide voiceover, and music stays a file.
 */
import { ref } from 'vue'

import { ElButton } from 'element-plus'

import { Mic, Music } from '@lucide/vue'

import TrainingVoiceoverModal from '@/components/training/TrainingVoiceoverModal.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { useNotifications } from '@/composables/core/useNotifications'
import { uploadTrainingFile } from '@/composables/training/uploadTrainingFile'
import { voiceRecordingSeconds } from '@/composables/training/voiceSubtitleClock'
import { retimeAnimSync, voicePhrases } from '@/config/trainingAnimSync'
import { estimateSpeechSeconds, resolveVoiceSubtitle } from '@/config/trainingSubtitles'
import { useTrainingBuilderStore } from '@/stores/trainingBuilder'
import type { TrainingCourseStep, TrainingSubtitle } from '@/types/training'
import { assignTrainingStepField } from '@/utils/trainingStepPatch'

const props = defineProps<{
  kind: 'voice' | 'music'
}>()

const { t } = useLanguage()
const notify = useNotifications()
const builder = useTrainingBuilderStore()
const busy = ref(false)
const voiceOpen = ref(false)

const accept = 'audio/mpeg,audio/mp4,audio/wav,audio/webm,.mp3,.m4a,.wav,.webm'

function url(): string {
  const step = builder.current
  if (!step || props.kind !== 'music') return ''
  return step.music_url || ''
}

function clear(): void {
  const step = builder.current
  if (!step) return
  builder.wake()
  step.music_asset_id = null
  step.music_url = null
}

async function onFile(event: Event): Promise<void> {
  const input = event.target
  if (!(input instanceof HTMLInputElement)) return
  const file = input.files?.[0]
  input.value = ''
  if (!file || !builder.courseId || props.kind !== 'music') return
  busy.value = true
  builder.wake()
  try {
    const uploaded = await uploadTrainingFile(builder.courseId, 'music', file)
    const step = builder.current
    if (!step) return
    step.music_asset_id = uploaded.id
    step.music_url = uploaded.url
  } catch {
    notify.errorKey('training.builder.uploadFailed')
  } finally {
    busy.value = false
  }
}

function onSlideVoice(value: {
  line: string
  rate: number
  voice: string
  asset: { id: string; url: string } | null
  subtitle: TrainingSubtitle
  clear: boolean
}): void {
  const step = builder.current
  if (!step) return
  assignTrainingStepField(step, 'voice_line', value.line)
  assignTrainingStepField(step, 'voice_rate', value.rate)
  assignTrainingStepField(step, 'voice_name', value.voice)
  assignTrainingStepField(step, 'voice_subtitle', value.subtitle)
  if (value.clear) {
    assignTrainingStepField(step, 'voice_asset_id', null)
    assignTrainingStepField(step, 'voice_url', null)
  } else if (value.asset) {
    assignTrainingStepField(step, 'voice_asset_id', value.asset.id)
    assignTrainingStepField(step, 'voice_url', value.asset.url)
  }
  builder.wake()
  void retime(step)
}

async function retime(step: TrainingCourseStep): Promise<void> {
  const line = (step.voice_line || '').trim()
  const recorded = await voiceRecordingSeconds(step.voice_url)
  const total = recorded ?? estimateSpeechSeconds(line, step.voice_rate || 1)
  if (retimeAnimSync(step, voicePhrases(line, total))) builder.wake()
}
</script>

<template>
  <ElButton
    v-if="kind === 'voice'"
    size="small"
    class="admin-swiss-btn"
    @click="voiceOpen = true"
  >
    <Mic
      class="builder-ribbon__icon"
      aria-hidden="true"
    />
    <I18nText k="training.builder.voice" />
  </ElButton>
  <label
    v-else
    class="slide-audio"
  >
    <Music
      :size="15"
      aria-hidden="true"
    />
    <span class="slide-audio__label"><I18nText k="training.builder.music" /></span>
    <input
      type="file"
      :accept="accept"
      :disabled="busy"
      :aria-label="t('training.builder.music')"
      @change="onFile"
    />
    <audio
      v-if="url()"
      class="slide-audio__play"
      :src="url()"
      controls
      preload="none"
    />
    <button
      v-if="url()"
      type="button"
      class="slide-audio__remove"
      :aria-label="t('training.builder.musicRemove')"
      @click.prevent="clear"
    >
      <I18nText k="training.builder.musicRemove" />
    </button>
  </label>
  <TrainingVoiceoverModal
    v-if="kind === 'voice'"
    :open="voiceOpen"
    kind="slide"
    :line="builder.current?.voice_line || ''"
    :rate="builder.current?.voice_rate || 1"
    :voice="builder.current?.voice_name || ''"
    :voice-url="builder.current?.voice_url || ''"
    :course-id="builder.courseId"
    :subtitle="resolveVoiceSubtitle(builder.current)"
    @close="voiceOpen = false"
    @apply="onSlideVoice"
  />
</template>

<style scoped src="@/styles/admin-swiss-controls.css"></style>
<style scoped src="./trainingBuilderRibbon.css"></style>
<style scoped>
.slide-audio__play {
  width: 9.5rem;
  height: 1.7rem;
}
.slide-audio__remove {
  border: 0;
  background: transparent;
  color: #78716c;
  cursor: pointer;
  font-size: 0.72rem;
}
</style>
