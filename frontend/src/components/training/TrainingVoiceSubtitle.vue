<script setup lang="ts">
/**
 * Live subtitles for one slide. Shows nothing until a voiceover run starts for `runKey`.
 */
import { computed, onUnmounted, ref, watch } from 'vue'

import TrainingSubtitleCaption from '@/components/training/TrainingSubtitleCaption.vue'
import {
  stopVoiceSubtitle,
  voiceRecordingSeconds,
  voiceSubtitleRun,
} from '@/composables/training/voiceSubtitleClock'
import {
  estimateSpeechSeconds,
  resolveSubtitle,
  subtitlePhraseAt,
  subtitlePhrases,
} from '@/config/trainingSubtitles'
import type { TrainingCourseStep } from '@/types/training'

const TICK_MS = 150

const props = defineProps<{
  step: TrainingCourseStep
  runKey: string
}>()

const style = computed(() => resolveSubtitle(props.step))
const line = computed(() => (props.step.glasses_line || '').trim())
const phrases = computed(() => subtitlePhrases(line.value))
const text = ref('')
let timer = 0

function halt(): void {
  window.clearInterval(timer)
  timer = 0
  text.value = ''
}

watch(
  () => {
    const run = voiceSubtitleRun.value
    return run && run.key === props.runKey && style.value.show && line.value ? run : null
  },
  async (run) => {
    halt()
    if (!run) return
    const recorded = await voiceRecordingSeconds(props.step.voice_url)
    if (voiceSubtitleRun.value !== run) return
    const total = recorded ?? estimateSpeechSeconds(line.value, props.step.glasses_rate || 1)
    const tick = (): void => {
      const elapsed = (performance.now() - run.startedAt) / 1000
      if (elapsed >= total) {
        halt()
        stopVoiceSubtitle(run.key)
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
