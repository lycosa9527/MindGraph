<script setup lang="ts">
/**
 * Glasses tab: the voice the glasses speak, and the subtitle on the glasses.
 * The slide voiceover is a different recording, edited on the media tab.
 */
import { ref } from 'vue'

import { onClickOutside } from '@vueuse/core'

import { ElButton } from 'element-plus'

import { Captions, ChevronDown } from '@lucide/vue'

import TrainingVoiceoverModal from '@/components/training/TrainingVoiceoverModal.vue'
import { resolveSubtitle } from '@/config/trainingSubtitles'
import { useTrainingBuilderStore } from '@/stores/trainingBuilder'
import type { TrainingSubtitle } from '@/types/training'
import { assignTrainingStepField } from '@/utils/trainingStepPatch'

const builder = useTrainingBuilderStore()
const menuRef = ref<HTMLElement | null>(null)
const menuOpen = ref(false)
const voiceKind = ref<'glasses-voice' | 'glasses-subtitle'>('glasses-voice')
const voiceOpen = ref(false)

onClickOutside(menuRef, () => {
  menuOpen.value = false
})

function openKind(kind: 'glasses-voice' | 'glasses-subtitle'): void {
  menuOpen.value = false
  voiceKind.value = kind
  voiceOpen.value = true
}

function onVoiceApply(value: {
  line: string
  rate: number
  voice: string
  asset: { id: string; url: string } | null
  subtitle: TrainingSubtitle
}): void {
  const current = builder.current
  if (!current) return
  assignTrainingStepField(current, 'glasses_line', value.line)
  if (voiceKind.value === 'glasses-subtitle') {
    assignTrainingStepField(current, 'subtitle', value.subtitle)
  } else {
    assignTrainingStepField(current, 'glasses_rate', value.rate)
    assignTrainingStepField(current, 'glasses_voice_name', value.voice)
    if (value.asset) {
      assignTrainingStepField(current, 'glasses_voice_asset_id', value.asset.id)
      assignTrainingStepField(current, 'glasses_voice_url', value.asset.url)
    }
  }
  builder.wake()
}
</script>

<template>
  <div class="builder-ribbon__tools">
    <div
      ref="menuRef"
      class="builder-toolbar__menu"
    >
      <ElButton
        size="small"
        class="admin-swiss-btn"
        @click="menuOpen = !menuOpen"
      >
        <Captions
          class="builder-ribbon__icon"
          aria-hidden="true"
        />
        <I18nText k="training.builder.glassMenu" />
        <ChevronDown
          class="builder-ribbon__icon"
          aria-hidden="true"
        />
      </ElButton>
      <div
        v-if="menuOpen"
        class="builder-toolbar__sheet glass-menu"
      >
        <button
          type="button"
          class="training-stone-menu__row"
          @click="openKind('glasses-voice')"
        >
          <I18nText k="training.builder.glassVoice" />
        </button>
        <button
          type="button"
          class="training-stone-menu__row"
          @click="openKind('glasses-subtitle')"
        >
          <I18nText k="training.builder.glassSubtitle" />
        </button>
      </div>
    </div>
    <TrainingVoiceoverModal
      :open="voiceOpen"
      :kind="voiceKind"
      :line="builder.current?.glasses_line || ''"
      :rate="builder.current?.glasses_rate || 1"
      :voice="builder.current?.glasses_voice_name || ''"
      :voice-url="builder.current?.glasses_voice_url || ''"
      :course-id="builder.courseId"
      :subtitle="resolveSubtitle(builder.current)"
      @close="voiceOpen = false"
      @apply="onVoiceApply"
    />
  </div>
</template>

<style scoped src="@/styles/admin-swiss-controls.css"></style>
<style scoped src="./trainingBuilderRibbon.css"></style>
<style scoped>
.glass-menu {
  display: flex;
  min-width: 11rem;
  flex-direction: column;
  padding: 0.3rem;
}
</style>
