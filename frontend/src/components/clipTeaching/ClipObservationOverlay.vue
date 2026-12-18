<script setup lang="ts">
import { computed, ref, useId, watch } from 'vue'

import type { ClipMark } from '@/utils/clipTeachingApi'

const props = defineProps<{ marks: ClipMark[]; tool: ClipMark['kind'] | null }>()
const emit = defineEmits<{ add: [mark: ClipMark] }>()

const arrowId = `clip-arrow-${useId()}`
const drag = ref<{ id: number; mark: ClipMark } | null>(null)
const visible = computed(() => (drag.value ? [...props.marks, drag.value.mark] : props.marks))

function point(event: PointerEvent) {
  const rect = (event.currentTarget as SVGSVGElement).getBoundingClientRect()
  if (!rect.width || !rect.height) return null
  return {
    x: Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width)),
    y: Math.max(0, Math.min(1, (event.clientY - rect.top) / rect.height)),
  }
}

function begin(event: PointerEvent): void {
  if (!props.tool || drag.value || event.button !== 0) return
  const start = point(event)
  if (!start) return
  const surface = event.currentTarget as SVGSVGElement
  surface.setPointerCapture(event.pointerId)
  drag.value = {
    id: event.pointerId,
    mark: { kind: props.tool, ...start, x2: start.x, y2: start.y },
  }
}

function move(event: PointerEvent): void {
  if (drag.value?.id !== event.pointerId) return
  const end = point(event)
  if (!end) return
  const { mark } = drag.value
  if (mark.kind === 'pin') {
    mark.x = end.x
    mark.y = end.y
  }
  mark.x2 = end.x
  mark.y2 = end.y
}

function finish(event: PointerEvent): void {
  if (drag.value?.id !== event.pointerId) return
  move(event)
  const { mark } = drag.value
  drag.value = null
  if (mark.kind === 'box' && (mark.x === mark.x2 || mark.y === mark.y2)) return
  if (mark.kind === 'arrow' && mark.x === mark.x2 && mark.y === mark.y2) return
  emit('add', { ...mark })
}

function cancel(event: PointerEvent): void {
  if (drag.value?.id === event.pointerId) drag.value = null
}

watch(
  () => props.tool,
  () => {
    drag.value = null
  }
)
</script>

<template>
  <svg
    class="observation-overlay"
    :class="{ drawing: tool }"
    aria-hidden="true"
    @pointerdown.stop.prevent="begin"
    @pointermove.stop="move"
    @pointerup.stop="finish"
    @pointercancel="cancel"
    @lostpointercapture="cancel"
    @click.stop
  >
    <defs>
      <marker
        :id="arrowId"
        viewBox="0 0 10 10"
        refX="9"
        refY="5"
        markerWidth="4"
        markerHeight="4"
        orient="auto"
      >
        <path
          d="M0 0 10 5 0 10 2 5Z"
          fill="currentColor"
        />
      </marker>
    </defs>
    <g
      v-for="(mark, index) in visible"
      :key="index"
      stroke="currentColor"
      stroke-width="3"
      stroke-linecap="round"
    >
      <circle
        v-if="mark.kind === 'pin'"
        :cx="`${mark.x * 100}%`"
        :cy="`${mark.y * 100}%`"
        r="7"
        fill="currentColor"
        stroke="white"
      />
      <line
        v-else-if="mark.kind === 'arrow'"
        :x1="`${mark.x * 100}%`"
        :y1="`${mark.y * 100}%`"
        :x2="`${mark.x2 * 100}%`"
        :y2="`${mark.y2 * 100}%`"
        :marker-end="`url(#${arrowId})`"
      />
      <rect
        v-else
        :x="`${Math.min(mark.x, mark.x2) * 100}%`"
        :y="`${Math.min(mark.y, mark.y2) * 100}%`"
        :width="`${Math.abs(mark.x2 - mark.x) * 100}%`"
        :height="`${Math.abs(mark.y2 - mark.y) * 100}%`"
        fill="none"
        rx="3"
      />
    </g>
  </svg>
</template>

<style scoped>
.observation-overlay {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
  color: #ffcf32;
}
.observation-overlay.drawing {
  pointer-events: auto;
  user-select: none;
  touch-action: none;
  cursor: crosshair;
}
g {
  filter: drop-shadow(0 1px 2px #000c);
}
</style>
