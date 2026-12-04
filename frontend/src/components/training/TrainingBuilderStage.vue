<script setup lang="ts">
import { computed, ref, watch } from 'vue'

import TrainingInteractNameBox from '@/components/training/TrainingInteractNameBox.vue'
import TrainingSlidePreview from '@/components/training/TrainingSlidePreview.vue'
import TrainingStepMarks from '@/components/training/TrainingStepMarks.vue'
import TrainingVodPlayer from '@/components/training/TrainingVodPlayer.vue'
import TrainingVoiceSubtitle from '@/components/training/TrainingVoiceSubtitle.vue'
import { builderExporting } from '@/composables/training/trainingBuilderPanels'
import {
  nodeVodId,
  overlaysForReadNode,
  readFocusNodeId,
} from '@/composables/training/trainingInteract'
import { overlayClientPercent } from '@/composables/training/trainingOverlayDrag'
import {
  isTrainingTopicsDrag,
  isTrainingTopicsDrop,
  setTrainingTopicsDragLive,
  useTrainingTopicsDragLive,
} from '@/composables/training/trainingTopicOptions'
import { useElementAnims } from '@/composables/training/useElementAnims'
import { useSlideEntrance } from '@/composables/training/useSlideEntrance'
import { voiceSubtitleKey, voiceSubtitleRun } from '@/composables/training/voiceSubtitleClock'
import { useAuthStore } from '@/stores/auth'
import { useTrainingStore } from '@/stores/training'
import { useTrainingBuilderStore } from '@/stores/trainingBuilder'
import type { TrainingCourseStep } from '@/types/training'

const auth = useAuthStore()
const training = useTrainingStore()

const props = withDefaults(
  defineProps<{
    step: TrainingCourseStep
    index: number
    thumb?: string | null
    hibernated?: boolean
    playAudio?: boolean | null
    readonly?: boolean
    canNext?: boolean
    playing?: boolean
    transitionPreview?: number
    animPreview?: number
    selectedMark?: string | null
  }>(),
  { canNext: true, playAudio: null, playing: false, transitionPreview: 0, animPreview: 0 }
)

const nameRole = computed<'author' | 'teacher'>(() => {
  const mine = Number(auth.user?.id)
  const host = Number(training.snapshot.instructor_id)
  const live = training.isLive || training.isPaused
  const sameStep = training.snapshot.step_index === props.step.position
  if (live && mine > 0 && host === mine && sameStep) return 'teacher'
  return 'author'
})

const emit = defineEmits<{
  wake: []
  topics: [pos: { x: number; y: number }]
  resize: [size: { width: number; height: number }]
  next: []
  selectMark: [id: string]
}>()

const { entranceClass, entranceStyle } = useSlideEntrance(
  () => props.step.id || props.step.position,
  () => props.step.transition,
  () => props.transitionPreview
)

const stageRef = ref<HTMLElement | null>(null)
const builder = useTrainingBuilderStore()
const exporting = builderExporting
const subtitleKey = computed(() => voiceSubtitleKey(builder.courseId, props.index))
const voiceTick = ref(0)

watch(voiceSubtitleRun, (run) => {
  if (run && run.key === subtitleKey.value && !props.playing) voiceTick.value += 1
})
const { motions } = useElementAnims(
  () => props.step.id || props.step.position,
  () => props.step,
  () => props.playing,
  () => props.animPreview + voiceTick.value,
  () => stageRef.value
)
const focusNodeId = computed(() => readFocusNodeId(props.step))
const marks = computed(() => overlaysForReadNode(props.step.overlays || [], focusNodeId.value))
const nodeVod = computed(() => nodeVodId(props.step, focusNodeId.value))
const topicsDragLive = useTrainingTopicsDragLive()

function onStageClick(event: MouseEvent): void {
  const raw = event.target
  if (raw instanceof Element && raw.closest('.step-marks')) return
  emit('wake')
}

function onDragOver(event: DragEvent): void {
  if (!isTrainingTopicsDrag(event.dataTransfer)) return
  event.preventDefault()
  if (event.dataTransfer) event.dataTransfer.dropEffect = 'copy'
}

function onDrop(event: DragEvent): void {
  if (!isTrainingTopicsDrop(event.dataTransfer) || !stageRef.value) return
  event.preventDefault()
  event.stopPropagation()
  const pos = overlayClientPercent(stageRef.value, event.clientX, event.clientY)
  setTrainingTopicsDragLive(false)
  emit('wake')
  emit('topics', pos)
}
</script>

