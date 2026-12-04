<script setup lang="ts">
/**
 * Media tab: one button opens the video library for this slide.
 */
import { ref } from 'vue'

import { ElButton } from 'element-plus'

import { Video } from '@lucide/vue'

import TrainingVodLibraryModal from '@/components/training/TrainingVodLibraryModal.vue'
import type { TrainingCourseStep } from '@/types/training'

defineProps<{
  step: TrainingCourseStep
}>()

const emit = defineEmits<{
  video: [id: string | null]
  autoplay: [value: boolean]
}>()

const open = ref(false)

function onApply(value: { id: string | null; autoplay: boolean }): void {
  emit('video', value.id)
  emit('autoplay', value.autoplay)
  open.value = false
}
</script>

<template>
  <ElButton
    size="small"
    class="admin-swiss-btn"
    :class="{ 'is-on': Boolean(step.vod_media_id) }"
    @click="open = true"
  >
    <Video
      class="builder-ribbon__icon"
      aria-hidden="true"
    />
    <I18nText k="training.builder.vodLibrary" />
  </ElButton>
  <TrainingVodLibraryModal
    :open="open"
    :media-id="step.vod_media_id || ''"
    :autoplay="Boolean(step.vod_autoplay)"
    @close="open = false"
    @apply="onApply"
  />
</template>

<style scoped src="@/styles/admin-swiss-controls.css"></style>
<style scoped src="./trainingBuilderRibbon.css"></style>
