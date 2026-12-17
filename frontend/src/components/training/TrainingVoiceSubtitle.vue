<script setup lang="ts">
/**
 * Live subtitles for one slide. Shows nothing until a voiceover run starts for `runKey`.
 */
import { computed, onUnmounted, ref, watch } from 'vue'

import TrainingSubtitleCaption from '@/components/training/TrainingSubtitleCaption.vue'
import { courseAssetUrl } from '@/composables/training/coursePackCache'
import {
  type VoiceChannel,
  slideVoiceSubtitleRun,
  stopVoiceSubtitle,
  voiceRecordingSeconds,
  voiceSubtitleRun,
} from '@/composables/training/voiceSubtitleClock'
import {
  estimateSpeechSeconds,
  resolveSubtitle,
  resolveVoiceSubtitle,
  subtitlePhraseAt,
  subtitlePhrases,
} from '@/config/trainingSubtitles'
import type { TrainingCourseStep } from '@/types/training'

const TICK_MS = 150

const props = withDefaults(
  defineProps<{
    step: TrainingCourseStep
    runKey: string
    /** Slide voiceover on this computer, or the line the glasses speak. */
    source?: 'slide' | 'glasses'
  }>(),
  { source: 'glasses' }
)

const style = computed(() =>
  props.source === 'slide' ? resolveVoiceSubtitle(props.step) : resolveSubtitle(props.step)
)
const line = computed(
  () => (props.source === 'slide' ? props.step.voice_line : props.step.glasses_line) || ''
)
const recording = computed(() =>
  props.source === 'slide' ? props.step.voice_url : props.step.glasses_voice_url
)
const rate = computed(
  () => (props.source === 'slide' ? props.step.voice_rate : props.step.glasses_rate) || 1
)
const phrases = computed(() => subtitlePhrases(line.value.trim()))
const channel = computed<VoiceChannel>(() => (props.source === 'slide' ? 'slide' : 'glasses'))
const text = ref('')
let timer = 0

function activeRun() {
  return channel.value === 'slide' ? slideVoiceSubtitleRun.value : voiceSubtitleRun.value
}

function halt(): void {
  window.clearInterval(timer)
  timer = 0
  text.value = ''
}

watch(
  () => {
    const run = activeRun()
    const allowed = props.source === 'slide' || style.value.show
    return run && run.key === props.runKey && allowed && line.value.trim() ? run : null
  },
  async (run) => {
    halt()
    if (!run) return
    const recorded = await voiceRecordingSeconds(courseAssetUrl(recording.value))
    if (activeRun() !== run) return
    const total = recorded ?? estimateSpeechSeconds(line.value.trim(), rate.value)
    const tick = (): void => {
      const elapsed = (performance.now() - run.startedAt) / 1000
      if (elapsed >= total) {
        halt()
        stopVoiceSubtitle(run.key, channel.value)
        return
      }
      text.value = subtitlePhraseAt(phrases.value, elapsed, total)
    }
    tick()
    if (text.value) timer = window.setInterval(tick, TICK_MS)
  },
  { immediate: true }
)

onUnmounted(halt)
</script>

<template>
  <TrainingSubtitleCaption
    v-if="text"
    :text="text"
    :subtitle="style"
  />
</template>
