<script setup lang="ts">
/**
 * Followers watch the same 16:9 slide as the teacher. The canvas is a detour.
 */
import { computed } from 'vue'
import { useRoute } from 'vue-router'

import TrainingInteractNameBox from '@/components/training/TrainingInteractNameBox.vue'
import TrainingPageLiveFrame from '@/components/training/TrainingPageLiveFrame.vue'
import TrainingStepMarks from '@/components/training/TrainingStepMarks.vue'
import TrainingVodPlayer from '@/components/training/TrainingVodPlayer.vue'
import { followerClassSlide } from '@/composables/training/applyTrainingSnapshot'
import { courseAssetUrl } from '@/composables/training/coursePackCache'
import { interactCanvasEditing } from '@/composables/training/trainingInteractCanvas'
import { slideBackgroundStyle } from '@/config/trainingSlideBackground'
import { useAuthStore } from '@/stores/auth'
import { useTrainingStore } from '@/stores/training'
import { isTrainingBuilderPath } from '@/utils/trainingClient'

const route = useRoute()
const auth = useAuthStore()
const training = useTrainingStore()

const step = computed(() =>
  followerClassSlide(training.snapshot, Number(auth.user?.id) || null, {
    builder: isTrainingBuilderPath(route.path),
    editing: interactCanvasEditing.value,
  })
)
const media = computed(
  () =>
    Boolean(step.value?.asset_url) && (step.value?.type === 'slide' || step.value?.type === 'video')
)
const marks = computed(() => step.value?.overlays || [])
const plainSlide = computed(() => step.value?.type === 'page' && !step.value.page_key)
const blankStyle = computed(() => slideBackgroundStyle(step.value))
</script>

<template>
  <div
    v-if="step"
    class="class-stage"
  >
    <div class="class-stage__frame">
      <img
        v-if="media && step.type === 'slide'"
        class="class-stage__media"
        :src="courseAssetUrl(step.asset_url)"
        alt=""
      />
      <video
        v-else-if="media && step.type === 'video'"
        class="class-stage__media"
        :src="courseAssetUrl(step.asset_url)"
        controls
      />
      <div
        v-else-if="plainSlide"
        class="class-stage__blank"
        :style="blankStyle"
      />
      <TrainingPageLiveFrame
        v-else
        :page-key="step.page_key"
        :diagram-type="step.diagram_type"
        :step="step"
      />
      <TrainingStepMarks
        :overlays="marks"
        :step="step"
        remote-roles
      />
      <TrainingVodPlayer
        v-if="step.vod_media_id"
        class="class-stage__vod"
        :media-id="step.vod_media_id"
        :autoplay="Boolean(step.vod_autoplay)"
        :width="step.vod_width"
        :height="step.vod_height"
        :step-key="String(training.snapshot.step_index ?? 0)"
        :can-next="false"
      />
      <TrainingInteractNameBox
        :step="step"
        role="student"
      />
    </div>
  </div>
</template>

<style scoped>
.class-stage {
  position: fixed;
  inset: 0;
  z-index: 40;
  display: grid;
  place-items: center;
  background: #0c0a09;
}
.class-stage__frame {
  position: relative;
  width: min(100vw, calc(100vh * 16 / 9));
  aspect-ratio: 16 / 9;
  overflow: hidden;
  background: #fff;
}
.class-stage__media {
  width: 100%;
  height: 100%;
  object-fit: contain;
  background: #111827;
}
.class-stage__blank {
  width: 100%;
  height: 100%;
  background: #fff;
}
.class-stage__vod {
  position: absolute;
  left: 0.75rem;
  bottom: 0.75rem;
  z-index: 6;
}
.class-stage__frame :deep(.canvas-preview__zoom),
.class-stage__frame :deep(.live-shell__side),
.class-stage__frame :deep(.live-shell__expand) {
  display: none;
}
</style>
