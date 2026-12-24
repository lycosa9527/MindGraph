<script setup lang="ts">
/**
 * Animated ring around the node while its illustration is generating.
 */
import { type Ref, onUnmounted, ref, watch } from 'vue'

import { measureNodeImageRingBox } from '@/utils/nodeImageGenerateRing'

const props = defineProps<{
  containerRef: Ref<HTMLElement | null> | HTMLElement | null
  nodeId: string | null
}>()

const ringStyle = ref<Record<string, string> | null>(null)
let rafId = 0

function containerEl(): HTMLElement | null {
  const raw = props.containerRef
  if (!raw) return null
  if (raw instanceof HTMLElement) return raw
  return raw.value
}

function hide(): void {
  ringStyle.value = null
}

function measure(): void {
  const nodeId = props.nodeId
  const container = containerEl()
  if (!nodeId || !container) {
    hide()
    return
  }
  const nodeEl = container.querySelector(`.vue-flow__node[data-id="${CSS.escape(nodeId)}"]`)
  if (!nodeEl) {
    hide()
    return
  }
  const box = measureNodeImageRingBox(nodeEl)
  if (!box) {
    hide()
    return
  }
  ringStyle.value = {
    left: `${box.left}px`,
    top: `${box.top}px`,
    width: `${box.width}px`,
    height: `${box.height}px`,
    borderRadius: box.borderRadius,
  }
}

function tick(): void {
  measure()
  if (!props.nodeId) {
    rafId = 0
    return
  }
  rafId = requestAnimationFrame(tick)
}

function start(): void {
  cancelAnimationFrame(rafId)
  rafId = 0
  if (!props.nodeId) {
    hide()
    return
  }
  rafId = requestAnimationFrame(tick)
}

watch(
  () => props.nodeId,
  () => {
    start()
  },
  { immediate: true }
)

onUnmounted(() => {
  cancelAnimationFrame(rafId)
  rafId = 0
})
</script>

<template>
  <Teleport to="body">
    <div
      v-if="ringStyle"
      class="node-image-gen-ring"
      :style="ringStyle"
      aria-hidden="true"
    />
  </Teleport>
</template>

<style scoped>
@property --node-image-gen-ring-angle {
  syntax: '<angle>';
  inherits: false;
  initial-value: 0deg;
}

.node-image-gen-ring {
  position: fixed;
  pointer-events: none;
  z-index: 4990;
  padding: 3px;
}

.node-image-gen-ring::before {
  content: '';
  position: absolute;
  inset: 0;
  border-radius: inherit;
  padding: 3px;
  --node-image-gen-ring-angle: 0deg;
  background: conic-gradient(
    from var(--node-image-gen-ring-angle) at 50% 50%,
    rgba(16, 185, 129, 0.15) 0deg,
    rgba(16, 185, 129, 0.08) 50deg,
    #93c5fd 130deg,
    #3b82f6 180deg,
    #60a5fa 230deg,
    rgba(16, 185, 129, 0.08) 310deg,
    rgba(16, 185, 129, 0.15) 360deg
  );
  mask:
    linear-gradient(#fff 0 0) content-box,
    linear-gradient(#fff 0 0);
  -webkit-mask:
    linear-gradient(#fff 0 0) content-box,
    linear-gradient(#fff 0 0);
  mask-composite: exclude;
  -webkit-mask-composite: xor;
  animation: node-image-gen-ring-spin 1.6s linear infinite;
}

@keyframes node-image-gen-ring-spin {
  to {
    --node-image-gen-ring-angle: 360deg;
  }
}
</style>
