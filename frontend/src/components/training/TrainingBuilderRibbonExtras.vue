<script setup lang="ts">
import TrainingBuilderAudioField from '@/components/training/TrainingBuilderAudioField.vue'
import TrainingBuilderGlassBar from '@/components/training/TrainingBuilderGlassBar.vue'
import TrainingBuilderVodPicker from '@/components/training/TrainingBuilderVodPicker.vue'
import TrainingInteractBar from '@/components/training/TrainingInteractBar.vue'
import type { BuilderRibbonTab } from '@/config/trainingBuilderRibbon'
import type { TrainingCourseStep } from '@/types/training'

defineProps<{
  step: TrainingCourseStep
  tab: BuilderRibbonTab
  showVod: boolean
}>()

defineEmits<{
  awake: []
  video: [id: string | null]
  autoplay: [value: boolean]
}>()
</script>

<template>
  <div
    v-show="tab === 'media'"
    class="builder-ribbon__pane"
  >
    <section class="builder-ribbon__group">
      <div class="builder-ribbon__tools">
        <TrainingBuilderAudioField kind="voice" />
        <TrainingBuilderAudioField kind="music" />
      </div>
    </section>
    <section
      v-if="showVod"
      class="builder-ribbon__group"
    >
      <div class="builder-ribbon__tools">
        <TrainingBuilderVodPicker
          :step="step"
          @video="$emit('video', $event)"
          @autoplay="$emit('autoplay', $event)"
        />
      </div>
    </section>
  </div>
  <div
    v-show="tab === 'interact'"
    class="builder-ribbon__pane"
  >
    <section class="builder-ribbon__group">
      <div class="builder-ribbon__tools">
        <TrainingInteractBar
          :step="step"
          @awake="$emit('awake')"
        />
      </div>
    </section>
  </div>
  <div
    v-show="tab === 'glass'"
    class="builder-ribbon__pane"
  >
    <section class="builder-ribbon__group">
      <div class="builder-ribbon__tools">
        <TrainingBuilderGlassBar />
      </div>
    </section>
  </div>
</template>

<style scoped src="./trainingBuilderRibbon.css"></style>
