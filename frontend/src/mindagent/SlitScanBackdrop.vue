<script setup lang="ts">
import { ref, watchEffect } from 'vue'

import { useDocumentVisibility, useRafFn, useResizeObserver } from '@vueuse/core'

import { createSlitScan } from './slitScan'

const props = defineProps<{ paused: boolean }>()
const visibility = useDocumentVisibility()
const backdrop = ref<HTMLCanvasElement>()
const ready = ref(false)
let draw: ReturnType<typeof createSlitScan>
let seconds = 0

const { pause, resume } = useRafFn(
  ({ delta }) => {
    seconds += Math.min(delta, 64) / 1000
    draw?.(seconds)
  },
  { immediate: false, fpsLimit: 30 }
)

watchEffect(() => {
  if (ready.value && !props.paused && visibility.value === 'visible') resume()
  else pause()
})

useResizeObserver(backdrop, ([entry]) => {
  const canvas = backdrop.value
  if (!entry || !canvas) return
  const { width, height } = entry.contentRect
  if (!width || !height) {
    ready.value = false
    return
  }
  // Limit both the number of scan lines and the total number of pixels per frame.
  const scale = Math.min(
    window.devicePixelRatio || 1,
    1440 / width,
    Math.sqrt(1200000 / (width * height))
  )
  canvas.width = Math.max(1, Math.round(width * scale))
  canvas.height = Math.max(1, Math.round(height * scale))
  draw ??= createSlitScan(canvas, document.createElement('canvas'))
  draw?.(seconds)
  ready.value = !!draw
})
</script>

<template>
  <canvas
    ref="backdrop"
    aria-hidden="true"
  />
</template>

<style scoped>
canvas {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  z-index: -1;
  pointer-events: none;
  background: linear-gradient(90deg, #10274c, #030511 44% 56%, #301732);
}
</style>
