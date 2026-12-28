<script setup lang="ts">
import { computed, ref, watchEffect } from 'vue'

import { useDocumentVisibility, useRafFn } from '@vueuse/core'

import { cycleMs, letters, outerTrace, trailLength } from './wordmark'

const props = defineProps<{ paused: boolean }>()
const visibility = useDocumentVisibility()
const elapsed = ref(0)
const trace = computed(() => outerTrace(elapsed.value))
const layers = [
  { length: trailLength, width: 3.2, opacity: 0.4, stroke: 'currentColor' },
  { length: 16, width: 2.4, opacity: 1, stroke: 'currentColor' },
  { length: 5, width: 1.3, opacity: 1, stroke: 'white' },
]
const { pause, resume } = useRafFn(
  ({ delta }) => {
    elapsed.value = (elapsed.value + Math.min(64, delta)) % cycleMs
  },
  { immediate: false, fpsLimit: 60 }
)

watchEffect(() => {
  if (props.paused || visibility.value !== 'visible') pause()
  else resume()
})
</script>

<template>
  <h1 class="wordmark">
    <span class="sr-only">MindAgent</span>
    <svg
      viewBox="0 -15 300 81"
      aria-hidden="true"
      focusable="false"
    >
      <g
        v-once
        fill="currentColor"
        fill-rule="evenodd"
      >
        <path
          v-for="glyph in letters"
          :key="glyph.x"
          :transform="`translate(${glyph.x} 0)`"
          :d="glyph.outline + (glyph.counter ?? glyph.dot ?? '')"
        />
      </g>
      <g
        v-for="edge in trace"
        :key="`${edge.x}-${edge.perimeter}`"
        class="trace"
        :transform="`translate(${edge.x} 0)`"
        :style="{ color: edge.color }"
        fill="none"
        stroke-linecap="round"
        stroke-linejoin="round"
      >
        <path
          v-for="layer in layers"
          :key="layer.length"
          :d="edge.path"
          :pathLength="edge.perimeter"
          :stroke="layer.stroke"
          :stroke-width="layer.width"
          :stroke-opacity="layer.opacity"
          :stroke-dasharray="`${layer.length} ${edge.perimeter + trailLength}`"
          :stroke-dashoffset="layer.length - edge.head"
        />
      </g>
    </svg>
  </h1>
</template>

<style scoped>
.wordmark {
  width: min(100%, clamp(190px, 31cqi, 300px));
  margin-inline: auto;
  color: #f7faff;
  filter: drop-shadow(0 2px 6px #030511);
}
svg {
  display: block;
  width: 100%;
  overflow: visible;
}
.trace {
  filter: drop-shadow(0 0 2px currentColor) drop-shadow(0 0 5px currentColor);
}
@media (max-height: 560px) {
  .wordmark {
    width: min(100%, 150px);
  }
}
</style>
