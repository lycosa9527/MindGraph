<script setup lang="ts">
import { computed, watch } from 'vue'
import { useRoute } from 'vue-router'

import TrainingStepMarks from '@/components/training/TrainingStepMarks.vue'
import TrainingVodPlayer from '@/components/training/TrainingVodPlayer.vue'
import TrainingVoiceSubtitle from '@/components/training/TrainingVoiceSubtitle.vue'
import {
  followerClassSlide,
  liveLessonCoversMedia,
  liveLessonStep,
} from '@/composables/training/applyTrainingSnapshot'
import { courseAssetUrl } from '@/composables/training/coursePackCache'
import {
  nodeVodId,
  overlaysForReadNode,
  readFocusNodeId,
} from '@/composables/training/trainingInteract'
import { interactCanvasEditing } from '@/composables/training/trainingInteractCanvas'
import {
  startVoiceSubtitle,
  stopVoiceSubtitle,
  voiceSubtitleKey,
} from '@/composables/training/voiceSubtitleClock'
import { useAuthStore } from '@/stores/auth'
import { useTrainingStore } from '@/stores/training'
import {
  isTrainingBuilderPath,
  shouldHideTrainingDesktopChrome,
  shouldSkipTrainingFollow,
} from '@/utils/trainingClient'

const route = useRoute()
const auth = useAuthStore()
const training = useTrainingStore()

const liveStep = computed(() =>
  liveLessonStep(training.snapshot, {
    skip: shouldSkipTrainingFollow() || shouldHideTrainingDesktopChrome(route.path),
    trainingRoute: route.path.startsWith('/training/builder'),
  })
)
const coverMedia = computed(() => liveLessonCoversMedia(liveStep.value))
const focusNodeId = computed(() => (liveStep.value ? readFocusNodeId(liveStep.value) : null))
const marks = computed(() =>
  liveStep.value ? overlaysForReadNode(liveStep.value.overlays || [], focusNodeId.value) : []
)
const nodeVod = computed(() =>
  liveStep.value ? nodeVodId(liveStep.value, focusNodeId.value) : null
)
const hasVod = computed(() => Boolean(liveStep.value?.vod_media_id || nodeVod.value))
const classSlide = computed(() =>
  followerClassSlide(training.snapshot, Number(auth.user?.id) || null, {
    builder: isTrainingBuilderPath(route.path),
    editing: interactCanvasEditing.value,
  })
)
const visible = computed(() =>
  Boolean(
    !classSlide.value && liveStep.value && (coverMedia.value || marks.value.length || hasVod.value)
  )
)
const subtitleKey = computed(() =>
  voiceSubtitleKey(training.snapshot.course_id, training.snapshot.step_index ?? 0)
)

watch(
  () => (liveStep.value ? subtitleKey.value : ''),
  (key, previous) => {
    if (key) startVoiceSubtitle(key)
    else if (previous) stopVoiceSubtitle(previous)
  },
  { immediate: true }
)
</script>

<template>
  <div
    v-if="visible && liveStep"
    class="lesson-overlay"
    :class="{
      'lesson-overlay--media': coverMedia,
      'lesson-overlay--marks': !coverMedia,
    }"
  >
    <img
      v-if="coverMedia && liveStep.type === 'slide' && liveStep.asset_url"
      class="lesson-overlay__media"
      :src="courseAssetUrl(liveStep.asset_url)"
      alt=""
    />
    <video
      v-else-if="coverMedia && liveStep.type === 'video' && liveStep.asset_url"
      class="lesson-overlay__media"
      :src="courseAssetUrl(liveStep.asset_url)"
      controls
    />
    <TrainingVodPlayer
      v-if="nodeVod || liveStep.vod_media_id"
      class="lesson-overlay__vod"
      :media-id="nodeVod || liveStep.vod_media_id || ''"
      :autoplay="Boolean(liveStep.vod_autoplay)"
      :width="liveStep.vod_width"
      :height="liveStep.vod_height"
      :step-key="String(training.snapshot.step_index ?? 0)"
      :can-next="false"
    />
    <TrainingStepMarks
      :overlays="marks"
      :step="liveStep"
      selectable
      remote-roles
    />
  </div>
  <div
    v-if="liveStep"
    class="lesson-overlay__subtitle"
  >
    <TrainingVoiceSubtitle
      :step="liveStep"
      :run-key="subtitleKey"
    />
  </div>
</template>

<style scoped>
.lesson-overlay {
  position: fixed;
  inset: 0;
}
.lesson-overlay--media {
  z-index: 40;
  background: #111827;
}
.lesson-overlay--marks {
  z-index: 4200;
  background: transparent;
  pointer-events: none;
}
.lesson-overlay__media {
  width: 100%;
  height: 100%;
  object-fit: contain;
}
.lesson-overlay__subtitle {
  position: fixed;
  inset: 0;
  z-index: 4300;
  pointer-events: none;
}
.lesson-overlay__vod {
  position: absolute;
  left: 1rem;
  bottom: 1rem;
  z-index: 30;
  pointer-events: auto;
}
</style>
