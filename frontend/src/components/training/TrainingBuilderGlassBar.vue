<script setup lang="ts">
/**
 * Glasses tab: the slide's voiceover, and syncing entrances to its subtitles.
 * Entrances themselves are set in the animation pane.
 */
import { computed, ref } from 'vue'

import { ElButton } from 'element-plus'

import { AudioLines, Mic } from '@lucide/vue'

import TrainingVoiceSyncModal from '@/components/training/TrainingVoiceSyncModal.vue'
import TrainingVoiceoverModal from '@/components/training/TrainingVoiceoverModal.vue'
import { useLanguage } from '@/composables'
import { builderDiagramNodes, isBoundToStep } from '@/composables/training/builderDiagramBridge'
import { voiceRecordingSeconds } from '@/composables/training/voiceSubtitleClock'
import { retimeAnimSync, voicePhrases } from '@/config/trainingAnimSync'
import { estimateSpeechSeconds, resolveSubtitle } from '@/config/trainingSubtitles'
import { useTrainingBuilderStore } from '@/stores/trainingBuilder'
import type { TrainingCourseStep, TrainingSubtitle } from '@/types/training'
import { assignTrainingStepField } from '@/utils/trainingStepPatch'

const { t } = useLanguage()
const builder = useTrainingBuilderStore()
const voiceOpen = ref(false)
const syncOpen = ref(false)

const hasLine = computed(() => Boolean((builder.current?.glasses_line || '').trim()))
const syncNodes = computed(() => {
  const step = builder.current
  return step && isBoundToStep(step) ? builderDiagramNodes.value : []
})

async function retime(step: TrainingCourseStep): Promise<void> {
  const line = (step.glasses_line || '').trim()
  const recorded = await voiceRecordingSeconds(step.voice_url)
  const total = recorded ?? estimateSpeechSeconds(line, step.glasses_rate || 1)
  if (retimeAnimSync(step, voicePhrases(line, total))) builder.wake()
}

function onVoiceApply(value: {
  line: string
  rate: number
  asset: { id: string; url: string } | null
  subtitle: TrainingSubtitle
}): void {
  const current = builder.current
  if (!current) return
  assignTrainingStepField(current, 'glasses_line', value.line)
  assignTrainingStepField(current, 'glasses_rate', value.rate)
  assignTrainingStepField(current, 'subtitle', value.subtitle)
  if (value.asset) {
    assignTrainingStepField(current, 'voice_asset_id', value.asset.id)
    assignTrainingStepField(current, 'voice_url', value.asset.url)
  }
  builder.wake()
  void retime(current)
}
</script>

<template>
  <div class="builder-ribbon__tools">
    <ElButton
      size="small"
      class="admin-swiss-btn"
      @click="voiceOpen = true"
    >
      <Mic
        class="builder-ribbon__icon"
        aria-hidden="true"
      />
      <I18nText k="training.builder.glassVoiceover" />
    </ElButton>
    <ElButton
      size="small"
      class="admin-swiss-btn"
      :disabled="!hasLine"
      :title="hasLine ? t('training.builder.voiceSync') : t('training.builder.voiceSyncNoLine')"
      @click="syncOpen = true"
    >
      <AudioLines
        class="builder-ribbon__icon"
        aria-hidden="true"
      />
      <I18nText k="training.builder.voiceSyncShort" />
    </ElButton>
    <TrainingVoiceoverModal
      :open="voiceOpen"
      :line="builder.current?.glasses_line || ''"
      :rate="builder.current?.glasses_rate || 1"
      :voice-url="builder.current?.voice_url || ''"
      :course-id="builder.courseId"
      :subtitle="resolveSubtitle(builder.current)"
      @close="voiceOpen = false"
      @apply="onVoiceApply"
    />
    <TrainingVoiceSyncModal
      :open="syncOpen"
      :step="builder.current"
      :nodes="syncNodes"
      @close="syncOpen = false"
      @changed="builder.wake()"
    />
  </div>
</template>

<style scoped src="@/styles/admin-swiss-controls.css"></style>
<style scoped src="./trainingBuilderRibbon.css"></style>