<template>
  <div
    class="builder-desk"
    :class="{ 'builder-desk--play': playing }"
  >
    <div
      ref="stageRef"
      class="builder-stage"
      :class="[
        entranceClass,
        {
          'builder-stage--hibernated': hibernated,
          'builder-stage--play': playing,
          'builder-stage--export': exporting,
        },
      ]"
      :style="entranceStyle"
      @click="hibernated ? onStageClick($event) : undefined"
    >
      <TrainingSlidePreview
        :step="step"
        :index="index"
        :thumb="hibernated ? thumb : null"
        :interactive="!hibernated"
        authoring
        :play-audio="playAudio"
        :can-next="canNext"
        @resize="emit('resize', $event)"
        @next="emit('next')"
      />
      <TrainingStepMarks
        :overlays="marks"
        :step="step"
        :editable="!readonly && !playing"
        :selectable="!readonly"
        :selected-id="selectedMark"
        :motions="motions"
        @select="emit('selectMark', $event)"
        @awake="emit('wake')"
      />
      <TrainingVodPlayer
        v-if="nodeVod"
        class="builder-stage__vod"
        :media-id="nodeVod"
        :step-key="`${step.id || index}:${focusNodeId}`"
        :can-next="false"
      />
      <TrainingInteractNameBox
        v-if="!exporting && step.interact_diagram"
        :step="step"
        :role="nameRole"
      />
      <TrainingVoiceSubtitle
        :step="step"
        :run-key="subtitleKey"
      />
      <div
        v-if="topicsDragLive && !readonly"
        class="builder-stage__catch"
        @dragover="onDragOver"
        @drop="onDrop"
      />
    </div>
  </div>
</template>

<style scoped>
.builder-desk {
  display: grid;
  flex: 1;
  min-height: 22rem;
  place-items: center;
  container-type: size;
  border-radius: 0.5rem;
  background: #e7e5e4;
}
.builder-desk--play {
  min-height: 0;
  border-radius: 0;
  background: #0c0a09;
}
.builder-stage {
  position: relative;
  isolation: isolate;
  width: min(calc(100cqw - 2.5rem), calc((100cqh - 2.5rem) * 16 / 9));
  aspect-ratio: 16 / 9;
  overflow: hidden;
  border: 1px solid #d6d3d1;
  background: #fff;
  box-shadow: 0 6px 24px rgb(28 25 23 / 0.14);
}
.builder-stage__vod {
  position: absolute;
  left: 0.75rem;
  bottom: 0.75rem;
  z-index: 5;
}
.builder-stage--play {
  width: min(100cqw, 100cqh * 16 / 9);
  border: 0;
  box-shadow: none;
}
.builder-stage--play :deep(.canvas-preview__zoom),
.builder-stage--play :deep(.live-shell__side),
.builder-stage--play :deep(.live-shell__expand) {
  display: none;
}
.builder-stage--export :deep(.canvas-preview__zoom),
.builder-stage--export :deep(.live-shell__side),
.builder-stage--export :deep(.live-shell__expand),
.builder-stage--export :deep(.voice-glasses),
.builder-stage--export :deep(.diagram-box),
.builder-stage--export :deep(.slide-preview__index),
.builder-stage--export :deep(.mark-close),
.builder-stage--export :deep(.object-bar),
.builder-stage--export :deep(.mark-bar),
.builder-stage--export :deep(.mark-handle),
.builder-stage--export :deep(.insert-shape__radius),
.builder-stage--export :deep(.step-marks__knob),
.builder-stage--export :deep(.step-marks__emoji-handle),
.builder-stage--export :deep(.step-marks__role-handle) {
  display: none;
}
.builder-stage--export :deep(.is-selected),
.builder-stage--export :deep(.is-picked),
.builder-stage--export :deep(.mark-picked) {
  outline: none;
}
.builder-stage--hibernated {
  cursor: pointer;
}
.builder-stage__catch {
  position: absolute;
  inset: 0;
  z-index: 5000;
}
.builder-stage :deep(.slide-preview) {
  height: 100%;
  overflow: hidden;
  aspect-ratio: auto;
}
.builder-stage :deep(.live-frame) {
  min-height: 100%;
}
</style>
