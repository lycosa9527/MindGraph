<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'

import TrainingInteractDock from '@/components/training/TrainingInteractDock.vue'
import TrainingSlidePreview from '@/components/training/TrainingSlidePreview.vue'
import TrainingStepMarks from '@/components/training/TrainingStepMarks.vue'
import TrainingVodPlayer from '@/components/training/TrainingVodPlayer.vue'
import TrainingVoiceSubtitle from '@/components/training/TrainingVoiceSubtitle.vue'
import { builderDiagramNodes } from '@/composables/training/builderDiagramBridge'
import { builderExporting } from '@/composables/training/trainingBuilderPanels'
import { registerTrainingDragKnock } from '@/composables/training/trainingDragKnock'
import {
  nodeVodId,
  overlaysForReadNode,
  readFocusNodeId,
  toggleInteractBlank,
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
import { useTrainingBuilderStore } from '@/stores/trainingBuilder'
import type { TrainingCourseStep } from '@/types/training'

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
const showInteract = computed(() => {
  const interactMode = props.step.interact?.mode
  const canvas = props.step.page_key === 'canvas' || props.step.type === 'canvas'
  return canvas && (interactMode === 'read' || interactMode === 'drag' || interactMode === 'quiz')
})

const releaseDragKnock = registerTrainingDragKnock((nodeId) => {
  if (readInteractMode() !== 'drag') return
  const node = builderDiagramNodes.value.find((row) => row.id === nodeId)
  if (!node) return
  emit('wake')
  toggleInteractBlank(props.step, node)
})

function readInteractMode(): string | null {
  return props.step.interact?.mode ?? null
}

onUnmounted(releaseDragKnock)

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
          'builder-stage--dock': showInteract && !playing,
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
      <TrainingVoiceSubtitle
        :step="step"
        :run-key="subtitleKey"
      />
      <TrainingInteractDock
        v-if="showInteract && !playing"
        :step="step"
        @awake="emit('wake')"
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
.builder-stage--export :deep(.text-bubble__bar),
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
.builder-stage--dock {
  --builder-dock-width: min(16rem, 42%);
}
.builder-stage--dock :deep(.canvas-preview__zoom) {
  right: calc(var(--builder-dock-width) + 0.75rem);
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
