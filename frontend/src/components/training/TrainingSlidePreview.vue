<script setup lang="ts">
import { computed } from 'vue'

import TrainingPageLiveFrame from '@/components/training/TrainingPageLiveFrame.vue'
import TrainingStepMarks from '@/components/training/TrainingStepMarks.vue'
import TrainingVodPlayer from '@/components/training/TrainingVodPlayer.vue'
import { useLanguage } from '@/composables/core/useLanguage'
import { courseAssetUrl } from '@/composables/training/coursePackCache'
import { stepUsesFullCanvas } from '@/composables/training/trainingFullCanvas'
import { hasTrainingLivePreview } from '@/config/trainingPageLive'
import { trainingModuleKey, trainingPageDef } from '@/config/trainingPages'
import { slideBackgroundStyle } from '@/config/trainingSlideBackground'
import type { TrainingCourseStep } from '@/types/training'

const props = withDefaults(
  defineProps<{
    step: TrainingCourseStep
    index: number
    compact?: boolean
    interactive?: boolean
    authoring?: boolean
    playAudio?: boolean | null
    thumb?: string | null
    canNext?: boolean
  }>(),
  { canNext: true, playAudio: null }
)

const emit = defineEmits<{
  resize: [size: { width: number; height: number }]
  next: []
}>()

const { t } = useLanguage()

const page = computed(() => {
  const moduleKey = trainingModuleKey(props.step.page_key)
  return trainingPageDef(moduleKey) || trainingPageDef(props.step.page_key)
})
const pageLabel = computed(() => {
  if (page.value) return t(page.value.labelKey)
  if (!props.step.page_key) return ''
  return t('training.builder.upload')
})
const diagramLabel = computed(() => {
  const type = props.step.diagram_type
  if (!type || props.step.page_key !== 'canvas') return ''
  return t(`sidebar.diagramType.${type}`)
})
const hasThumb = computed(() => Boolean(props.thumb))
const hasMedia = computed(() => Boolean(props.step.asset_url))
const isVideo = computed(() => props.step.type === 'video')
const fullCanvas = computed(() => stepUsesFullCanvas(props.step))
const showLive = computed(() => {
  if (props.compact || hasThumb.value || hasMedia.value) return false
  return hasTrainingLivePreview(props.step.page_key)
})
const plainSlide = computed(() => props.step.type === 'page' && !props.step.page_key)
const plainStyle = computed(() => slideBackgroundStyle(props.step))
const showMarks = computed(() => props.compact)
const marks = computed(() => props.step.overlays || [])
</script>

<template>
  <div
    class="slide-preview"
    :class="{ 'slide-preview--compact': compact, 'slide-preview--full-canvas': fullCanvas }"
  >
    <img
      v-if="hasThumb"
      class="slide-preview__thumb"
      :src="courseAssetUrl(thumb)"
      alt=""
    />
    <img
      v-else-if="hasMedia && !isVideo"
      class="slide-preview__media"
      :src="courseAssetUrl(step.asset_url)"
      alt=""
    />
    <video
      v-else-if="hasMedia && isVideo && !compact"
      class="slide-preview__media"
      :src="courseAssetUrl(step.asset_url)"
    />
    <TrainingPageLiveFrame
      v-else-if="showLive"
      :page-key="step.page_key"
      :diagram-type="step.diagram_type"
      :step="step"
      :interactive="interactive"
      :authoring="authoring"
      :play-audio="playAudio"
    />
    <div
      v-else-if="plainSlide"
      class="slide-preview__plain"
      :style="plainStyle"
    />
    <div
      v-else-if="pageLabel || diagramLabel"
      class="slide-preview__fallback"
    >
      <p>{{ pageLabel }}</p>
      <p
        v-if="diagramLabel"
        class="slide-preview__diagram"
      >
        {{ diagramLabel }}
      </p>
    </div>
    <TrainingStepMarks
      v-if="showMarks"
      :overlays="marks"
      :step="step"
      still-roles
    />
    <TrainingVodPlayer
      v-if="!compact && step.vod_media_id"
      class="slide-preview__player"
      :media-id="step.vod_media_id"
      :autoplay="Boolean(step.vod_autoplay)"
      :width="step.vod_width"
      :height="step.vod_height"
      :step-key="step.id || String(index)"
      :can-next="canNext"
      @resize="emit('resize', $event)"
      @next="emit('next')"
    />
    <span
      v-else-if="compact && step.vod_media_id"
      class="slide-preview__vod"
    >
      <I18nText k="training.builder.vodVideo" />
    </span>
    <span class="slide-preview__index">{{ index + 1 }}</span>
  </div>
</template>

<style scoped>
.slide-preview {
  position: relative;
  overflow: hidden;
  border: 1px solid #e7e5e4;
  background: #fff;
  aspect-ratio: 16 / 9;
}
.slide-preview--compact {
  width: 100%;
}
.slide-preview__thumb {
  width: 100%;
  height: 100%;
  object-fit: contain;
  background: #fff;
}
.slide-preview__plain {
  position: absolute;
  inset: 0;
}
.slide-preview__media {
  width: 100%;
  height: 100%;
  object-fit: contain;
  background: #111827;
}
.slide-preview--compact :deep(.step-marks) {
  z-index: 1;
}
.slide-preview--compact :deep(.text-bubble) {
  border-radius: 0.4rem;
  box-shadow: none;
}
.slide-preview--compact :deep(.text-bubble__face) {
  padding: 0.08rem 0.12rem;
  font-size: 0.48rem;
}
.slide-preview--compact :deep(.object-bar),
.slide-preview--compact :deep(.mark-bar),
.slide-preview--compact :deep(.mark-handle) {
  display: none;
}
.slide-preview--compact :deep(.step-marks__emoji) {
  font-size: 0.7rem;
}
.slide-preview--compact :deep(.step-marks__role-handle) {
  display: none;
}
.slide-preview--compact :deep(.step-marks__topics) {
  max-width: none;
  transform: scale(0.46);
  transform-origin: top left;
}
.slide-preview--compact :deep(.topics-mark) {
  max-width: none;
  box-shadow: none;
}
.slide-preview__fallback {
  display: grid;
  height: 100%;
  place-items: center;
  background: #f8fafc;
  color: #1c1917;
  font-size: 0.85rem;
  font-weight: 650;
  text-align: center;
}
.slide-preview__diagram {
  margin: 0.2rem 0 0;
  color: #78716c;
  font-size: 0.65rem;
  font-weight: 500;
}
.slide-preview__player {
  position: absolute;
  left: 0.5rem;
  bottom: 0.5rem;
  z-index: 4;
}
.slide-preview__vod {
  position: absolute;
  left: 0.35rem;
  bottom: 0.3rem;
  z-index: 3;
  color: #1c1917;
  font-size: 0.6rem;
  font-weight: 650;
}
.slide-preview__index {
  position: absolute;
  top: 0.3rem;
  right: 0.35rem;
  z-index: 3;
  color: #78716c;
  font-size: 0.65rem;
  font-weight: 600;
}
.slide-preview--full-canvas {
  border-color: transparent;
}
.slide-preview--full-canvas .slide-preview__index {
  display: none;
}
</style>
