<script setup lang="ts">
import { computed, ref, watch } from 'vue'

import { Crop, RotateCcw } from '@lucide/vue'

import TrainingMarkClose from '@/components/training/TrainingMarkClose.vue'
import TrainingMarkHandles from '@/components/training/TrainingMarkHandles.vue'
import { courseAssetUrl } from '@/composables/training/coursePackCache'
import { imageInnerStyle, imageIsCropped, resetImageCrop } from '@/config/trainingImageMark'
import { insertShapeBox } from '@/config/trainingInsert'
import type { TextBoxEdge } from '@/config/trainingTextBubbles'
import type { TrainingStepOverlay } from '@/types/training'

const props = defineProps<{
  overlay: TrainingStepOverlay
  editable?: boolean
  selected?: boolean
}>()

const emit = defineEmits<{
  drag: [event: PointerEvent]
  resize: [event: PointerEvent, edge: TextBoxEdge]
  crop: [event: PointerEvent, edge: TextBoxEdge]
  rotate: [event: PointerEvent]
  close: []
  change: [patch: Partial<TrainingStepOverlay>]
}>()

const cropping = ref(false)
const inner = computed(() => imageInnerStyle(props.overlay))
const src = computed(() => courseAssetUrl(props.overlay.src))

watch(
  () => props.selected,
  (on) => {
    if (!on) cropping.value = false
  }
)

function toggleCrop(): void {
  if (props.editable) cropping.value = !cropping.value
}

function resetCrop(): void {
  const copy: TrainingStepOverlay = { ...props.overlay }
  resetImageCrop(copy)
  emit('change', { crop: null, w: copy.w, h: copy.h, x: copy.x, y: copy.y })
}

function onHandle(event: PointerEvent, edge: TextBoxEdge): void {
  if (cropping.value) emit('crop', event, edge)
  else emit('resize', event, edge)
}
</script>

<template>
  <div
    class="insert-image"
    :class="{ 'is-selected': selected, 'is-cropping': cropping }"
    :style="insertShapeBox(overlay)"
    @pointerdown="emit('drag', $event)"
    @dblclick="toggleCrop"
  >
    <div
      v-if="editable && selected"
      class="mark-bar"
      @pointerdown.stop
      @dblclick.stop
    >
      <button
        type="button"
        class="mark-bar__btn"
        :class="{ 'is-on': cropping }"
        :aria-pressed="cropping"
        @click="toggleCrop"
      >
        <Crop />
        <I18nText k="training.builder.imageCrop" />
      </button>
      <button
        type="button"
        class="mark-bar__btn"
        :disabled="!imageIsCropped(overlay)"
        @click="resetCrop"
      >
        <RotateCcw />
        <I18nText k="training.builder.imageCropReset" />
      </button>
    </div>
    <img
      v-if="cropping && src"
      class="insert-image__ghost"
      :src="src"
      :style="inner"
      alt=""
      draggable="false"
    />
    <div class="insert-image__clip">
      <img
        v-if="src"
        class="insert-image__img"
        :src="src"
        :style="inner"
        alt=""
        draggable="false"
      />
    </div>
    <TrainingMarkHandles
      v-if="editable && selected"
      :crop="cropping"
      rotatable
      @pick="onHandle"
      @turn="emit('rotate', $event)"
    />
    <TrainingMarkClose
      v-if="editable && selected && !cropping"
      @close="emit('close')"
    />
  </div>
</template>

<style scoped>
.insert-image {
  position: absolute;
  z-index: 2;
  box-sizing: border-box;
  transform: translate(-50%, -50%) rotate(var(--mark-rot, 0deg));
}
.insert-image.is-selected {
  z-index: 4;
  outline: 1px solid #78716c;
  outline-offset: 0;
}
.insert-image__clip {
  position: absolute;
  inset: 0;
  overflow: hidden;
}
.insert-image__img,
.insert-image__ghost {
  position: absolute;
  display: block;
  max-width: none;
  pointer-events: none;
  user-select: none;
}
.insert-image__ghost {
  opacity: 0.35;
}
</style>
