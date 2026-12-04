<script setup lang="ts">
/**
 * Animation tab: entrances are set up in the pane, then matched to the slide voiceover.
 */
import { computed, ref } from 'vue'

import { ElButton } from 'element-plus'

import { AudioLines } from '@lucide/vue'

import TrainingVoiceSyncModal from '@/components/training/TrainingVoiceSyncModal.vue'
import { useLanguage } from '@/composables'
import { builderDiagramNodes, isBoundToStep } from '@/composables/training/builderDiagramBridge'
import { animEntries } from '@/config/trainingElementAnims'
import { useTrainingBuilderStore } from '@/stores/trainingBuilder'

const { t } = useLanguage()
const builder = useTrainingBuilderStore()
const syncOpen = ref(false)

const hasAnims = computed(() => {
  const step = builder.current
  return Boolean(step && animEntries(step).length)
})
const syncNodes = computed(() => {
  const step = builder.current
  return step && isBoundToStep(step) ? builderDiagramNodes.value : []
})
</script>

<template>
  <ElButton
    size="small"
    class="admin-swiss-btn"
    :disabled="!hasAnims"
    :title="hasAnims ? t('training.builder.voiceSync') : t('training.builder.voiceSyncNoAnim')"
    @click="syncOpen = true"
  >
    <AudioLines
      class="builder-ribbon__icon"
      aria-hidden="true"
    />
    <I18nText k="training.builder.voiceSyncShort" />
  </ElButton>
  <TrainingVoiceSyncModal
    :open="syncOpen"
    :step="builder.current"
    :nodes="syncNodes"
    @close="syncOpen = false"
    @changed="builder.wake()"
  />
</template>

<style scoped src="@/styles/admin-swiss-controls.css"></style>
<style scoped src="./trainingBuilderRibbon.css"></style>
