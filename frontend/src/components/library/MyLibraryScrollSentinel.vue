<script setup lang="ts">
/**
 * Fires when the library list nears the bottom of the page scroller.
 */
import { onMounted, onUnmounted, ref, watch } from 'vue'

const props = withDefaults(
  defineProps<{
    stamp?: number | string
  }>(),
  { stamp: 0 }
)

const emit = defineEmits<{
  visible: []
}>()

const rootEl = ref<HTMLElement | null>(null)
let observer: IntersectionObserver | null = null

function scrollRoot(): Element | null {
  return rootEl.value?.closest('.my-library-body') ?? null
}

function maybeReveal(): void {
  if (!rootEl.value) {
    return
  }
  const root = scrollRoot()
  const rect = rootEl.value.getBoundingClientRect()
  const rootBottom = root ? root.getBoundingClientRect().bottom : window.innerHeight
  if (rect.top <= rootBottom + 240) {
    emit('visible')
  }
}

onMounted(() => {
  observer = new IntersectionObserver(
    (entries) => {
      if (entries.some((entry) => entry.isIntersecting)) {
        maybeReveal()
      }
    },
    { root: scrollRoot(), rootMargin: '240px' }
  )
  if (rootEl.value) {
    observer.observe(rootEl.value)
  }
  maybeReveal()
})

onUnmounted(() => {
  observer?.disconnect()
  observer = null
})

watch(
  () => props.stamp,
  () => {
    maybeReveal()
  }
)
</script>

<template>
  <div
    ref="rootEl"
    class="my-library-scroll-sentinel"
    aria-hidden="true"
  />
</template>

<style scoped>
.my-library-scroll-sentinel {
  grid-column: 1 / -1;
  width: 100%;
  height: 1px;
}
</style>
